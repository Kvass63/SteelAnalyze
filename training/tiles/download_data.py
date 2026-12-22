"""Шаг 1. Докачивает архивы, которых не хватает: NEU, GC10 и Severstal.

Запуск:  python download_data.py
Уже скачанные архивы не трогает. Распаковывать их не нужно: следующий шаг читает снимки прямо из архивов.
"""
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT.parent))   # чтобы взять адреса из training/download_datasets.py

from download_datasets import DOWNLOADS, SOURCES

ARCHIVES = {
    "NEU": DOWNLOADS / "NEU.zip",
    "GC10": DOWNLOADS / "GC10.zip",
    "Severstal": DOWNLOADS / "severstal" / "severstal.zip",
}
URLS = {
    "NEU": SOURCES["NEU"],
    "GC10": SOURCES["GC10"],
    # Severstal: Steel Defect Detection, снимки 1600x256 с масками дефектов (архив около 1,7 ГБ)
    "Severstal": "https://www.kaggle.com/api/v1/datasets/download/ayushcl/severstal-steel-defect-detection",
}


def download(name: str, url: str, archive: Path) -> None:
    if archive.exists():
        print(f"[{name}] архив уже скачан: {archive}")
        return

    print(f"[{name}] скачивание...")
    archive.parent.mkdir(parents=True, exist_ok=True)
    partial = archive.with_suffix(".part")   # чтобы оборванная загрузка не выглядела готовым архивом
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    done = 0
    with urllib.request.urlopen(request) as response, open(partial, "wb") as file:
        total = int(response.headers.get("Content-Length") or 0)
        while chunk := response.read(1024 * 1024):
            file.write(chunk)
            done += len(chunk)
            print(f"\r  {done / 1024 / 1024:.0f} из {total / 1024 / 1024:.0f} МБ", end="")
    print()

    if (total and done != total) or not zipfile.is_zipfile(partial):
        sys.exit(f"[{name}] архив скачался не полностью. Запустите команду ещё раз.")
    partial.rename(archive)


def main() -> None:
    for name, archive in ARCHIVES.items():
        download(name, URLS[name], archive)
    print("\nГотово. Следующий шаг: python prepare_tiles.py")


if __name__ == "__main__":
    main()
