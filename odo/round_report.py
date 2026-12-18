"""封存后导出匿名结果。公开文件可离线复算。"""

import sys
from collections import Counter
from pathlib import Path

import numpy as np

from .analyze import metric
from .catalog import digest
from .check_materials import check
from .materials import read, write
from .round_inputs import PIN, jobs, score, unpack


def seal(folder, source):
    hashes = {}
    for j in jobs(folder):
        f = source / (j["job"] + ".json")
        unpack(j, read(f), width=True)
        hashes[f.name] = digest(f.read_bytes())
    path = source / "seal.json"
    if path.exists():
        check(read(path) == hashes, "封存后数据发生改变")
    else:
        write(path, hashes)
    return hashes


def summarize(rows):
    boards = sorted({r["board"] for r in rows})
    result = {}
    for k in "KH":
        subset = [r for r in rows if r["section"] == k]
        for suffix, flag in [("", None), ("_prior600", True), ("_outside600", False)]:
            part = [r for r in subset if flag is None or r["prior600_label"] == flag]
            result[k + suffix] = {
                a: metric([r["gold"] for r in part], [r[a] for r in part])
                for a in ["A", "B", "NN"]
            }
        stats = result[k]
        stats["top5"] = sum(r["gold"] in r["neighbors"] for r in subset)
        stats["B_error_in_top5"] = sum(
            r["B"] not in ["?", r["gold"]] and r["B"] in r["neighbors"] for r in subset
        )
        stats["transitions"] = dict(
            Counter(
                " to ".join(
                    "correct"
                    if r[a] == r["gold"]
                    else "abstain"
                    if r[a] == "?"
                    else "wrong"
                    for a in "AB"
                )
                for r in subset
            )
        )
        index = np.random.default_rng(20261218).integers(
            0, len(boards), (10000, len(boards))
        )
        for measure in ["correct", "wrong"]:
            diffs = []
            for i in boards:
                part = [r for r in subset if r["board"] == i]
                a, b = [
                    metric([r["gold"] for r in part], [r[t] for r in part])[measure]
                    for t in "AB"
                ]
                diffs.append(100 * (b - a) / len(part))
            sim = np.array(diffs)[index].mean(axis=1)
            stats[measure + "_B_minus_A_pp"] = {
                "mean": round(float(np.mean(diffs)), 3),
                "interval": np.percentile(sim, [2.5, 97.5]).round(3).tolist(),
                "boards": np.round(diffs, 3).tolist(),
            }
    for k in "UQ":
        part = [r for r in rows if r["section"] == k]
        stats = {a: {"abstain": sum(r[a] == "?" for r in part)} for a in "AB"}
        stats["same_candidate"] = [r["id"] for r in part if r["A"] == r["B"] != "?"]
        stats["same_outside_top5"] = [
            r["id"]
            for r in part
            if r["A"] == r["B"] != "?" and r["B"] not in r["neighbors"]
        ]
        stats["B_in_top5"] = sum(r["B"] in r["neighbors"] for r in part)
        result[k] = stats
    return result


def export(folder, source, dest):
    hashes = seal(folder, source)
    scores = score(folder, source, width=True)
    dest.mkdir(parents=True, exist_ok=True)
    predictions = {"A": [], "B": []}
    requests = []
    for j in jobs(folder):
        name = j["job"]
        r = read(source / (name + ".json"))
        predictions[name[0]].extend(unpack(j, r, width=True))
        requests.append({**r, "text": (folder / j["prompt"]).read_text()})
    rows = []
    key = read(folder / "vault/key.json")
    cards = read(folder / "vault/cards.json")
    for i, (item, card) in enumerate(zip(key, cards, strict=True)):
        row = {
            k: item[k]
            for k in [
                "id",
                "board",
                "cell",
                "section",
                "gold",
                "prior600_label",
                "pixel",
            ]
        }
        row.update({a: predictions[a][i] for a in "AB"})
        row.update(NN=card[0][0], neighbors=[x[0] for x in card])
        rows.append(row)
    results = summarize(rows)
    for section, values in scores.items():
        for k, v in values.items():
            check(results[section][k] == v, "离线评分不一致")
    usage = {}
    for a in "AB":
        usage[a] = {
            k: sum(r["meta"]["usage"][k] for r in requests if r["job"][0] == a)
            for k in ["input_tokens", "cached_input_tokens", "output_tokens"]
        }
    results["usage"] = usage
    results["total_tokens"] = sum(
        u["input_tokens"] + u["output_tokens"] for u in usage.values()
    )
    results["strict19"] = summarize([r for r in rows if r["board"] != 19])
    write(dest / "metrics.json", results)
    write(dest / "requests.json", requests)
    write(dest / "items.json", rows)
    write(
        dest / "manifest.json",
        {
            "input": PIN,
            "records": hashes,
            "files": {
                f: digest((dest / f).read_bytes())
                for f in ["requests.json", "metrics.json", "items.json"]
            },
        },
    )


if __name__ == "__main__":
    export(*map(Path, sys.argv[1:]))
