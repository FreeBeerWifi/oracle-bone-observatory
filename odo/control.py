"""同一百图的标签遮断。B 的提示完全不变，只换参考库。"""

import json
import shutil
import sys
from pathlib import Path

import numpy as np

from .catalog import connect
from .prepare import index


def prepare(src, dest, shift=False):
    rows, m = index(connect(src.parent))
    key = json.loads((src / "key.json").read_text())
    labels = {r[1] for r in key}
    old = set()
    for f in (src.parent.parent / "blind-test").glob("batch-*/SHA256SUMS"):
        old.update(line.split()[0] for line in f.read_text().splitlines())
    for f in src.parent.glob("*/key.json"):
        prior = json.loads(f.read_text())
        if isinstance(prior, dict):
            old.update(v.get("raw") for v in prior.values())
    db = connect(src.parent)
    omit = {
        p
        for p, h in db.execute("select pixel,raw from views where source='hust'")
        if h in old
    }
    lookup = {r[0]: i for i, r in enumerate(rows)}
    targets = {r[2] for r in key}
    excluded = {
        i
        for i, r in enumerate(rows)
        if (r[1] in labels and not shift) or r[0] in omit or r[0] in targets
    }
    if shift:
        from .local_eval import blur, normalize

        sm = blur(m)
        ids = [lookup[r[2]] for r in key]
        pad = np.pad(sm[ids].reshape(-1, 24, 24), ((0, 0), (1, 1), (1, 1)))
        offsets = np.stack(
            [pad[:, a : a + 24, b : b + 24] for a in range(3) for b in range(3)], axis=1
        )
        ranked = (
            (normalize(offsets.reshape(-1, 576)) @ sm.T)
            .reshape(len(ids), 9, -1)
            .max(axis=1)
        )
    dest.mkdir()
    cards = []
    for i, (_, _, pix) in enumerate(key):
        sims = m @ m[lookup[pix]]
        metric = ranked[i] if shift else sims
        matches = []
        for j in np.argsort(-metric, kind="stable"):
            if j in excluded or sims[j] >= 0.98:
                continue
            matches.append([rows[j][1], round(float(metric[j]), 4), rows[j][0]])
            if len(matches) == 15:
                break
        cards.append(matches)
        shutil.copyfile(src / f"{i}.png", dest / f"{i}.png")
    if not shift:
        assert not labels & {r[0] for row in cards for r in row}
    (dest / "cards.json").write_text(json.dumps(cards, ensure_ascii=False))


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]), "--shift" in sys.argv)
