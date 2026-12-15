"""按已知类分组的多视图检索实验。受控使用分组，不用于单图榜。"""

import json
import random
import sys
from pathlib import Path

import numpy as np

from .analyze import metric
from .catalog import connect
from .prepare import index


def experiment(folder):
    root = folder.parent
    db = connect(root)
    targets = json.loads((folder / "key.json").read_text())
    rows, m = index(db)
    lookup = {x[0]: i for i, x in enumerate(rows)}
    rng = random.Random(2026121502)
    skip = set()
    for f in (root.parent / "blind-test").glob("batch-*/SHA256SUMS"):
        skip.update(l.split()[0] for l in f.read_text().splitlines())
    for f in root.glob("*/key.json"):
        records = json.loads(f.read_text())
        if isinstance(records, dict):
            skip.update(v.get("raw") for v in records.values())
    banned = {
        lookup[p]
        for p, h in db.execute("select pixel,raw from views where source='hust'")
        if p in lookup and h in skip
    }
    groups = {}
    for i, (_, y, _) in enumerate(rows):
        if i not in banned:
            groups.setdefault(y, []).append(i)
    q = []
    for _, y, p in targets:
        if len(groups.get(y, [])) >= 3:
            q.append([lookup[p]] + rng.sample(groups[y], 2))
    held = list(banned | {i for ids in q for i in ids})
    gold = [rows[ids[0]][1] for ids in q]
    scores = m[np.array(q).flatten()] @ m.T
    scores[:, held] = -1
    scores = scores.reshape(len(q), 3, -1)
    result = {}
    for threshold in [0.98, 0.90, 0.85]:
        # 同一参考集，排除与任一查询视图过于相似的图
        valid = np.max(scores, axis=1) < threshold
        for k in [1, 3]:
            pooled = np.where(valid, scores[:, :k].mean(axis=1), -1)
            pred = [rows[int(i)][1] for i in pooled.argmax(axis=1)]
            result[f"{threshold}/{k}"] = metric(gold, pred)
    return result


if __name__ == "__main__":
    print(json.dumps(experiment(Path(sys.argv[1])), indent=2))
