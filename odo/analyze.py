"""按冻结顺序评分，不纠正长度或移动预测位置。"""

import collections
import json
import sys
from pathlib import Path


def metric(gold, pred):
    if len(gold) != len(pred):
        raise ValueError("无法对齐")
    correct = sum(x == y for x, y in zip(gold, pred))
    abstain = pred.count("?")
    return {
        "n": len(pred),
        "correct": correct,
        "wrong": len(pred) - correct - abstain,
        "abstain": abstain,
    }


def pool(row, k):
    return collections.Counter(c[0] for c in row[:k]).most_common(1)[0][0]


def evaluate(folder):
    keys = json.loads((folder / "key.json").read_text())
    cards = json.loads((folder / "cards.json").read_text())
    labels = [r[1] for r in keys]
    assert len(set(labels)) == len(keys) == len(cards) == 100
    assert not {r[2] for r in keys} & {c[2] for row in cards for c in row}
    stats = {}
    for k in [1, 3, 5, 15]:
        stats["vote" + str(k)] = metric(labels, [pool(row, k) for row in cards])
    stats["top5_contains"] = sum(
        y in [c[0] for c in r[:5]] for y, r in zip(labels, cards)
    )
    stats["top15_contains"] = sum(y in [c[0] for c in r] for y, r in zip(labels, cards))
    for f in sorted(folder.glob("*-*-*-*.json")):
        _t, n, start, mode = f.stem.split("-")
        start = int(start)
        n = int(n)
        data = json.loads(f.read_text())
        pred = json.loads(data["raw"])
        if mode == "full":
            pred = [p[0] for p in pred]
        gold = labels[start : start + n]
        usage = data["meta"]["usage"]
        tokens = usage["input_tokens"] + usage["output_tokens"]
        counts = metric(gold, pred)
        base = [row[0][0] for row in cards[start : start + n]]
        stats[f.stem] = dict(
            **counts,
            seconds=data["seconds"],
            usage=usage,
            tokens_per_image=tokens / n,
            tokens_per_hit=tokens / counts["correct"] if counts["correct"] else None,
            gained=sum(a == b and b != c for a, b, c in zip(pred, gold, base)),
            lost=sum(a != b and b == c for a, b, c in zip(pred, gold, base)),
        )
    return stats


if __name__ == "__main__":
    print(json.dumps(evaluate(Path(sys.argv[1])), ensure_ascii=False, indent=2))
