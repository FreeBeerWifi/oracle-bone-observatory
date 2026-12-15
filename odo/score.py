"""严格匹配，未作答留在分母内。"""

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def canonical(c):
    return (c or "").split("（")[0]


def score(rows):
    n = len(rows)
    hit = Counter()
    classes = defaultdict(list)
    for label, candidates, preferred in rows:
        guesses = [canonical(c) for c in candidates]
        hit["answered"] += bool(guesses)
        hit["preferred"] += canonical(preferred) == label
        for k in [1, 3, 5]:
            hit[f"top{k}"] += label in guesses[:k]
        classes[label].append(label in guesses[:1])
    return dict(
        n=n,
        **hit,
        micro=hit["top1"] / n if n else None,
        macro=sum(sum(v) / len(v) for v in classes.values()) / len(classes)
        if n
        else None,
        accuracy_if_answered=hit["top1"] / hit["answered"] if hit["answered"] else None,
    )


def legacy(path):
    rows = json.loads(path.read_text())
    out = {}
    for name in ["historical", "deciphered"]:
        inputs = []
        for r in rows:
            refs = r["references"]
            if len(refs) != 1 or not refs[0]["label"]:
                continue
            if name == "deciphered" and refs[0]["source"] != name:
                continue
            inputs.append(
                (refs[0]["label"], [c[0] for c in r["candidates"]], r["preferred"])
            )
        out[name] = score(inputs)
    return out


if __name__ == "__main__":
    print(json.dumps(legacy(Path(sys.argv[1])), indent=2))
