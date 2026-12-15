"""冻结类别均衡样本，分离盲推与开放字典辅助实验。"""

import argparse
import collections
import json
import random
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .catalog import connect, digest
from .prepare import index
from .run import cli


def freeze(root, out):
    db = connect(root)
    skip = set()
    for f in (root.parent / "blind-test").glob("batch-*/SHA256SUMS"):
        skip.update(l.split()[0] for l in f.read_text().splitlines())
    for f in root.glob("*/key.json"):
        records = json.loads(f.read_text())
        if isinstance(records, dict):
            skip.update(v.get("raw") for v in records.values())
    blocked = {
        p
        for h, p in db.execute("select raw,pixel from views where source='hust'")
        if h in skip
    }
    rows, mat = index(db)
    groups = collections.defaultdict(list)
    for j, (p, label, feat) in enumerate(rows):
        if p not in blocked and label and len(label) == 1:
            groups[label].append(j)
    rng = random.Random(2026121501)
    ids = [rng.choice(groups[l]) for l in rng.sample(sorted(groups), 100)]
    excluded = set(ids) | {j for j, r in enumerate(rows) if r[0] in blocked}
    out.mkdir()
    targets = []
    cards = []
    for i, j in enumerate(ids):
        pix, label, _ = rows[j]
        loc, raw = db.execute(
            "select locator,raw from views where source='hust' and pixel=? order by locator limit 1",
            (pix,),
        ).fetchone()
        f = root.parent / "HUST-OBC" / loc
        if digest(f.read_bytes()) != raw:
            raise ValueError("source changed")
        im = Image.open(f).convert("L")
        im.info.clear()
        im.save(out / f"{i}.png")
        scores = mat @ mat[j]
        top = []
        for k in np.argsort(-scores, kind="stable"):
            if k in excluded or scores[k] >= 0.98:
                continue
            top.append([rows[k][1], round(float(scores[k]), 4), rows[k][0]])
            if len(top) == 15:
                break
        cards.append(top)
        targets.append([raw, label, pix])
    for name, data in [("key", targets), ("cards", cards)]:
        (out / (name + ".json")).write_text(json.dumps(data, ensure_ascii=False))
    print(digest((out / "key.json").read_bytes()))


def sheet(out, start, n):
    cols = {1: 1, 5: 5, 10: 5, 20: 5, 100: 10}[n]
    board = Image.new("L", (cols * 152, n // cols * 180), 255)
    draw = ImageDraw.Draw(board)
    for i in range(n):
        x, y = i % cols * 152, i // cols * 180
        im = ImageOps.contain(Image.open(out / f"{i + start}.png"), (140, 148))
        board.paste(im, (x + (152 - im.width) // 2, y + 24))
        draw.rectangle((x, y, x + 151, y + 179), outline=195)
        draw.text((x + 5, y + 2), str(i + 1), fill=0, font_size=16)
    import io

    buf = io.BytesIO()
    board.save(buf, format="PNG")
    return buf.getvalue()


def run(out, t, n, start, detail):
    name = f"{t}-{n}-{start}-{detail}"
    dest = out / (name + ".json")
    if dest.exists():
        return
    img = sheet(out, start, n)
    body = f"""甲骨文识别研究。禁止任何工具、搜索、OCR和读文件。图中共{n}个编号，每格独立，不用其他格猜测。按编号升序给最可能现代对应汉字，优先繁体原字，证据不足写?，禁止硬猜。仅输出JSON数组，恰好{n}项，每项为单个汉字或?的字符串，不写编号，不要代码围栏。"""
    if detail == "full":
        body += """改为每项一个数组，按顺序给出[首选单字或?,图像质量,纯形态描述,结构拆分,候选依据,语义假说,反证,最终状态及不确定性和所需证据]，全部字段中文字符串。"""
    if t == "B":
        cards = json.loads((out / "cards.json").read_text())
        body += "下列是各编号另外五幅已释参考图的像素相似检索结果（字和相似度百分数），可重复，可能全错。结合图形反证后独立决定，不限于这些候选。\n"
        body += "\n".join(
            str(i + 1) + " " + " ".join(f"{l}{round(s * 100)}" for l, s, _ in row[:5])
            for i, row in enumerate(cards[start : start + n])
        )
    cfg = json.loads(Path("configs/v1.json").read_text())
    lock = dest.with_suffix(".pending")
    lock.touch(exist_ok=False)
    now = time.monotonic()
    raw, meta = cli(cfg, body, img)
    record = {
        "raw": raw,
        "meta": meta,
        "config": cfg,
        "seconds": round(time.monotonic() - now, 2),
        "prompt": body,
        "image_sha": digest(img),
    }
    lock.write_text(json.dumps(record, ensure_ascii=False))
    ans = json.loads(raw)
    print(name, len(ans), meta, flush=True)
    if len(ans) != n:
        raise ValueError("length")
    lock.rename(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    p.add_argument("action", choices=["freeze", "A", "B", "pair"])
    p.add_argument("--size", type=int, default=100)
    p.add_argument("--start", type=int, default=0)
    p.add_argument("--detail", choices=["full", "short"], default="short")
    a = p.parse_args()
    if a.action == "freeze":
        freeze(a.out.parent, a.out)
    else:
        for t in "AB" if a.action == "pair" else a.action:
            run(a.out, t, a.size, a.start, a.detail)
