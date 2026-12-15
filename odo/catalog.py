"""私有来源目录。按内容和来源分别标识，跨库不自动认同字。"""

import argparse
import hashlib
import io
import json
import sqlite3
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps


def digest(data):
    return hashlib.sha256(data).hexdigest()


def pixels(im):
    gray = im.convert("L")
    return digest(str(gray.size).encode() + gray.tobytes())


def feature(im):
    g = ImageOps.autocontrast(im.convert("L"))
    if np.mean(g) > 127:
        g = ImageOps.invert(g)
    g = g.crop(g.getbbox()) if g.getbbox() else g
    return ImageOps.pad(g, (24, 24), color=0).tobytes()


def connect(root):
    root.mkdir(exist_ok=True, parents=True)
    db = sqlite3.connect(root / "catalog.sqlite", timeout=900)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS views(
      source TEXT, locator TEXT, raw TEXT, pixel TEXT, occurrence TEXT,
      native TEXT, label TEXT, section TEXT, feature BLOB,
      PRIMARY KEY(source,locator));
    CREATE INDEX IF NOT EXISTS by_pixel ON views(pixel);
    CREATE TABLE IF NOT EXISTS gaps(source TEXT,locator TEXT,reason TEXT);
    """)
    return db


def add(db, source, loc, occ, native, label, section, data):
    try:
        im = Image.open(io.BytesIO(data)) if isinstance(data, bytes) else data
        h = pixels(im)
        raw = digest(data) if isinstance(data, bytes) else None
        db.execute(
            "insert into views values(?,?,?,?,?,?,?,?,?)",
            (source, loc, raw, h, occ, native, label, section, feature(im)),
        )
    except (OSError, ValueError) as exc:
        db.execute("insert into gaps values(?,?,?)", (source, loc, str(exc)))


def hust(db, folder):
    for part, group in [
        ("deciphered", "K"),
        ("undeciphered", "U"),
        ("GuoXueDaShi_1390", "Q"),
    ]:
        base = folder / part
        labels = (
            {}
            if group == "U"
            else json.loads((base / "ID_to_chinese.json").read_text())
        )
        for p in sorted(base.rglob("*")):
            if p.suffix.lower() not in (".jpg", ".png"):
                continue
            loc = str(p.relative_to(folder))
            native = str(Path(loc).parent)
            label = labels.get(p.parent.name)
            add(
                db,
                "hust",
                loc,
                "hust:" + loc,
                native,
                label,
                "Q" if group == "K" and not label else group,
                p.read_bytes(),
            )


def obimd(db, root):
    data = json.loads((root / "data.json").read_text())
    for medium in ["Rubbing", "Facsimile"]:
        with zipfile.ZipFile(root / (medium.lower() + ".zip")) as z:
            files = {
                Path(n).name: n for n in z.namelist() if not n.startswith("__MACOSX")
            }
            for i, record in enumerate(data):
                name = Path(record[medium]).name
                if name not in files:
                    db.execute(
                        "insert into gaps values('obimd',?,?)", (name, "missing plate")
                    )
                    continue
                im = Image.open(io.BytesIO(z.read(files[name]))).convert("L")
                for j, group in enumerate(record["RecordUtilSentenceGroupVoList"]):
                    for k, ch in enumerate(group["RecordUtilOracleCharVoList"]):
                        occ = f"obimd:{i}:{j}:{k}"
                        loc = medium + ":" + occ
                        pos = ch.get("Position") or ""
                        if ch.get("SeatFont") or len(pos.split(",")) != 4:
                            db.execute(
                                "insert into gaps values('obimd',?,?)",
                                (loc, "placeholder or no bbox"),
                            )
                            continue
                        x, y, w, h = map(int, pos.split(","))
                        if (
                            min(x, y) < 0
                            or min(w, h) <= 0
                            or x + w > im.width
                            or y + h > im.height
                        ):
                            db.execute(
                                "insert into gaps values('obimd',?,?)",
                                (loc, "bbox outside"),
                            )
                            if (
                                x + w <= 0
                                or y + h <= 0
                                or x >= im.width
                                or y >= im.height
                                or min(w, h) <= 0
                            ):
                                continue
                        add(
                            db,
                            "obimd",
                            loc,
                            occ,
                            str(ch.get("Label")),
                            None,
                            "Q",
                            im.crop(
                                (
                                    max(0, x),
                                    max(0, y),
                                    min(im.width, x + w),
                                    min(im.height, y + h),
                                )
                            ),
                        )


def evobc(db, root):
    labels = json.loads((root / "evo-labels.json").read_text())
    with zipfile.ZipFile(root / "Data-CN.zip", metadata_encoding="gb18030") as z:
        for name in z.namelist():
            p = Path(name)
            if (
                p.suffix.lower() not in (".jpg", ".png", ".jpeg")
                or p.name.startswith(".")
                or "__MACOSX" in name
            ):
                continue
            if "OBC" not in p.parts and "_OBC_" not in name and "甲骨" not in name:
                continue
            key = p.parent.name
            add(
                db,
                "evobc",
                name,
                "evobc:" + name,
                key,
                labels.get(key, key),
                "Q",
                z.read(name),
            )


def inventory(db):
    rows = db.execute("""select source,count(*),count(distinct pixel), count(distinct occurrence),
      count(distinct native) from views group by source""")
    return {
        "sources": {
            s: {"views": v, "gray_pixels": p, "source_positions": o, "native_groups": n}
            for s, v, p, o, n in rows
        },
        "unique_gray_pixels": db.execute(
            "select count(distinct pixel) from views"
        ).fetchone()[0],
        "gaps": list(
            db.execute("select source,reason,count(*) from gaps group by source,reason")
        ),
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("source", choices=["hust", "obimd", "evobc", "stats"])
    ap.add_argument("--folder", type=Path)
    a = ap.parse_args()
    db = connect(a.root)
    if a.source != "stats":
        with db:
            for table in ["views", "gaps"]:
                db.execute(f"delete from {table} where source=?", (a.source,))
            globals()[a.source](db, a.folder or a.root)
            if not db.execute(
                "select 1 from views where source=?", (a.source,)
            ).fetchone():
                raise ValueError("未导入任何图像")
    print(json.dumps(inventory(db), indent=2))
