"""仅在两轨预测完整时计分。"""

import argparse
import json
from pathlib import Path

from .catalog import digest
from .run import prompt, validate
from .score import canonical, score


def report(folder, backend):
    results = {}
    for t in ("direct", "evidence"):
        paths = sorted((folder / backend / t).glob("*.json"))
        if not paths or {p.stem for p in paths} != {
            p.stem for p in folder.glob("*.png")
        }:
            raise ValueError("两轨尚未完成")
        results[t] = {}
        for p in paths:
            data = json.loads(p.read_text())
            r = json.loads(data["raw"])
            validate(r, p.stem)
            if data["track"] != t or data["backend"] != backend:
                raise ValueError("实验标记不符")
            cards = (
                json.loads((folder / (p.stem + ".json")).read_text())
                if t == "evidence"
                else []
            )
            body = prompt(p.stem, t, cards)
            actual = digest(
                body.encode()
                + (folder / (p.stem + ".png")).read_bytes()
                + json.dumps(data["config"], sort_keys=True).encode()
            )
            if actual != data["input_hash"] or cards != data["evidence"]:
                raise ValueError("图像、证据或提示版本不一致")
            results[t][p.stem] = data
    if (
        len(
            {
                json.dumps(d["config"], sort_keys=True)
                for rows in results.values()
                for d in rows.values()
            }
        )
        != 1
    ):
        raise ValueError("配置不一致")
    key = json.loads((folder / "key.json").read_text())
    if set(key) != set(results["direct"]):
        raise ValueError("样本不一致")
    stats = {}
    correct = {}
    for t, records in results.items():
        rows = []
        correct[t] = set()
        for item, record in records.items():
            r = json.loads(record["raw"])
            label = key[item]["label"]
            if key[item]["section"] == "K" and label:
                cs = [c["character"] for c in r["candidates"]]
                rows.append((label, cs, r["preferred_interpretation"]))
                if cs and canonical(cs[0]) == label:
                    correct[t].add(item)
        stats[t] = score(rows)
        stats[t]["prediction_digest"] = digest(
            json.dumps(records, sort_keys=True).encode()
        )
    a, b = correct.values()
    stats.update(
        total=len(key),
        only_direct=len(a - b),
        only_evidence=len(b - a),
        both=len(a & b),
        neither=len(rows) - len(a | b),
        backend=backend,
        mode=next(iter(key.values())).get("mode", "pilot"),
    )
    return stats


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("backend", choices=["api", "codex"])
    args = ap.parse_args()
    print(json.dumps(report(args.folder, args.backend), indent=2))
