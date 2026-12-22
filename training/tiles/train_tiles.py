"""Шаг 4. Обучает сеть «есть ли дефект в квадрате» и сохраняет её в файл tiles.onnx.

Запуск:
    python train_tiles.py --smoke      быстрая проверка, что всё работает
    python train_tiles.py              полное обучение; после прерывания продолжает с последней эпохи
    python train_tiles.py --restart    начать обучение заново, забыв сохранённое
"""
import argparse
import csv
import json
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import cv2
import numpy as np
import torch
import torch.nn.functional as F

from evaluate_tiles import (auc, choose_threshold, image_metrics, predict, print_image_metrics, print_threshold_table,
                            print_tile_metrics, score_images, threshold_table, tile_metrics)
from export_tiles import export_onnx, measure_speed
from prepare_tiles import DATA_DIR, ROOT
from tile_model import TileNet
from tiling import DEFECT, INPUT_SIZE

# Настройки обучения
EPOCHS = 12
BATCH_SIZE = 64
TILES_PER_EPOCH = 40000     # сколько квадратов показывается сети за эпоху
LEARNING_RATE = 3e-4
WEIGHT_DECAY = 1e-2         # не даёт весам становиться слишком большими
MAX_SHIFT = 12              # случайный сдвиг квадрата, пикселей из 224
SEED = 42

# Какую долю квадратов эпохи даёт каждая группа. Дефектных и чистых поровну; у GC10 и Severstal
# тоже поровну внутри набора, чтобы сеть не могла угадывать ответ по тому, какой камерой сделан снимок.
SHARES = {
    ("NEU", "defect"): 0.10,        # чистых снимков в NEU нет
    ("GC10", "defect"): 0.20,
    ("GC10", "clean"): 0.20,
    ("Severstal", "defect"): 0.20,
    ("Severstal", "clean"): 0.30,
}

OUTPUT_DIR = ROOT / "output"


def load_tiles(split: str, limit: int | None) -> tuple[torch.Tensor, np.ndarray, list[dict]]:
    """Читает квадраты выборки в память: сами квадраты (N x 1 x 224 x 224), метки (1 — дефект) и строки таблицы."""
    with open(DATA_DIR / "tiles.csv", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row["split"] == split]
    if limit:
        rows = take_part(rows, limit, key=lambda row: (row["source"], row["label"]))

    # Память выделяется сразу под все квадраты: если сначала собрать список, понадобилось бы вдвое больше
    tiles = np.empty((len(rows), 1, INPUT_SIZE, INPUT_SIZE), dtype=np.uint8)

    def read_tile(number: int) -> None:
        data = np.fromfile(DATA_DIR / rows[number]["path"], dtype=np.uint8)
        tiles[number, 0] = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)

    with ThreadPoolExecutor() as pool:
        list(pool.map(read_tile, range(len(rows))))
    labels = np.array([row["label"] == DEFECT for row in rows], dtype=np.int64)
    return torch.from_numpy(tiles), labels, rows


def load_images(split: str, limit: int | None) -> list[dict]:
    """Описания снимков выборки. Сами снимки читаются из архивов позже, при проверке."""
    with open(DATA_DIR / "images.json", encoding="utf-8") as file:
        images = [image for image in json.load(file) if image["split"] == split]
    if limit:
        images = take_part(images, limit, key=lambda image: (image["source"], bool(image["kinds"])))
    return images


def take_part(items: list[dict], limit: int, key) -> list[dict]:
    """Для быстрой проверки: не больше limit штук из каждой группы."""
    counts, result = Counter(), []
    for item in items:
        counts[key(item)] += 1
        if counts[key(item)] <= limit:
            result.append(item)
    return result


def tile_weights(rows: list[dict]) -> torch.Tensor:
    """С какой вероятностью каждый квадрат попадает в обучение.

    Доля группы задана в SHARES. Внутри группы редкие виды дефектов берутся чаще, чем встречаются,
    но не поровну с частыми: иначе один и тот же редкий квадрат повторялся бы десятки раз за эпоху.
    """
    kinds = Counter((row["source"], row["label"], row["kind"]) for row in rows)
    weights = np.array([kinds[row["source"], row["label"], row["kind"]] ** -0.5 for row in rows])
    for group, group_share in SHARES.items():
        members = np.array([(row["source"], row["label"]) == group for row in rows])
        if members.any():
            weights[members] *= group_share / weights[members].sum()

    # Если какой-то группы нет (например, чистые квадраты GC10 выключены), дефектных и чистых всё равно остаётся поровну
    defect = np.array([row["label"] == DEFECT for row in rows])
    weights[defect] *= 0.5 / weights[defect].sum()
    weights[~defect] *= 0.5 / weights[~defect].sum()
    return torch.from_numpy(weights)


def augment(images: torch.Tensor) -> torch.Tensor:
    """Случайно меняет квадраты (значения 0..1), чтобы сеть не заучивала их наизусть."""
    count = len(images)

    def chance() -> torch.Tensor:
        return torch.rand(count, 1, 1, 1, device=images.device)

    images = torch.where(chance() < 0.5, images.flip(3), images)    # отражение слева направо
    images = torch.where(chance() < 0.5, images.flip(2), images)    # отражение сверху вниз

    # Контраст и яркость: случайно в пределах ±20 % и ±0,1
    mean = images.mean(dim=(1, 2, 3), keepdim=True)
    images = (images - mean) * (0.8 + 0.4 * chance()) + mean + (0.2 * chance() - 0.1)
    images = images.clamp(0, 1)

    # Небольшой сдвиг, один на весь батч: по краям добавляется отражение, затем вырезается исходный размер
    size = images.shape[-1]
    left, top = torch.randint(0, 2 * MAX_SHIFT + 1, (2,)).tolist()
    padded = F.pad(images, (MAX_SHIFT,) * 4, mode="reflect")
    return padded[:, :, top:top + size, left:left + size]


def train_epoch(model, optimizer, scheduler, tiles, labels, weights, device, batch_size: int, steps: int) -> float:
    model.train()
    total_loss = 0.0
    chosen = torch.multinomial(weights, steps * batch_size, replacement=True)
    started = time.time()
    for step in range(steps):
        numbers = chosen[step * batch_size:(step + 1) * batch_size]
        images = augment(tiles[numbers].to(device).float() / 255.0).expand(-1, 3, -1, -1)
        loss = F.binary_cross_entropy_with_logits(model.score(images), labels[numbers].to(device))

        optimizer.zero_grad()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
        optimizer.step()
        scheduler.step()
        total_loss += loss.item()

        if (step + 1) % max(1, steps // 5) == 0:
            remaining = (time.time() - started) / (step + 1) * (steps - step - 1)
            print(f"  шаг {step + 1}/{steps}, потери: {total_loss / (step + 1):.4f}, до конца эпохи около {remaining / 60:.1f} мин")
    return total_loss / steps


def validation_auc(labels: np.ndarray, scores: np.ndarray, rows: list[dict]) -> dict:
    """AUC отдельно по GC10 и Severstal. Вместе считать нельзя: тогда сеть получила бы баллы за угадывание камеры."""
    sources = np.array([row["source"] for row in rows])
    return {name: auc(labels[sources == name], scores[sources == name]) for name in ("GC10", "Severstal")}


def save_atomically(data: dict, path) -> None:
    """Сначала пишет во временный файл: если компьютер выключится во время записи, старый файл останется целым."""
    temporary = path.with_suffix(".tmp")
    torch.save(data, temporary)
    temporary.replace(path)


def save_metrics(metrics: dict, path) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(metrics, file, ensure_ascii=False, indent=2)


def main() -> None:
    parser = argparse.ArgumentParser(description="Обучение сети «есть ли дефект в квадрате»")
    parser.add_argument("--smoke", action="store_true", help="быстрая проверка на малой части данных")
    parser.add_argument("--restart", action="store_true", help="начать обучение заново")
    parser.add_argument("--batch", type=int, default=BATCH_SIZE, help=f"квадратов в одном шаге (по умолчанию {BATCH_SIZE})")
    args = parser.parse_args()

    torch.manual_seed(SEED)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    if device.type == "cuda":
        print(f"Устройство: видеокарта {torch.cuda.get_device_name(0)}")
        torch.backends.cudnn.benchmark = True
    else:
        print("Устройство: процессор. Видеокарта не найдена — полное обучение займёт много часов.")
    if not (DATA_DIR / "images.json").exists():
        sys.exit("Нет подготовленных данных. Сначала запустите: python prepare_tiles.py")

    # В режиме проверки: 2 короткие эпохи и по несколько снимков из каждой группы, результат — в output/smoke
    epochs = 2 if args.smoke else EPOCHS
    batch_size = 16 if args.smoke else args.batch
    steps = 3 if args.smoke else TILES_PER_EPOCH // batch_size
    tile_limit, image_limit = (40, 4) if args.smoke else (None, None)
    output_dir = OUTPUT_DIR / "smoke" if args.smoke else OUTPUT_DIR
    result_dir = output_dir if args.smoke else ROOT
    onnx_path, metrics_path = result_dir / "tiles.onnx", result_dir / "metrics.json"
    best_path, checkpoint_path = output_dir / "best.pth", output_dir / "checkpoint.pth"
    output_dir.mkdir(parents=True, exist_ok=True)

    print("\n[1/5] Загрузка квадратов...")
    train_tiles, train_labels, train_rows = load_tiles("train", tile_limit)
    val_tiles, val_labels, val_rows = load_tiles("val", tile_limit)
    print(f"Квадратов: train {len(train_rows)} (дефект {train_labels.sum()}), val {len(val_rows)} (дефект {val_labels.sum()})")
    weights = tile_weights(train_rows)
    train_targets = torch.from_numpy(train_labels).float()

    print("\n[2/5] Обучение...")
    model = TileNet(pretrained=True).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    scheduler = torch.optim.lr_scheduler.OneCycleLR(optimizer, max_lr=LEARNING_RATE, total_steps=epochs * steps)
    first_epoch, best, spent, history = 1, -1.0, 0.0, []
    settings = {"epochs": epochs, "batch_size": batch_size, "train_tiles": len(train_rows)}

    if checkpoint_path.exists() and not args.restart:
        saved = torch.load(checkpoint_path, map_location=device)
        if saved["settings"] != settings:
            sys.exit(f"Сохранённое обучение шло с другими настройками: {saved['settings']}, сейчас {settings}.\n"
                     "Верните прежние настройки или начните заново: python train_tiles.py --restart")
        model.load_state_dict(saved["model"])
        optimizer.load_state_dict(saved["optimizer"])
        scheduler.load_state_dict(saved["scheduler"])
        torch.set_rng_state(saved["random"].cpu())
        first_epoch, best, spent, history = saved["epoch"] + 1, saved["best"], saved["spent"], saved["history"]
        print(f"Найдено сохранённое обучение: пройдено эпох {saved['epoch']} из {epochs}, продолжаем.")

    started = time.time() - spent
    for epoch in range(first_epoch, epochs + 1):
        print(f"Эпоха {epoch}/{epochs}")
        loss = train_epoch(model, optimizer, scheduler, train_tiles, train_targets, weights, device, batch_size, steps)
        areas = validation_auc(val_labels, predict(model, val_tiles, device, batch_size), val_rows)
        known = [value for value in areas.values() if value is not None]   # без чистых квадратов GC10 его AUC не посчитать
        result = sum(known) / len(known)
        spent = time.time() - started
        history.append({"epoch": epoch, "loss": loss, "val_auc": areas})
        print(f"  потери {loss:.4f}; AUC на val: " + ", ".join(f"{name} {value:.4f}" for name, value in areas.items() if value is not None))
        print(f"  прошло {spent / 60:.1f} мин, осталось около {spent / epoch * (epochs - epoch) / 60:.0f} мин")

        if result > best:
            best = result
            save_atomically(model.state_dict(), best_path)
            print(f"  лучший результат, веса сохранены: {best_path.name}")
        save_atomically({"settings": settings, "epoch": epoch, "best": best, "spent": spent, "history": history,
                         "model": model.state_dict(), "optimizer": optimizer.state_dict(),
                         "scheduler": scheduler.state_dict(), "random": torch.get_rng_state()}, checkpoint_path)

    print("\n[3/5] Выбор порога на проверочной выборке (целые снимки, все квадраты)...")
    model.load_state_dict(torch.load(best_path, map_location=device))
    val_images = load_images("val", image_limit)
    table = threshold_table(val_images, score_images(model, val_images, device, batch_size))
    threshold = choose_threshold(table)
    print_threshold_table(table, threshold)

    print("\n[4/5] Итоговая проверка на тестовой выборке (эти снимки сеть при обучении не видела)...")
    test_images = load_images("test", image_limit)
    by_images = image_metrics(test_images, score_images(model, test_images, device, batch_size), threshold)
    test_tiles, test_labels, test_rows = load_tiles("test", tile_limit)
    by_tiles = tile_metrics(test_labels, predict(model, test_tiles, device, batch_size),
                            np.array([row["source"] for row in test_rows]), threshold)
    print(f"Порог {threshold}")
    print_image_metrics(by_images)
    print_tile_metrics(by_tiles)

    # Показатели записываются до перевода в ONNX: если он не удастся, они не потеряются
    metrics = {
        "trained_at": datetime.now().isoformat(timespec="seconds"),
        "smoke_run": args.smoke,
        "device": torch.cuda.get_device_name(0) if device.type == "cuda" else "cpu",
        "torch_version": torch.__version__,
        "epochs": epochs,
        "training_minutes": round(spent / 60, 1),
        "threshold": threshold,
        "onnx_max_difference": None,
        "cpu_seconds_2048x1000": None,
        "history": history,
        "val_thresholds": table,
        "test_images": by_images,
        "test_tiles": by_tiles,
    }
    save_metrics(metrics, metrics_path)

    print("\n[5/5] Сохранение модели в ONNX...")
    metrics["onnx_max_difference"] = export_onnx(best_path, onnx_path, threshold)
    metrics["cpu_seconds_2048x1000"] = round(measure_speed(onnx_path), 2)
    save_metrics(metrics, metrics_path)

    print(f"\nГотово. Модель: {onnx_path}, показатели: {metrics_path}")
    if args.smoke:
        checkpoint_path.unlink()   # чтобы следующая проверка снова прошла все шаги
        print("Это была проверка на малой части данных, числа ничего не значат. Полное обучение: python train_tiles.py")


if __name__ == "__main__":
    main()
