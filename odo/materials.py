"""仅本地构建百图配对材料。私有索引、评分键与模型输入分开。"""

import json
import random
import re
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

from .catalog import digest, pixels
from .local_eval import blur, normalize
from .trial import sheet

SEED = 20261216
PROMPT = """甲骨文识别研究。仅用图像和本条消息允许的信息。禁止工具、检索、OCR、文件、元数据和历史会话。100 格相互独立，勿参考其他格推测。按图上编号 1 至 100 升序，输出 JSON 数组，恰好 100 个字符串，每项为一个最可能的对应汉字（优先繁体原字）或半角问号 ?。证据不足即填 ?，禁止硬猜、跳号或合并。不要解释或代码围栏。"""


def prompt(cards):
    if cards is None:
        return PROMPT
    lines = [
        PROMPT
        + "以下各行给出同编号图的五个外部参考标签和相似度百分数，可能重复或全错。独立比对字形与反证，不限于这些候选。"
    ]
    for i, row in enumerate(cards, 1):
        lines.append(
            str(i)
            + " "
            + " ".join(f"{label}{round(score * 100)}" for label, score, _ in row)
        )
    return "\n".join(lines)


def read(p):
    return json.loads(p.read_text())


def write(p, x):
    p.write_text(json.dumps(x, ensure_ascii=False, indent=1) + "\n")


def history(root, db):
    hashes = {
        line.split()[0]
        for f in (root.parent / "blind-test").glob("batch-*/SHA256SUMS")
        for line in f.read_text().splitlines()
        if "images/" in line
    }
    old = {r[2] for r in read(root / "t100/key.json")}
    old.update(r["pixel"] for r in read(root / "local-validation.json"))
    for name in ["pilot", "joint", "three", "held"]:
        old.update(r["pixel"] for r in read(root / name / "key.json").values())
    found = {
        h: p
        for h, p in db.execute("select raw,pixel from views where source='hust'")
        if h in hashes
    }
    if len(hashes) != 110 or found.keys() != hashes:
        raise ValueError("历史清单缺失或不匹配")
    return old | set(found.values())


def inventory(root):
    db = sqlite3.connect(
        (root / "catalog.sqlite").resolve().as_uri() + "?mode=ro", uri=True
    )
    old = history(root, db)
    cross = {
        p
        for (p,) in db.execute(
            "select pixel from views group by pixel having count(distinct source)>1"
        )
    }
    rows = defaultdict(list)
    feats = {}
    for p, s, y, n, loc, h, feat in db.execute(
        "select pixel,section,label,native,locator,raw,feature from views where source='hust' and section in ('K','U') order by pixel,locator"
    ):
        if p in old or p in cross or max(feat) == min(feat):
            continue
        rows[p].append((s, y, n, loc, h))
        feats[p] = feat
    db.close()
    groups = {k: defaultdict(list) for k in "KUQ"}
    for p, items in rows.items():
        labels = tuple(sorted({r[1] for r in items if r[1]}))
        if all(r[0] == "K" for r in items):
            if len(labels) == 1:
                groups["K"][labels[0]].append(p)
            elif len(labels) > 1:
                groups["Q"][labels].append(p)
        elif not labels and len({r[2] for r in items}) == 1:
            groups["U"][items[0][2]].append(p)
    return groups, rows, feats, old, cross


def plate(items):
    return {int(m) for row in items for m in re.findall(r"合([0-9]+)", row[3])}


def select(groups, rows, feats, rng):
    known = groups["K"]
    choices = {
        y: rng.choice(v) for y, v in known.items() if len(v) >= 2 and len(y) == 1
    }
    # 先固定来源组与冲突组，再用所有候选的可识别合集号做保守筛除。
    pools = {k: [] for k in "KHUQ"}
    u = groups["U"]
    for src, count in [("L", 189), ("X", 97), ("Y+H", 114)]:
        bins = [n for n in u if n.split("/")[1] == src]
        pools["U"].extend(rng.choice(u[n]) for n in rng.sample(bins, count))
    pools["Q"] = [
        rng.choice(groups["Q"][pair]) for pair in rng.sample(sorted(groups["Q"]), 100)
    ]
    plates = set().union(
        *(plate(rows[x]) for x in list(choices.values()) + pools["Q"] + pools["U"])
    )
    eligible = []
    for y, p in choices.items():
        others = [x for x in known[y] if x != p and not plate(rows[x]) & plates]
        if others and (vector(feats, others) @ vector(feats, [p]).T).min() < 0.97999:
            eligible.append(y)
    labels = rng.sample(eligible, 1500)
    labels.sort(key=lambda y: len(known[y]))
    for j in range(0, 1500, 15):
        block = labels[j : j + 15]
        rng.shuffle(block)
        for i, y in enumerate(block):
            pools["K" if i < 8 else "H"].append(choices[y])
    for values in pools.values():
        rng.shuffle(values)
    targets = []
    for b in range(20):
        board = [
            (k, p)
            for k, v in pools.items()
            for p in v[b * (len(v) // 20) : (b + 1) * (len(v) // 20)]
        ]
        rng.shuffle(board)
        targets.extend(board)
    return targets


def vector(feats, ids):
    return normalize(
        np.frombuffer(b"".join(feats[p] for p in ids), dtype=np.uint8)
        .reshape(-1, 576)
        .astype("f")
    )


def retrieve(targets, refs, rows, feats):
    m = vector(feats, refs)
    smooth = blur(m)
    cards = []
    for i in range(0, len(targets), 25):
        chunk = targets[i : i + 25]
        x = vector(feats, chunk)
        raw = x @ m.T
        pad = np.pad(blur(x).reshape(-1, 24, 24), ((0, 0), (1, 1), (1, 1)))
        shifts = np.stack(
            [pad[:, a : a + 24, b : b + 24] for a in range(3) for b in range(3)], axis=1
        )
        sim = (
            (normalize(shifts.reshape(-1, 576)) @ smooth.T)
            .reshape(len(chunk), 9, -1)
            .max(axis=1)
        )
        for j in range(len(chunk)):
            top = []
            for k in np.argsort(-sim[j], kind="stable"):
                if raw[j, k] >= 0.98:
                    continue
                p = refs[k]
                top.append([rows[p][0][1], round(float(sim[j, k]), 5), p])
                if len(top) == 5:
                    break
            if len(top) != 5:
                raise ValueError("参考不足")
            cards.append(top)
    return cards


def build(root, out):
    groups, rows, feats, old, cross = inventory(root)
    selected = select(groups, rows, feats, random.Random(SEED))
    targets = [p for _, p in selected]
    banned = {rows[p][0][1] for k, p in selected if k == "H"}
    plates = set().union(*(plate(rows[p]) for p in targets))
    refs = sorted(
        p
        for y, ps in groups["K"].items()
        if y not in banned
        for p in ps
        if not plate(rows[p]) & plates
    )
    refs = sorted(set(refs) - set(targets))
    cards = retrieve(targets, refs, rows, feats)
    out.mkdir(mode=0o700)
    for name in ("vault", "tiles", "boards", "A", "B"):
        (out / name).mkdir()
    vault = out / "vault"
    key = []
    historical = {r["label"] for r in read(root / "local-validation.json")} | {
        r[1] for r in read(root / "t100/key.json")
    }
    for i, (k, p) in enumerate(selected):
        item = rows[p][0]
        path = root.parent / "HUST-OBC" / item[3]
        if digest(path.read_bytes()) != item[4]:
            raise ValueError("原图摘要异常")
        im = Image.open(path).convert("L")
        if pixels(im) != p or im.getextrema()[0] == im.getextrema()[1]:
            raise ValueError("解码失败或空白")
        im.info.clear()
        im.save(out / "tiles" / f"{i}.png")
        key.append(
            {
                "id": f"ODO1-{i + 1:04}",
                "board": 1 + i // 100,
                "cell": 1 + i % 100,
                "section": k,
                "pixel": p,
                "gold": item[1] if k in "KH" else None,
                "sources": rows[p],
                "size": im.size,
                "prior600_label": k in "KH" and item[1] in historical,
            }
        )
    write(vault / "key.json", key)
    write(vault / "cards.json", cards)
    write(vault / "references.json", {p: rows[p] for card in cards for _, _, p in card})
    write(vault / "gallery.json", refs)
    for b in range(20):
        name = f"{b + 1:02}"
        (out / "boards" / (name + ".png")).write_bytes(
            sheet(out / "tiles", b * 100, 100)
        )
        for t in "AB":
            data = cards[100 * b : 100 * b + 100] if t == "B" else None
            (out / t / (name + ".txt")).write_text(prompt(data))
    write(
        out / "plan.json",
        {
            "seed": SEED,
            "model": "gpt-6.3-astra",
            "effort": "medium",
            "calibration": ["01", "02"],
            "boards": [f"{x:02}" for x in range(1, 21)],
            "tracks": ["A", "B"],
            "size": 100,
            "gallery": len(refs),
            "excluded_prior": len(old),
            "excluded_cross": len(cross),
            "plates": len(plates),
            "eligible_groups": {k: len(v) for k, v in groups.items()},
            "source": "HUST-OBC",
        },
    )
    manifest = {
        str(p.relative_to(out)): digest(p.read_bytes())
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    write(out / "manifest.json", manifest)
    print(digest((out / "manifest.json").read_bytes()))


if __name__ == "__main__":
    build(Path(sys.argv[1]), Path(sys.argv[2]))
