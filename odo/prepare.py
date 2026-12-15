"""先导分片。标签只在本地评分文件出现。"""

import argparse
import json
import random
import secrets
from pathlib import Path

import numpy as np

from .catalog import connect
from .union import Reader, build


def index(db):
    rows = db.execute("""select pixel,min(label),min(feature) from views
      where source='hust' group by pixel having count(distinct native)=1
      and min(section)='K' order by pixel""").fetchall()
    matrix = (
        np.frombuffer(b"".join(r[2] for r in rows), dtype=np.uint8)
        .reshape(-1, 576)
        .astype("f")
    )
    matrix /= np.maximum(np.linalg.norm(matrix, axis=1, keepdims=True), 1)
    return rows, matrix


def neighbors(rows, matrix, pixel, vec, exclude):
    v = np.frombuffer(vec, dtype=np.uint8).astype("f")
    scores = matrix @ (v / max(1, np.linalg.norm(v)))
    cards = []
    for j in np.argsort(-scores, kind="stable"):
        key, label, _ = rows[j]
        if key == pixel or key in exclude:
            continue
        cards.append(
            {
                "channel": "E1",
                "source": "HUST-OBC",
                "id": key,
                "label": label,
                "similarity": round(float(scores[j]), 5),
            }
        )
        if len(cards) == 5:
            break
    return cards


def prepare(db, folder, out, n, seed, excluded, root=None, mode="pilot"):
    build(db)
    reader = Reader(root or folder.parent, folder)
    condition = "where source='hust' and hust_ids=1" if mode == "pilot" else ""
    pool = db.execute(f"""select locator,pixel,feature,label,
        case when readings>1 or hust_ids>1 then 'Q' else section end,raw,source,occurrence
        from representatives {condition} order by pixel""").fetchall()
    skip = {
        p
        for p, h in db.execute("select pixel,raw from views where source='hust'")
        if h in excluded
    }
    eligible = [
        r for r in pool if r[1] not in skip and (mode != "heldout" or r[4] == "K")
    ]
    if not 0 < n <= len(eligible):
        raise ValueError("分片大小超出范围")
    choices = random.Random(seed).sample(eligible, n)
    out.mkdir(parents=True, exist_ok=False)
    held = skip | {r[1] for r in choices}
    rows, matrix = index(db)
    if mode == "heldout":
        banned = {r[3] for r in choices}
        held.update(r[0] for r in rows if r[1] in banned)
    key = {}
    for loc, pix, feat, label, section, raw, source, occ in choices:
        item = secrets.token_hex(10)
        im = reader.load(source, loc, pix)
        im.save(out / (item + ".png"))
        cards = neighbors(rows, matrix, pix, feat, held)
        (out / (item + ".json")).write_text(json.dumps(cards, ensure_ascii=False))
        key[item] = {
            "source": source,
            "occurrence": occ,
            "mode": mode,
            "raw": raw,
            "pixel": pix,
            "section": section,
            "label": label,
        }
    reader.close()
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("folder", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--n", type=int, required=True)
    p.add_argument("--seed", type=int, default=20261215)
    p.add_argument("--exclude", type=Path, nargs="*", default=[])
    p.add_argument("--mode", choices=["pilot", "union", "heldout"], default="pilot")
    a = p.parse_args()
    if a.n <= 0:
        p.error("n 必须为正数，按分片运行")
    excluded = {
        l.split()[0] for f in a.exclude for l in f.read_text().splitlines() if l.strip()
    }
    prepare(connect(a.root), a.folder, a.out, a.n, a.seed, excluded, a.root, a.mode)
