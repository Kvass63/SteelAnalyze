"""Показатели качества: по отдельным квадратам и по целым снимкам.

Отдельно не запускается, функции вызывает train_tiles.py.
"""
import zipfile
from collections import defaultdict

import numpy as np
import torch

from download_data import ARCHIVES
from tiling import cut_tile, decode_image, make_tiles

# Порог подбирается так, чтобы доля дефектных снимков, где дефект не найден, была не больше этой.
# «Найден» — сработал квадрат, который касается дефекта; срабатывание в стороне от дефекта не считается.
MAX_NOT_FOUND = {"NEU": 0.05, "GC10": 0.10, "Severstal": 0.05}
# Проверяемые пороги: от 0.01 до 0.99 и несколько у самых краёв, потому что сеть часто отвечает очень уверенно
THRESHOLDS = [0.001, 0.005, *[round(0.01 * i, 2) for i in range(1, 100)], 0.995, 0.998, 0.999]


@torch.no_grad()
def predict(model, batch: torch.Tensor, device: torch.device, batch_size: int) -> np.ndarray:
    """Вероятности дефекта для квадратов (целые числа 0..255, 1 или 3 канала)."""
    model.eval()
    parts = []
    for start in range(0, len(batch), batch_size):
        part = batch[start:start + batch_size].to(device).float() / 255.0
        parts.append(model(part.expand(-1, 3, -1, -1)).cpu())   # чёрно-белый квадрат повторяется в трёх каналах
    return torch.cat(parts).numpy()


def auc(labels: np.ndarray, scores: np.ndarray) -> float | None:
    """Вероятность того, что случайный квадрат «дефект» получит оценку выше, чем случайный «чистый».
    1 — идеально, 0.5 — угадывание."""
    positive, negative = scores[labels == 1], np.sort(scores[labels == 0])
    if len(positive) == 0 or len(negative) == 0:
        return None
    below = np.searchsorted(negative, positive, side="left")
    not_above = np.searchsorted(negative, positive, side="right")
    return float((below + not_above).mean() / 2 / len(negative))   # равные оценки считаются за половину


def tile_metrics(labels: np.ndarray, scores: np.ndarray, sources: np.ndarray, threshold: float) -> dict:
    """Точность, полнота и AUC по квадратам: по всем вместе и по каждому набору."""
    result = {}
    for name in ["all", *sorted(set(sources))]:
        chosen = np.ones(len(labels), dtype=bool) if name == "all" else sources == name
        truth, fired = labels[chosen] == 1, scores[chosen] >= threshold
        hits = int((truth & fired).sum())
        result[name] = {
            "tiles": int(chosen.sum()),
            "accuracy": float((truth == fired).mean()),
            "precision": hits / int(fired.sum()) if fired.any() else None,
            "recall": hits / int(truth.sum()) if truth.any() else None,
            "auc": auc(labels[chosen], scores[chosen]),
        }
    return result


def score_images(model, images: list[dict], device: torch.device, batch_size: int) -> list[np.ndarray]:
    """Прогоняет через сеть ВСЕ квадраты каждого снимка — так же, как это будет в работе."""
    archives = {source: zipfile.ZipFile(path) for source, path in ARCHIVES.items()}
    scores = []
    for done, image in enumerate(images, start=1):
        pixels = decode_image(archives[image["source"]].read(image["file"]))
        tiles = [cut_tile(pixels, tile) for tile in make_tiles(pixels.shape[1], pixels.shape[0])]
        batch = torch.from_numpy(np.stack(tiles)).permute(0, 3, 1, 2)
        scores.append(predict(model, batch, device, batch_size))
        if done % 500 == 0 or done == len(images):
            print(f"  снимков проверено: {done} из {len(images)}")
    return scores


def share(values: list[bool]) -> float | None:
    return sum(values) / len(values) if values else None


def untouched_tiles(image: dict, count: int) -> np.ndarray:
    """Какие из count квадратов снимка не касаются ни одного дефекта (True — не касается)."""
    result = np.ones(count, dtype=bool)
    for numbers in image["touched"].values():
        result[numbers] = False
    return result


def image_metrics(images: list[dict], scores: list[np.ndarray], threshold: float) -> dict:
    """Показатели по снимкам. Снимок считается дефектным, если сработал хотя бы один квадрат."""
    missed = defaultdict(list)          # дефектные снимки: не сработал ни один квадрат
    found = defaultdict(list)           # дефектные снимки: сработал квадрат, который действительно касается дефекта
    kind_missed = defaultdict(list)     # то же по видам дефектов
    kind_found = defaultdict(list)
    false_alarms = []                   # чистые снимки: сработал хотя бы один квадрат
    clean_fired = defaultdict(list)     # каждый квадрат, не касающийся дефектов: сработал или нет

    for image, values in zip(images, scores):
        fired = values >= threshold
        clean_fired[image["source"]] += fired[untouched_tiles(image, len(values))].tolist()
        if not image["kinds"]:
            false_alarms.append(bool(fired.any()))
            continue
        hit_kinds = {kind for kind, numbers in image["touched"].items() if fired[numbers].any()}
        for name in ("all", image["source"]):
            missed[name].append(not fired.any())
            found[name].append(bool(hit_kinds))
        for kind in image["kinds"]:
            name = f"{image['source']}/{kind}"
            kind_missed[name].append(not fired.any())
            kind_found[name].append(kind in hit_kinds)

    def summary(missed: dict, found: dict) -> dict:
        return {name: {"images": len(missed[name]), "missed": share(missed[name]), "found_on_defect": share(found[name])}
                for name in sorted(missed)}

    return {
        "threshold": threshold,
        "defect_images": summary(missed, found),
        "clean_images": {"images": len(false_alarms), "false_alarms": share(false_alarms)},
        "clean_tiles": {name: {"tiles": len(values), "false_alarms": share(values)}
                        for name, values in sorted(clean_fired.items()) if values},
        "by_kind": summary(kind_missed, kind_found),
    }


def threshold_table(images: list[dict], scores: list[np.ndarray]) -> list[dict]:
    """Для каждого порога: доля дефектных снимков, где дефект не найден, и доля ложных тревог."""
    on_defect = defaultdict(list)   # дефектные снимки: наибольшая вероятность среди квадратов, которые касаются дефекта
    clean_images = []               # чистые снимки: наибольшая вероятность среди всех квадратов
    gc10_clean = []                 # вероятности всех квадратов GC10, которые не касаются дефектов
    for image, values in zip(images, scores):
        untouched = untouched_tiles(image, len(values))
        if image["kinds"]:
            on_defect[image["source"]].append(values[~untouched].max())
        else:
            clean_images.append(values.max())
        if image["source"] == "GC10":
            gc10_clean.append(values[untouched])
    clean_images, gc10_clean = np.array(clean_images), np.concatenate(gc10_clean)

    rows = []
    for threshold in THRESHOLDS:
        row = {"threshold": threshold}
        for name in MAX_NOT_FOUND:
            row[f"not_found_{name}"] = float((np.array(on_defect[name]) < threshold).mean())
        row["false_alarms"] = float((clean_images >= threshold).mean())
        row["false_alarms_GC10_tiles"] = float((gc10_clean >= threshold).mean())
        rows.append(row)
    return rows


def choose_threshold(table: list[dict]) -> float:
    """Самый большой порог, при котором в каждом наборе дефект не найден не более чем на MAX_NOT_FOUND снимков.
    Чем больше порог, тем меньше ложных тревог."""
    suitable = [row["threshold"] for row in table
                if all(row[f"not_found_{name}"] <= limit for name, limit in MAX_NOT_FOUND.items())]
    if suitable:
        return max(suitable)
    print("Ни один порог не укладывается в MAX_NOT_FOUND: взят самый маленький.")
    return THRESHOLDS[0]


def percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def print_threshold_table(table: list[dict], chosen: float) -> None:
    print("\nПроверочная выборка: что будет при разных порогах")
    print("  порог   дефект не найден, снимков         ложные тревоги")
    print("            NEU    GC10  Severstal   снимки Severstal   квадраты GC10")
    for row in table:
        if row["threshold"] == chosen or row["threshold"] < 0.02 or row["threshold"] > 0.98 or round(row["threshold"] * 1000) % 50 == 0:
            print(f"  {row['threshold']:.3f} {percent(row['not_found_NEU']):>7s} {percent(row['not_found_GC10']):>7s} "
                  f"{percent(row['not_found_Severstal']):>10s} {percent(row['false_alarms']):>18s} "
                  f"{percent(row['false_alarms_GC10_tiles']):>15s}"
                  f"{'   <- выбран' if row['threshold'] == chosen else ''}")


def print_image_metrics(result: dict) -> None:
    print("\nПо снимкам                       снимков   пропущено   найдено место")
    for name, values in [*result["defect_images"].items(), *result["by_kind"].items()]:
        title = "все дефектные" if name == "all" else name
        print(f"  {title:30s} {values['images']:7d} {percent(values['missed']):>11s} {percent(values['found_on_defect']):>15s}")
    clean = result["clean_images"]
    print(f"  Чистые снимки Severstal: {clean['images']}, ложных тревог {percent(clean['false_alarms'])}")
    for name, values in result["clean_tiles"].items():
        print(f"  Квадраты {name} без дефекта: {values['tiles']}, ложных тревог {percent(values['false_alarms'])}")


def print_tile_metrics(result: dict) -> None:
    print("\nПо квадратам        квадратов   точность    полнота        AUC")
    for name, values in result.items():
        area = "—" if values["auc"] is None else f"{values['auc']:.4f}"
        print(f"  {'все' if name == 'all' else name:16s} {values['tiles']:10d} {percent(values['precision']):>10s} "
              f"{percent(values['recall']):>10s} {area:>10s}")
