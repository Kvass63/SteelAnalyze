"""Переводит обученные веса (.pth) в файл ONNX и измеряет скорость на процессоре.

train_tiles.py делает это сам в конце обучения. Отдельный запуск нужен, только если
требуется заново получить ONNX из уже сохранённых весов:

    python export_tiles.py output/best.pth tiles.onnx
"""
import csv
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch

from prepare_tiles import DATA_DIR, ROOT
from tile_model import TileNet
from tiling import INPUT_SIZE, cut_tile, make_tiles

INPUT_NAME = "image"          # вход: квадраты N x 3 x 224 x 224, RGB, значения от 0 до 1
OUTPUT_NAME = "probability"   # выход: N вероятностей дефекта

CHECK_TILES = 500             # на скольких квадратах сравнивать ONNX-модель с исходной
MAX_DIFFERENCE = 0.01         # наибольшее допустимое расхождение вероятностей


def load_check_tiles() -> np.ndarray:
    """Случайные квадраты проверочной выборки. Нужны настоящие снимки: на случайном шуме сеть работать не будет."""
    with open(DATA_DIR / "tiles.csv", encoding="utf-8") as file:
        paths = [row["path"] for row in csv.DictReader(file) if row["split"] == "val"]
    paths = random.Random(0).sample(paths, min(len(paths), CHECK_TILES))
    tiles = [cv2.imdecode(np.fromfile(DATA_DIR / path, dtype=np.uint8), cv2.IMREAD_COLOR) for path in paths]
    return np.stack(tiles).transpose(0, 3, 1, 2).astype(np.float32) / 255


def export_onnx(weights_path: Path, onnx_path: Path, threshold: float) -> float:
    """Сохраняет ONNX и сравнивает его с исходной моделью. Возвращает наибольшее расхождение вероятностей."""
    model = TileNet(pretrained=False)
    model.load_state_dict(torch.load(weights_path, map_location="cpu"))
    model.eval()

    example = torch.rand(1, 3, INPUT_SIZE, INPUT_SIZE)
    torch.onnx.export(
        model,
        (example,),
        str(onnx_path),
        input_names=[INPUT_NAME],
        output_names=[OUTPUT_NAME],
        dynamic_axes={INPUT_NAME: {0: "batch"}, OUTPUT_NAME: {0: "batch"}},  # квадратов за раз может быть сколько угодно
        opset_version=17,
        dynamo=False,
    )

    # Проверка: на настоящих квадратах ONNX-модель должна выдавать почти те же вероятности, что и исходная
    tiles = load_check_tiles()
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    expected, actual = [], []
    for start in range(0, len(tiles), 50):
        batch = tiles[start:start + 50]
        with torch.no_grad():
            expected.append(model(torch.from_numpy(batch)).numpy())
        actual.append(session.run([OUTPUT_NAME], {INPUT_NAME: batch})[0])
    expected, actual = np.concatenate(expected), np.concatenate(actual)

    difference = float(np.abs(expected - actual).max())
    changed = int(((expected >= threshold) != (actual >= threshold)).sum())
    print(f"ONNX сохранён: {onnx_path} ({onnx_path.stat().st_size / 1024 / 1024:.1f} МБ)")
    print(f"Сравнение с исходной моделью на {len(tiles)} квадратах: наибольшее расхождение {difference:.2e}, "
          f"другой ответ при пороге {threshold}: {changed}")
    if not difference <= MAX_DIFFERENCE:
        sys.exit("Ошибка: ONNX-модель выдаёт другие вероятности, чем исходная.")
    return difference


def measure_speed(onnx_path: Path) -> float:
    """Сколько секунд на процессоре занимает снимок 2048x1000: нарезка и сеть, среднее по трём замерам."""
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    image = np.random.default_rng(0).integers(0, 256, (1000, 2048, 3), dtype=np.uint8)
    tiles = make_tiles(2048, 1000)

    times = []
    for _ in range(4):
        started = time.perf_counter()
        batch = np.stack([cut_tile(image, tile) for tile in tiles]).transpose(0, 3, 1, 2).astype(np.float32) / 255
        session.run([OUTPUT_NAME], {INPUT_NAME: batch})
        times.append(time.perf_counter() - started)
    seconds = sum(times[1:]) / 3    # первый запуск всегда медленнее, он не считается
    print(f"Снимок 2048x1000 на процессоре: {len(tiles)} квадратов, {seconds:.2f} с")
    return seconds


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Запуск: python export_tiles.py <веса .pth> <файл .onnx>")
    metrics_path = ROOT / "metrics.json"    # порог, выбранный в конце обучения
    saved_threshold = json.loads(metrics_path.read_text(encoding="utf-8"))["threshold"] if metrics_path.exists() else 0.5
    export_onnx(Path(sys.argv[1]), Path(sys.argv[2]), saved_threshold)
    measure_speed(Path(sys.argv[2]))
