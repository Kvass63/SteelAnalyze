"""Шаг 2. Делит снимки на выборки, режет их на квадраты и раскладывает по папкам data/tiles/<выборка>/<метка>/.

Запуск:  python prepare_tiles.py

Что получается в папке data:
    tiles/        квадраты 224x224 в формате png (без потерь)
    tiles.csv     список квадратов: выборка, набор, метка, вид дефекта
    images.json   список снимков: выборка, виды дефектов и какие квадраты касаются дефектов
"""
import csv
import hashlib
import io
import json
import random
import shutil
import sys
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath

import cv2
import numpy as np

from download_data import ARCHIVES
from prepare_dataset import CLASS_MAPPING, SPLITS   # путь к папке training добавил download_data
from tiling import CLEAN, DEFECT, Defect, cut_tile, decode_image, decode_rle, label_tile, make_tiles, mask_to_defects

SEED = 42
USE_GC10_CLEAN = True   # брать ли в обучение «чистые» квадраты GC10 (False — только из Severstal)

# Сколько квадратов брать с одного снимка. Соседние квадраты почти одинаковы, поэтому все не нужны.
MAX_DEFECT = {"NEU": 1, "GC10": 6, "Severstal": 3}   # на каждый вид дефекта
MAX_CLEAN = {"NEU": 0, "GC10": 6, "Severstal": 3}

# Почти чёрный квадрат: фон за краем листа. Сеть должна знать, что это не дефект,
# но таких квадратов много и они одинаковые, поэтому берётся не больше одного с каждого второго снимка.
BLACK_LEVEL = 20        # пиксель темнее этого значения считается чёрным
BLACK_PART = 0.9        # квадрат почти чёрный, если чёрных пикселей не меньше 90 %
BLACK_CHANCE = 0.5

ROLL_ATTEMPTS = 2000     # сколько случайных делений рулонов GC10 попробовать, чтобы выбрать самое ровное

ROOT = Path(__file__).resolve().parent
OLD_DATASET = ROOT.parent / "dataset" / "images"
DATA_DIR = ROOT / "data"

# Названия видов в разметке GC10 -> названия папок этого набора (дальше работает CLASS_MAPPING)
GC10_NAMES = {
    "1_chongkong": "punching_hole",
    "2_hanfeng": "welding_line",
    "3_yueyawan": "crescent_gap",
    "4_shuiban": "water_spot",
    "5_youban": "oil_spot",
    "6_siban": "silk_spot",
    "7_yiwu": "inclusion",
    "8_yahen": "rolled_pit",
    "9_zhehen": "crease",
    "10_yaozhe": "waist folding",
    "10_yaozhed": "waist folding",
    "d": "punching_hole",   # опечатка в разметке одного снимка: в рамке край пробитого отверстия
}


def read_xml(data: bytes, source: str) -> list[Defect]:
    """Рамки дефектов из файла Pascal VOC."""
    root = ET.fromstring(data)
    width, height = int(root.findtext("size/width")), int(root.findtext("size/height"))
    defects = []
    for item in root.findall("object"):
        name = item.findtext("name")
        if source == "GC10":
            name = GC10_NAMES[name]
        kind = CLASS_MAPPING[source].get(name, "waist_folding")   # поясной складки в CLASS_MAPPING нет
        x1, y1, x2, y2 = (int(item.findtext(f"bndbox/{side}")) for side in ("xmin", "ymin", "xmax", "ymax"))
        x1, y1, x2, y2 = max(x1, 0), max(y1, 0), min(x2, width), min(y2, height)   # не дальше края кадра
        if x1 < x2 and y1 < y2:
            defects.append(Defect(kind, x1, y1, x2, y2))
    return defects


def collect_boxes(source: str) -> list[dict]:
    """Снимки NEU или GC10, у которых есть разметка рамками."""
    archive = zipfile.ZipFile(ARCHIVES[source])
    names = archive.namelist()
    annotations = {PurePosixPath(name).stem: name for name in names if name.endswith(".xml")}

    images, skipped = [], 0
    for name in sorted(name for name in names if name.endswith(".jpg")):
        path = PurePosixPath(name)
        defects = read_xml(archive.read(annotations[path.stem]), source) if path.stem in annotations else []
        if not defects:
            skipped += 1    # неизвестно, что на снимке: ни дефектным, ни чистым считать нельзя
            continue
        images.append({"source": source, "file": name, "folder": path.parent.name, "defects": defects})
    print(f"{source}: снимков с разметкой {len(images)}, без разметки (не используются) {skipped}")
    return images


def collect_severstal() -> list[dict]:
    archive = zipfile.ZipFile(ARCHIVES["Severstal"])
    masks = defaultdict(list)
    with archive.open("train.csv") as file:
        for row in csv.DictReader(io.TextIOWrapper(file, "utf-8")):
            masks[row["ImageId"]].append((row["ClassId"], row["EncodedPixels"]))

    images = []
    for name in sorted(name for name in archive.namelist() if name.startswith("train_images/") and name.endswith(".jpg")):
        defects = []
        for class_id, text in masks[PurePosixPath(name).name]:
            defects += mask_to_defects(decode_rle(text, 1600, 256), f"class_{class_id}")
        images.append({"source": "Severstal", "file": name, "defects": defects})
    clean = sum(not image["defects"] for image in images)
    print(f"Severstal: снимков с дефектами {len(images) - clean}, чистых {clean}")
    return images


def add_hashes(images: list[dict]) -> list[dict]:
    """Считает SHA-256 каждого снимка и убирает повторы с одинаковым содержимым."""
    archives = {source: zipfile.ZipFile(path) for source, path in ARCHIVES.items()}
    unique = {}
    for image in images:
        image["hash"] = hashlib.sha256(archives[image["source"]].read(image["file"])).hexdigest()
        unique.setdefault(image["hash"], image)
    print(f"Повторов по содержимому: {len(images) - len(unique)}")
    return list(unique.values())


def split_list(items: list) -> dict[str, list]:
    train_end = int(len(items) * SPLITS["train"])
    val_end = train_end + int(len(items) * SPLITS["val"])
    return {"train": items[:train_end], "val": items[train_end:val_end], "test": items[val_end:]}


def gc10_roll(file: str) -> str:
    """Номер рулона из имени снимка GC10: img_01_<рулон>_<кадр>.jpg."""
    return PurePosixPath(file).stem.split("_")[2]


def split_rolls(images: list[dict]) -> None:
    """Делит снимки GC10 так, чтобы рулон целиком был в одной выборке.

    Соседние кадры одного рулона почти одинаковы. Если один попадёт в train, а другой в test, проверка будет нечестной.
    Рулоны разные по размеру и видам дефектов, поэтому деление пробуется много раз и берётся самое ровное.
    """
    generator = random.Random(SEED)
    rolls = defaultdict(list)
    for image in images:
        rolls[gc10_roll(image["file"])].append(image)

    # Сколько в каждом рулоне снимков всего и с каждым видом дефекта
    contents = {roll: Counter(name for image in group for name in {"all", *(d.kind for d in image["defects"])})
                for roll, group in rolls.items()}
    totals = sum(contents.values(), Counter())

    best_error, best_splits = None, {}
    for _ in range(ROLL_ATTEMPTS):
        order = sorted(rolls)
        generator.shuffle(order)
        counts = {split: Counter() for split in SPLITS}
        splits = {}
        for roll in order:
            # Сначала наполняется test, затем val, остальное идёт в train
            split = next((name for name in ("test", "val") if counts[name]["all"] < totals["all"] * SPLITS[name]), "train")
            splits[roll] = split
            counts[split] += contents[roll]
        # Насколько сильно доля какого-нибудь вида в какой-нибудь выборке отличается от нужной
        error = max(abs(counts[split][name] / totals[name] - SPLITS[split]) for split in SPLITS for name in totals)
        if best_error is None or error < best_error:
            best_error, best_splits = error, splits

    for roll, group in rolls.items():
        for image in group:
            image["split"] = best_splits[roll]
    print(f"GC10: рулонов {len(rolls)}, наибольшее отклонение от нужных долей {best_error:.1%}")


def assign_splits(images: list[dict]) -> None:
    """Записывает каждому снимку выборку. Делятся именно снимки, а не квадраты."""
    generator = random.Random(SEED)

    # 1. Снимки NEU остаются в той же выборке, что и в training/dataset. Имена там другие, поэтому сравниваем содержимое.
    old_splits = {}
    for path in OLD_DATASET.rglob("*"):
        if path.is_file():
            split = path.relative_to(OLD_DATASET).parts[0]
            old_splits[hashlib.sha256(path.read_bytes()).hexdigest()] = split
    for image in images:
        image["split"] = old_splits.get(image["hash"]) if image["source"] == "NEU" else None

    # 2. GC10 делится заново, рулонами: в training/dataset кадры одного рулона лежат в разных выборках
    split_rolls([image for image in images if image["source"] == "GC10"])

    # 3. Severstal делим отдельно внутри каждого вида дефекта и отдельно чистые снимки
    groups = defaultdict(list)
    for image in images:
        if image["source"] == "Severstal":
            groups[tuple(sorted({defect.kind for defect in image["defects"]}))].append(image)
    for key in sorted(groups):
        generator.shuffle(groups[key])
        for split, items in split_list(groups[key]).items():
            for image in items:
                image["split"] = split

    lost = [image["file"] for image in images if image["split"] is None]
    if lost:
        sys.exit(f"{len(lost)} снимков не найдено в {OLD_DATASET}, например {lost[0]}. "
                 "Удалите папку training/dataset и соберите её заново: python prepare_dataset.py")


def choose_tiles(image: dict, pixels: np.ndarray) -> list[dict]:
    """Размечает квадраты снимка, выбирает часть из них для обучения и дополняет описание снимка."""
    generator = random.Random(f"{SEED} {image['file']}")   # выбор не зависит от порядка обработки снимков
    tiles = make_tiles(pixels.shape[1], pixels.shape[0])
    by_kind, clean, black = defaultdict(list), [], []
    image["touched"] = defaultdict(list)   # вид дефекта -> номера квадратов, которые его касаются
    image["labels"] = Counter()

    for number, tile in enumerate(tiles):
        label, kinds, touched = label_tile(tile, image["defects"])
        image["labels"][label] += 1
        for kind in touched:
            image["touched"][kind].append(number)
        if label == DEFECT:
            for kind in kinds:
                by_kind[kind].append((number, kinds))
        elif label == CLEAN:
            x, y, width, height = tile
            is_black = (pixels[y:y + height, x:x + width] < BLACK_LEVEL).mean() >= BLACK_PART
            (black if is_black else clean).append(number)

    source = image["source"]
    chosen = {}
    for kind in sorted(by_kind):
        for number, kinds in generator.sample(by_kind[kind], min(len(by_kind[kind]), MAX_DEFECT[source])):
            chosen[number] = {"label": DEFECT, "kind": "+".join(kinds)}
    if source != "GC10" or USE_GC10_CLEAN:
        for number in generator.sample(clean, min(len(clean), MAX_CLEAN[source])):
            chosen[number] = {"label": CLEAN, "kind": ""}
        if black and generator.random() < BLACK_CHANCE:
            chosen[generator.choice(black)] = {"label": CLEAN, "kind": "black"}

    return [{"tile": tiles[number], "number": number, **info} for number, info in sorted(chosen.items())]


def save_image_tiles(image: dict, archive: zipfile.ZipFile) -> list[dict]:
    """Режет один снимок, сохраняет выбранные квадраты и возвращает строки для tiles.csv."""
    pixels = decode_image(archive.read(image["file"]))
    rows = []
    for chosen in choose_tiles(image, pixels):
        name = f"{image['source']}_{PurePosixPath(image['file']).stem}_{chosen['number']:03d}.png"
        path = Path("tiles") / image["split"] / chosen["label"] / name
        # Все три набора чёрно-белые, поэтому на диске достаточно одного канала
        ok, data = cv2.imencode(".png", cut_tile(pixels, chosen["tile"])[:, :, 0])
        (DATA_DIR / path).write_bytes(data.tobytes())
        rows.append({"path": path.as_posix(), "split": image["split"], "source": image["source"],
                     "label": chosen["label"], "kind": chosen["kind"], "image": image["file"]})
    return rows


def print_statistics(images: list[dict], rows: list[dict]) -> None:
    def table(title: str, items: list[tuple[str, str]]) -> None:
        counts = Counter(items)
        print(f"\n{title:44s} {'train':>7s} {'val':>6s} {'test':>6s} {'всего':>7s}")
        for name in sorted({name for name, _ in counts}):
            numbers = [counts[name, split] for split in SPLITS]
            print(f"  {name:42s} {numbers[0]:7d} {numbers[1]:6d} {numbers[2]:6d} {sum(numbers):7d}")

    table("Снимки", [(f"{i['source']}, {'дефектные' if i['defects'] else 'чистые'}", i["split"]) for i in images])
    table("Снимки по видам (на снимке может быть несколько)",
          [(f"{i['source']}/{kind}", i["split"]) for i in images for kind in {d.kind for d in i["defects"]}])
    table("Выбранные квадраты", [(f"{r['source']}, {r['label']}{', чёрные' if r['kind'] == 'black' else ''}", r["split"]) for r in rows])
    table("Квадраты «дефект» по видам",
          [(f"{r['source']}/{kind}", r["split"]) for r in rows if r["label"] == DEFECT for kind in r["kind"].split("+")])

    print("\nВсе квадраты до отбора:")
    for source in ARCHIVES:
        labels = sum((i["labels"] for i in images if i["source"] == source), Counter())
        print(f"  {source:10s} дефект {labels['defect']}, чисто {labels['clean']}, спорно {labels['unsure']}")
    without = sum(1 for i in images if i["defects"] and not i["labels"]["defect"])
    print(f"Дефектных снимков, где нет ни одного квадрата «дефект»: {without}")


def main() -> None:
    for name, archive in ARCHIVES.items():
        if not archive.exists():
            sys.exit(f"Нет архива {archive}. Сначала запустите: python download_data.py")
    if not OLD_DATASET.is_dir():
        sys.exit(f"Нет папки {OLD_DATASET}. Соберите её по training/README.md, шаг 4 (prepare_dataset.py).")
    if DATA_DIR.exists():
        shutil.rmtree(DATA_DIR)   # папка целиком создаётся этим скриптом, поэтому собирается заново
    for split in SPLITS:
        for label in (DEFECT, CLEAN):
            (DATA_DIR / "tiles" / split / label).mkdir(parents=True)

    print("[1/3] Чтение разметки...")
    images = collect_boxes("NEU") + collect_boxes("GC10") + collect_severstal()

    print("\n[2/3] Деление на выборки...")
    images = add_hashes(images)
    assign_splits(images)

    print("\n[3/3] Нарезка...")
    archives = {source: zipfile.ZipFile(path) for source, path in ARCHIVES.items()}
    rows = []
    with ThreadPoolExecutor() as pool:   # несколько снимков обрабатываются одновременно
        results = pool.map(lambda image: save_image_tiles(image, archives[image["source"]]), images)
        for done, image_rows in enumerate(results, start=1):
            rows += image_rows
            if done % 2000 == 0 or done == len(images):
                print(f"  снимков обработано: {done} из {len(images)}")

    with open(DATA_DIR / "tiles.csv", "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    with open(DATA_DIR / "images.json", "w", encoding="utf-8") as file:
        json.dump([{"source": i["source"], "file": i["file"], "hash": i["hash"], "split": i["split"],
                    "kinds": sorted({d.kind for d in i["defects"]}), "touched": i["touched"]} for i in images], file)

    print_statistics(images, rows)
    print(f"\nГотово: {DATA_DIR}\nСледующий шаг: python check_data.py")


if __name__ == "__main__":
    main()
