"""Нарезка снимка на квадраты и правило «дефект / чисто / спорно».

Этим модулем пользуются и подготовка данных, и обучение, и проверка сети,
поэтому квадраты везде режутся одинаково.
"""
from dataclasses import dataclass

import cv2
import numpy as np

TILE_SIZE = 256       # сторона квадрата на исходном снимке, пикселей
STRIDE = 128          # шаг между квадратами: соседние перекрываются наполовину
INPUT_SIZE = 224      # до такого размера квадрат сжимается перед подачей в сеть

# Правило разметки
MIN_DEFECT_PART = 0.5   # в квадрат попала хотя бы половина дефекта -> «дефект»
MIN_TILE_PART = 0.2     # дефект занимает хотя бы 20 % квадрата -> «дефект»
# Поправка для узких дефектов длиннее квадрата (сварные швы): половина считается не от всего дефекта,
# а от той его части, которая вообще может поместиться в квадрат. False — выключить поправку.
LONG_DEFECT_RULE = True

DEFECT = "defect"
CLEAN = "clean"
UNSURE = "unsure"       # спорный квадрат: в обучение не берётся


@dataclass
class Defect:
    """Один дефект на снимке: рамка, а если известна точная форма — ещё и маска внутри этой рамки."""
    kind: str
    x1: int
    y1: int
    x2: int
    y2: int
    mask: np.ndarray | None = None   # True там, где дефект; размер (y2 - y1) x (x2 - x1)

    def area(self) -> int:
        if self.mask is not None:
            return int(self.mask.sum())
        return (self.x2 - self.x1) * (self.y2 - self.y1)

    def area_to_fit(self, tile_width: int, tile_height: int) -> float:
        """Сколько пикселей дефекта может поместиться в квадрат. Для дефекта меньше квадрата это вся его площадь."""
        if not LONG_DEFECT_RULE:
            return self.area()
        part_x = min(1, tile_width / (self.x2 - self.x1))
        part_y = min(1, tile_height / (self.y2 - self.y1))
        return self.area() * part_x * part_y

    def area_inside(self, tile: tuple[int, int, int, int]) -> int:
        """Сколько пикселей дефекта попало в квадрат."""
        x, y, width, height = tile
        left, right = max(self.x1, x), min(self.x2, x + width)
        top, bottom = max(self.y1, y), min(self.y2, y + height)
        if left >= right or top >= bottom:
            return 0
        if self.mask is not None:
            return int(self.mask[top - self.y1:bottom - self.y1, left - self.x1:right - self.x1].sum())
        return (right - left) * (bottom - top)


def positions(length: int) -> list[int]:
    """Начала квадратов вдоль одной стороны снимка. Последний квадрат сдвигается к краю кадра."""
    if length <= TILE_SIZE:
        return [0]
    result = list(range(0, length - TILE_SIZE, STRIDE))
    result.append(length - TILE_SIZE)
    return result


def make_tiles(width: int, height: int) -> list[tuple[int, int, int, int]]:
    """Все квадраты снимка (x, y, ширина, высота), слева направо и сверху вниз.

    Если сторона снимка меньше квадрата, по ней берётся весь снимок.
    """
    tile_width, tile_height = min(width, TILE_SIZE), min(height, TILE_SIZE)
    return [(x, y, tile_width, tile_height) for y in positions(height) for x in positions(width)]


def label_tile(tile: tuple[int, int, int, int], defects: list[Defect]) -> tuple[str, list[str], list[str]]:
    """Возвращает метку квадрата, виды дефектов, из-за которых он «дефект», и виды, которых он касается."""
    tile_area = tile[2] * tile[3]
    found, touched = set(), set()
    for defect in defects:
        inside = defect.area_inside(tile)
        if inside == 0:
            continue
        touched.add(defect.kind)
        if inside >= MIN_DEFECT_PART * defect.area_to_fit(tile[2], tile[3]) or inside >= MIN_TILE_PART * tile_area:
            found.add(defect.kind)

    label = DEFECT if found else UNSURE if touched else CLEAN
    return label, sorted(found), sorted(touched)


def decode_rle(text: str, width: int, height: int) -> np.ndarray:
    """Маска Severstal. Строка — пары «начало длина»; пиксели считаются с 1, сверху вниз, столбец за столбцом."""
    numbers = np.array(text.split(), dtype=int)
    flat = np.zeros(width * height, dtype=bool)
    for start, length in zip(numbers[0::2], numbers[1::2]):
        flat[start - 1:start - 1 + length] = True
    return flat.reshape(width, height).T   # столбцы шли подряд, поэтому сначала (ширина, высота), затем поворот


def mask_to_defects(mask: np.ndarray, kind: str) -> list[Defect]:
    """Делит маску на связные области: каждая область — отдельный дефект."""
    count, regions, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    defects = []
    for i in range(1, count):   # область 0 — это фон
        x, y, width, height = (int(value) for value in stats[i, :4])
        defects.append(Defect(kind, x, y, x + width, y + height, regions[y:y + height, x:x + width] == i))
    return defects


def decode_image(data: bytes) -> np.ndarray:
    """Снимок из байтов файла jpg или png, порядок каналов RGB."""
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("файл не читается как изображение")
    return cv2.cvtColor(image, cv2.COLOR_BGR2RGB)


def cut_tile(image: np.ndarray, tile: tuple[int, int, int, int]) -> np.ndarray:
    """Вырезает квадрат и сжимает его до размера входа сети."""
    x, y, width, height = tile
    return cv2.resize(image[y:y + height, x:x + width], (INPUT_SIZE, INPUT_SIZE), interpolation=cv2.INTER_LINEAR)
