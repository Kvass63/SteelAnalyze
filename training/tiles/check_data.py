"""Шаг 3. Проверяет подготовленные данные и рисует картинки для просмотра глазами.

Запуск:  python check_data.py

Картинки сохраняются в папку preview:
    boxes_<набор>_<номер>.png    снимки с рамками дефектов и метками квадратов
    clean_GC10_<номер>.png       листы случайных «чистых» квадратов GC10 (200 штук)
    clean_Severstal.png, defect_<набор>.png    по листу квадратов для сравнения
"""
import csv
import hashlib
import json
import random
import shutil
import zipfile
from collections import defaultdict
from pathlib import PurePosixPath

import cv2
import numpy as np

from download_data import ARCHIVES
from prepare_tiles import DATA_DIR, OLD_DATASET, ROOT, collect_boxes, collect_severstal, gc10_roll
from tiling import CLEAN, DEFECT, INPUT_SIZE, UNSURE, Defect, decode_image, decode_rle, label_tile, make_tiles

PREVIEW_DIR = ROOT / "preview"
IMAGES_PER_SOURCE = 6            # сколько снимков каждого набора нарисовать
SHEET_COLUMNS, SHEET_ROWS = 8, 5  # квадратов на одном листе
COLORS = {DEFECT: (0, 0, 255), CLEAN: (0, 200, 0), UNSURE: (0, 220, 255)}   # красный, зелёный, жёлтый (порядок BGR)


def check(name: str, passed: bool) -> None:
    print(f"  {'верно ' if passed else 'ОШИБКА'}  {name}")
    if not passed:
        raise SystemExit("Проверка не пройдена, обучать на этих данных нельзя.")


def check_rules(gc10: list[dict]) -> None:
    """Проверяет декодер масок и правило разметки на примерах, где ответ посчитан вручную."""
    # Кадр 3x4: пиксели 2-3 — второй и третий сверху в первом столбце, пиксель 5 — верхний во втором
    expected = np.zeros((4, 3), dtype=bool)
    expected[1:3, 0] = True
    expected[0, 1] = True
    check("маска Severstal читается по столбцам", np.array_equal(decode_rle("2 2 5 1", 3, 4), expected))

    image = next(i for i in gc10 if PurePosixPath(i["file"]).stem == "img_01_3402617700_00001")
    check("рамка снимка img_01_3402617700_00001", any(
        (d.x1, d.y1, d.x2, d.y2) == (1738, 806, 1948, 993) for d in image["defects"]))
    check("квадрат с 74 % рамки — «дефект»", label_tile((1792, 744, 256, 256), image["defects"])[0] == DEFECT)
    check("квадрат с 26 % рамки — «спорно»", label_tile((1536, 744, 256, 256), image["defects"])[0] == UNSURE)

    seam = [Defect("weld_line", 0, 100, 2048, 145)]   # шов через весь кадр занимает 18 % квадрата
    check("узкий шов через весь квадрат — «дефект»", label_tile((512, 0, 256, 256), seam)[0] == DEFECT)
    check("квадрат рядом со швом — «чисто»", label_tile((512, 256, 256, 256), seam)[0] == CLEAN)

    tiles = make_tiles(2048, 1000)
    check("снимок 2048x1000 режется на 105 квадратов", len(tiles) == 105 and tiles[-1] == (1792, 744, 256, 256))
    check("снимок 200x200 — один квадрат", make_tiles(200, 200) == [(0, 0, 200, 200)])


def check_splits() -> None:
    with open(DATA_DIR / "images.json", encoding="utf-8") as file:
        images = json.load(file)
    with open(DATA_DIR / "tiles.csv", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))

    splits = defaultdict(set)   # содержимое снимка -> в каких выборках он встретился
    for image in images:
        splits[image["hash"]].add(image["split"])
    check("каждый снимок только в одной выборке", all(len(found) == 1 for found in splits.values()))

    rolls = defaultdict(set)    # рулон GC10 -> в каких выборках он встретился
    for image in images:
        if image["source"] == "GC10":
            rolls[gc10_roll(image["file"])].add(image["split"])
    check("каждый рулон GC10 только в одной выборке", all(len(found) == 1 for found in rolls.values()))

    neu = {image["hash"]: image["split"] for image in images if image["source"] == "NEU"}
    different = 0
    for path in OLD_DATASET.rglob("*"):
        if path.is_file():
            found = neu.get(hashlib.sha256(path.read_bytes()).hexdigest())   # нет в списке — это снимок не из NEU
            different += found is not None and found != path.relative_to(OLD_DATASET).parts[0]
    check("выборки NEU совпадают с training/dataset", different == 0)

    image_split = {(i["source"], i["file"]): i["split"] for i in images}
    check("квадраты лежат в выборке своего снимка", all(
        image_split[r["source"], r["image"]] == r["split"] and f"/{r['split']}/{r['label']}/" in r["path"] for r in rows))
    check("все файлы квадратов на месте", all((DATA_DIR / r["path"]).exists() for r in rows))


def save_png(name: str, picture: np.ndarray) -> None:
    cv2.imencode(".png", picture)[1].tofile(PREVIEW_DIR / name)


def draw_boxes(image: dict, name: str) -> None:
    """Рисует рамки дефектов (синие) и метки квадратов.

    Квадраты перекрываются, поэтому вместо границ каждого нарисована его середина:
    красная — «дефект», зелёная — «чисто», жёлтая — «спорно». Первый квадрат показан целиком белым.
    """
    data = zipfile.ZipFile(ARCHIVES[image["source"]]).read(image["file"])
    picture = cv2.cvtColor(decode_image(data), cv2.COLOR_RGB2BGR)
    tiles = make_tiles(picture.shape[1], picture.shape[0])
    for defect in image["defects"]:
        cv2.rectangle(picture, (defect.x1, defect.y1), (defect.x2, defect.y2), (255, 100, 0), 2)
    for tile in tiles:
        x, y, width, height = tile
        center = (x + width // 2, y + height // 2)
        color = COLORS[label_tile(tile, image["defects"])[0]]
        cv2.rectangle(picture, (center[0] - 14, center[1] - 14), (center[0] + 14, center[1] + 14), color, 3)
    x, y, width, height = tiles[0]
    cv2.rectangle(picture, (x + 1, y + 1), (x + width - 2, y + height - 2), (255, 255, 255), 1)
    save_png(name, picture)


def draw_sheet(rows: list[dict], name: str) -> None:
    """Складывает квадраты в один лист."""
    sheet = np.zeros((SHEET_ROWS * INPUT_SIZE, SHEET_COLUMNS * INPUT_SIZE), dtype=np.uint8)
    for number, row in enumerate(rows):
        top, left = number // SHEET_COLUMNS * INPUT_SIZE, number % SHEET_COLUMNS * INPUT_SIZE
        tile = cv2.imdecode(np.fromfile(DATA_DIR / row["path"], dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
        sheet[top:top + INPUT_SIZE, left:left + INPUT_SIZE] = tile
        sheet[top, left:left + INPUT_SIZE] = sheet[top:top + INPUT_SIZE, left] = 255   # тонкая граница между квадратами
    save_png(name, sheet)


def draw_previews(images_by_source: dict[str, list[dict]]) -> None:
    generator = random.Random(1)
    if PREVIEW_DIR.exists():
        shutil.rmtree(PREVIEW_DIR)
    PREVIEW_DIR.mkdir()

    for source, images in images_by_source.items():
        with_defects = [image for image in images if image["defects"]]
        for number, image in enumerate(generator.sample(with_defects, IMAGES_PER_SOURCE), start=1):
            draw_boxes(image, f"boxes_{source}_{number}.png")

    with open(DATA_DIR / "tiles.csv", encoding="utf-8") as file:
        rows = [row for row in csv.DictReader(file) if row["kind"] != "black"]
    size = SHEET_COLUMNS * SHEET_ROWS
    for source in images_by_source:
        defect = [row for row in rows if row["source"] == source and row["label"] == DEFECT]
        draw_sheet(generator.sample(defect, size), f"defect_{source}.png")

    clean = [row for row in rows if row["source"] == "Severstal" and row["label"] == CLEAN]
    draw_sheet(generator.sample(clean, size), "clean_Severstal.png")
    clean = [row for row in rows if row["source"] == "GC10" and row["label"] == CLEAN]
    clean = generator.sample(clean, min(len(clean), 5 * size))
    for start in range(0, len(clean), size):
        draw_sheet(clean[start:start + size], f"clean_GC10_{start // size + 1}.png")


def main() -> None:
    images = {"NEU": collect_boxes("NEU"), "GC10": collect_boxes("GC10"), "Severstal": collect_severstal()}
    print("\nПроверка правил:")
    check_rules(images["GC10"])
    print("\nПроверка выборок:")
    check_splits()
    print("\nРисование картинок...")
    draw_previews(images)
    print(f"\nГотово. Картинки: {PREVIEW_DIR}\nСледующий шаг: python train_tiles.py --smoke")


if __name__ == "__main__":
    main()
