"""从已索引的本地 HUST-OBC 重建百字实验图像，逐请求校验摘要。"""

import io
import sqlite3
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from .catalog import digest
from .paired import read
from .trial import sheet


def verify(catalog, source, results):
    db = sqlite3.connect(catalog.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        lookup = dict(
            db.execute(
                "select raw,locator from views where source='hust' and section='K'"
            )
        )
    finally:
        db.close()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        for i, row in enumerate(read(results / "check.json")):
            h = row["hash"]
            data = (source / lookup[h]).read_bytes()
            if digest(data) != h:
                raise ValueError(f"原图摘要不符，位置 {i}")
            im = Image.open(io.BytesIO(data)).convert("L")
            im.info.clear()
            im.save(root / f"{i}.png")
        boards = {}
        files = sorted(results.glob("[AB]-*-*-*.json")) + [
            results / "shift.json",
            results / "masked.json",
        ]
        for f in files:
            if "-" in f.stem:
                _, n, start, _ = f.stem.split("-")
                key = int(start), int(n)
            else:
                key = 0, 100
            if key not in boards:
                boards[key] = digest(sheet(root, *key))
            if boards[key] != read(f)["image_sha"]:
                raise ValueError(f"拼图摘要不符 {f.name}，请核对 Pillow 和字体环境")
        return len(boards), len(files)


if __name__ == "__main__":
    print(verify(Path(sys.argv[1]), Path(sys.argv[2]), Path("results/compression")))
