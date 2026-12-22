"""Переводит обученные веса (.pth) в файл ONNX и измеряет скорость на процессоре.

train_tiles.py делает это сам в конце обучения. Отдельный запуск нужен, только если
требуется заново получить ONNX из уже сохранённых весов:

    python export_tiles.py output/best.pth tiles.onnx
"""
import sys
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch

from tile_model import TileNet
from tiling import INPUT_SIZE, cut_tile, make_tiles

INPUT_NAME = "image"          # вход: квадраты N x 3 x 224 x 224, RGB, значения от 0 до 1
OUTPUT_NAME = "probability"   # выход: N вероятностей дефекта


def export_onnx(weights_path: Path, onnx_path: Path) -> None:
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

    # Проверка: ONNX-модель должна выдавать те же числа, что и исходная
    batch = torch.rand(4, 3, INPUT_SIZE, INPUT_SIZE)
    with torch.no_grad():
        expected = model(batch).numpy()
    session = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    actual = session.run([OUTPUT_NAME], {INPUT_NAME: batch.numpy()})[0]

    difference = float(np.abs(expected - actual).max())
    print(f"ONNX сохранён: {onnx_path} ({onnx_path.stat().st_size / 1024 / 1024:.1f} МБ)")
    print(f"Наибольшее расхождение с исходной моделью: {difference:.2e}")
    if actual.shape != (4,) or difference > 1e-3:
        sys.exit("Ошибка: ONNX-модель выдаёт другие вероятности, чем исходная.")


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
    export_onnx(Path(sys.argv[1]), Path(sys.argv[2]))
    measure_speed(Path(sys.argv[2]))
