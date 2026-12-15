"""本地检索。以额外五百个字类复核策略，测试期间不调参。"""

import collections
import json
import random
import sys
from pathlib import Path

import numpy as np

from .analyze import metric
from .catalog import connect
from .prepare import index


def normalize(arr):
    return arr / np.maximum(np.linalg.norm(arr, axis=1, keepdims=True), 1e-8)


def blur(m):
    imgs = m.reshape(-1, 24, 24)
    for axis in [1, 2]:
        pad = [(0, 0)] * 3
        pad[axis] = (1, 1)
        x = np.pad(imgs, pad)
        imgs = (
            2 * np.take(x, range(1, 25), axis)
            + np.take(x, range(24), axis)
            + np.take(x, range(2, 26), axis)
        ) / 4
    return normalize(imgs.reshape(-1, 576))


def evaluate(folder):
    root = folder.parent
    db = connect(root)
    rows, m = index(db)
    keys = json.loads((folder / "key.json").read_text())
    hashes = set()
    for f in (root.parent / "blind-test").glob("batch-*/SHA256SUMS"):
        hashes.update(l.split()[0] for l in f.read_text().splitlines())
    for f in root.glob("*/key.json"):
        old = json.loads(f.read_text())
        if isinstance(old, dict):
            hashes.update(r.get("raw") for r in old.values())
    skip = {
        p
        for p, h in db.execute("select pixel,raw from views where source='hust'")
        if h in hashes
    }
    groups = collections.defaultdict(list)
    excluded_labels = {e[1] for e in keys}
    for i, (p, y, _) in enumerate(rows):
        if p in skip:
            excluded_labels.add(y)
        else:
            groups[y].append(i)
    rng = random.Random(2026121503)
    held = [
        rng.choice(groups[y])
        for y in rng.sample(
            sorted(y for y in groups if len(y) == 1 and y not in excluded_labels), 500
        )
    ]
    assert not {rows[i][1] for i in held} & excluded_labels
    heldset = set(held)
    refs = np.array(
        [
            i
            for i, r in enumerate(rows)
            if i not in heldset and r[0] not in skip and r[1] not in excluded_labels
        ]
    )
    smooth = blur(m)
    output = []
    for i in range(0, len(held), 25):
        ids = held[i : i + 25]
        raw = m[ids] @ m[refs].T
        sm = smooth[ids] @ smooth[refs].T
        padded = np.pad(smooth[ids].reshape(-1, 24, 24), ((0, 0), (1, 1), (1, 1)))
        offsets = np.stack(
            [padded[:, a : a + 24, b : b + 24] for a in range(3) for b in range(3)],
            axis=1,
        )
        shift = (
            (normalize(offsets.reshape(-1, 576)) @ smooth[refs].T)
            .reshape(len(ids), 9, -1)
            .max(axis=1)
        )
        for j, ix in enumerate(ids):
            rec = {"pixel": rows[ix][0], "label": rows[ix][1]}
            for name, s in [
                ("raw", raw),
                ("blur", sm),
                ("shift", shift),
                ("mix", (raw + shift) * 0.5),
            ]:
                ids5 = np.argsort(np.where(raw[j] >= 0.98, 1, -s[j]), kind="stable")[:5]
                top = [rows[refs[k]][1] for k in ids5]
                rec[name] = top
            output.append(rec)
    stats = {}
    gold = [x["label"] for x in output]
    for name in ["raw", "blur", "shift", "mix"]:
        preds = [x[name][0] for x in output]
        stats[name] = metric(gold, preds)
        stats[name]["recall5"] = sum(x["label"] in x[name] for x in output)
        for k in [2, 3, 5]:
            stats[name + str(k)] = metric(
                gold,
                [x[name][0] if len(set(x[name][:k])) == 1 else "?" for x in output],
            )
    (root / "local-validation.json").write_text(json.dumps(output, ensure_ascii=False))
    return {"gallery": len(refs), "metrics": stats}


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), indent=2))
