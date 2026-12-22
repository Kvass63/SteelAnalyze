"""Сеть «есть ли дефект в квадрате»: EfficientNet-B0 с одним выходом."""
import os

# Отключает длинное предупреждение Windows о символических ссылках при скачивании весов; на работу не влияет
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import timm
import torch
import torch.nn as nn


class TileNet(nn.Module):
    """Вход — квадраты N x 3 x 224 x 224, RGB, значения от 0 до 1. Выход — N чисел.

    В обучении используется метод score: число от минус до плюс бесконечности, так функция потерь считается точнее.
    В работе (forward) число переводится в вероятность дефекта от 0 до 1.
    """

    def __init__(self, pretrained: bool = True):
        super().__init__()
        self.backbone = timm.create_model("efficientnet_b0", pretrained=pretrained, num_classes=1)

        # Новый последний слой начинает почти с нулей: до обучения сеть отвечает «50 на 50», а не случайно с большой уверенностью
        nn.init.normal_(self.backbone.classifier.weight, std=0.01)
        nn.init.zeros_(self.backbone.classifier.bias)

        # Готовые веса обучались на снимках с такой нормализацией. Она спрятана внутрь сети,
        # чтобы в приложении на C# её не нужно было повторять.
        self.register_buffer("mean", torch.tensor([0.485, 0.456, 0.406]).view(1, 3, 1, 1))
        self.register_buffer("std", torch.tensor([0.229, 0.224, 0.225]).view(1, 3, 1, 1))

    def score(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone((x - self.mean) / self.std).squeeze(1)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return torch.sigmoid(self.score(x))
