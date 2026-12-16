"""离线核验冻结包，不调用模型，不打印字形与答案。"""

import sys
from collections import Counter
from pathlib import Path

from PIL import Image

from .catalog import digest, pixels
from .materials import inventory, plate, prompt, read, vector, write
from .trial import sheet


def check(ok, description):
    if not ok:
        raise ValueError(description)


def verify(out):
    root = out.parent
    manifest = read(out / "manifest.json")
    check(len(manifest) == 2065, "清单数量")
    for name, h in manifest.items():
        check(digest((out / name).read_bytes()) == h, name)
    key = read(out / "vault/key.json")
    cards = read(out / "vault/cards.json")
    refs = read(out / "vault/references.json")
    gallery = read(out / "vault/gallery.json")
    groups, rows, feats, old, cross = inventory(root)
    targets = {r["pixel"] for r in key}
    check(
        len(key) == len(cards) == len(targets) == 2000 and not targets & (old | cross),
        "目标去重",
    )
    labels = {r["gold"] for r in key if r["section"] in "KH"}
    check(len(labels) == 1500 and None not in labels, "已释标签互斥")
    h = {r["gold"] for r in key if r["section"] == "H"}
    plates = set().union(*(plate(rows[p]) for p in targets))
    valid = {
        p
        for y, ps in groups["K"].items()
        if y not in h
        for p in ps
        if p not in targets and not plate(rows[p]) & plates
    }
    check(sorted(valid) == gallery and set(refs) <= valid, "整库遮断")
    check({p for card in cards for _, _, p in card} == set(refs), "来源清单")
    for p, items in refs.items():
        check(items == [list(x) for x in rows[p]], "参考来源")
        for _, _, _, loc, raw in items:
            check(
                digest((root.parent / "HUST-OBC" / loc).read_bytes()) == raw, "参考原图"
            )
    counts = Counter()
    u = set()
    q = set()
    sizes = []
    historical = Counter()
    source = Counter()
    for i, (item, card) in enumerate(zip(key, cards, strict=True)):
        k, p, y = item["section"], item["pixel"], item["gold"]
        check(
            (item["board"], item["cell"], item["id"])
            == (i // 100 + 1, i % 100 + 1, f"ODO1-{i + 1:04}"),
            "位置",
        )
        counts[k] += 1
        if item["prior600_label"]:
            historical[k] += 1
        if min(item["size"]) < 20:
            sizes.append(item["id"])
        tile = Image.open(out / "tiles" / f"{i}.png")
        check(
            pixels(tile) == p and not tile.info and list(tile.size) == item["size"],
            "匿名原图",
        )
        check(item["sources"] == [list(x) for x in rows[p]], "目标来源")
        for _, _, _, loc, raw in rows[p]:
            check(
                digest((root.parent / "HUST-OBC" / loc).read_bytes()) == raw, "目标原图"
            )
        if k in "KH":
            ps = [
                v
                for v in groups["K"][y]
                if v not in targets and not plate(rows[v]) & plates
            ]
            check(
                p in groups["K"][y]
                and ps
                and (vector(feats, ps) @ vector(feats, [p]).T).min() < 0.98,
                "遮断前参考",
            )
        elif k == "U":
            n = rows[p][0][2]
            check(y is None and p in groups["U"][n], "未释")
            u.add(n)
            source[n.split("/")[1]] += 1
        elif k == "Q":
            pair = tuple(sorted({r[1] for r in rows[p]}))
            check(y is None and p in groups["Q"][pair], "冲突")
            q.add(pair)
        ids = [c[2] for c in card]
        check(
            len(card) == len(set(ids)) == 5
            and all(
                rows[v][0][1] == a and a not in h and len(a) == 1 and 0 <= s <= 1
                for a, s, v in card
            ),
            "参考标签",
        )
        check((vector(feats, ids) @ vector(feats, [p]).T).max() < 0.98, "近复制")
    check(len(u) == 400 and len(q) == 100, "来源组去重")
    for j in range(20):
        start = j * 100
        name = f"{j + 1:02}"
        check(
            Counter(x["section"] for x in key[start : start + 100])
            == {"K": 40, "H": 35, "U": 20, "Q": 5},
            "分层",
        )
        check(
            sheet(out / "tiles", start, 100)
            == (out / "boards" / f"{name}.png").read_bytes(),
            "拼图",
        )
        for t in "AB":
            text = (out / t / f"{name}.txt").read_text()
            check(
                text == prompt(None if t == "A" else cards[start : start + 100]), "提示"
            )
    return {
        "manifest_sha256": digest((out / "manifest.json").read_bytes()),
        "files": len(manifest),
        "sections": counts,
        "U_groups": source,
        "gallery": len(valid),
        "reference_slots": len(cards) * 5,
        "reference_pixels": len(refs),
        "prior600_label_overlap": historical,
        "plate_number_known": sum(bool(plate(rows[p])) for p in targets),
        "short_edge_below_20": sizes,
        "boards": 20,
        "prompts": 40,
    }


if __name__ == "__main__":
    result = verify(Path(sys.argv[1]))
    print(result)
    if len(sys.argv) > 2:
        write(Path(sys.argv[2]), result)
