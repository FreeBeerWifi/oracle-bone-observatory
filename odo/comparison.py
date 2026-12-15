"""发布逐项盲判与检索对照。"""

import json
import sys
from pathlib import Path

from .analyze import evaluate, metric
from .catalog import digest


def save(folder, out):
    out.mkdir(exist_ok=True, parents=True)
    keys = json.loads((folder / "key.json").read_text())
    cards = json.loads((folder / "cards.json").read_text())
    gold = [r[1] for r in keys]
    answers = {}
    for f in sorted(folder.glob("*-*-*-*.json")):
        obj = json.loads(f.read_text())
        raw = json.loads(obj["raw"])
        answers[f.stem] = [r[0] for r in raw] if f.stem.endswith("full") else raw
        (out / f.name).write_bytes(f.read_bytes())
    report = evaluate(folder)
    base = [r[0][0] for r in cards]
    b = answers["B-100-0-short"]
    for k in [2, 3, 5]:
        agree = [len({c[0] for c in r[:k]}) == 1 for r in cards]
        report["agree" + str(k)] = metric(
            gold, [a if ok else "?" for a, ok in zip(base, agree)]
        )
        report["hybrid" + str(k)] = metric(
            gold, [a if ok else y for a, y, ok in zip(base, b, agree)]
        )
    for name, v in answers.items():
        if name.endswith("short"):
            start = int(name.split("-")[2])
            paired = answers[name[0] + "-100-0-short"][start : start + len(v)]
            report[name]["same_prefix_100"] = metric(
                gold[start : start + len(v)], paired
            )
    report["key_hash"] = digest((folder / "key.json").read_bytes())
    (out / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2))
    (out / "check.json").write_text(
        json.dumps(
            [
                {"hash": h, "reference": y, "first5": [c[0] for c in r[:5]]}
                for (h, y, _), r in zip(keys, cards)
            ],
            ensure_ascii=False,
            indent=1,
        )
    )


if __name__ == "__main__":
    save(Path(sys.argv[1]), Path(sys.argv[2]))
