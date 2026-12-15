"""对同一百字做配对比较。用首选原字，禁止按答案移动预测。"""

import json
import math
import sys
from pathlib import Path

from .analyze import metric
from .catalog import digest
from .comparison import save
from .trial import sheet


def read(path):
    return json.loads(path.read_text())


def pair(gold, a, b):
    gain = sum(x != y and z == y for x, y, z in zip(a, gold, b, strict=True))
    loss = sum(x == y and z != y for x, y, z in zip(a, gold, b, strict=True))
    n = gain + loss
    p = min(1, 2 * sum(math.comb(n, i) for i in range(min(gain, loss) + 1)) / (2**n))
    return {
        "gained": gain,
        "lost": loss,
        "changed": sum(x != z for x, z in zip(a, b, strict=True)),
        "mcnemar_exact_p": p,
    }


def batch(folder, source, track, n, detail):
    output = []
    usage = []
    for start in range(0, 100, n):
        f = source / f"{track}-{n}-{start}-{detail}.json"
        if not f.exists():
            return None
        d = read(f)
        assert d["image_sha"] == digest(sheet(folder, start, n))
        assert (
            d["config"]["model"] == "gpt-6.3-astra"
            and d["config"]["effort"] == "medium"
        )
        preds = json.loads(d["raw"])
        if len(preds) != n:
            raise ValueError(f)
        if detail == "full":
            if any(not isinstance(x, list) or len(x) != 8 for x in preds):
                raise ValueError(f)
            preds = [x[0] for x in preds]
        if not all(isinstance(x, str) and len(x) == 1 for x in preds):
            raise ValueError(f)
        output.extend(preds)
        u = d["meta"]["usage"]
        usage.append(
            (
                u["input_tokens"],
                u["cached_input_tokens"],
                u["output_tokens"],
                d["seconds"],
            )
        )
    ins, cache, outs, secs = map(sum, zip(*usage))
    return output, {
        "input": ins,
        "cached": cache,
        "output": outs,
        "total": ins + outs,
        "seconds": round(secs, 2),
        "calls": len(usage),
    }


def main(root, dest):
    folder = root / "t100"
    gold = [r[1] for r in read(folder / "key.json")]
    assert (
        digest((folder / "key.json").read_bytes())
        == "b9bcb14f7fcb5a528d82c7417e4e57584359bd456806b6de37bb9efe65f67ff4"
    )
    save(folder, dest)
    y = {}
    stats = {}

    def include(name, pred, usage=None):
        y[name] = pred
        r = metric(gold, pred)
        if usage:
            r.update(usage)
            r["tokens_per_hit"] = (
                round(r["total"] / r["correct"], 1) if r["correct"] else None
            )
        stats[name] = r

    for n, mode in [
        (100, "short"),
        (20, "short"),
        (10, "short"),
        (5, "short"),
        (20, "full"),
    ]:
        for t in "AB":
            result = batch(folder, folder, t, n, mode)
            if result:
                include(f"{t}{n}-{mode}", *result)
    for label, src in [
        ("original", folder),
        ("shift", root / "s100"),
        ("masked", root / "h100"),
    ]:
        cards = read(src / "cards.json")
        first = [row[0][0] for row in cards]
        include(label + "-NN", first)
        if src == folder:
            continue
        result = batch(folder, src, "B", 100, "short")
        if not result:
            continue
        include(label + "-B", *result)
        (dest / (label + ".json")).write_bytes(
            (src / "B-100-0-short.json").read_bytes()
        )
        if label == "masked":
            assert not set(gold) & {c[0] for row in cards for c in row}
            stats[label + "-B"]["copied"] = sum(
                a in [c[0] for c in row[:5]] for a, row in zip(result[0], cards)
            )
    pairs = {}
    for a, b in (
        [
            ("original-NN", "shift-NN"),
            ("original-NN", "B100-short"),
            ("shift-NN", "shift-B"),
            ("A100-short", "masked-B"),
        ]
        + [(f"{t}100-short", f"{t}{n}-short") for n in [5, 10, 20] for t in "AB"]
        + [(f"{t}20-short", f"{t}20-full") for t in "AB"]
    ):
        if a in y and b in y:
            pairs[a + " -> " + b] = pair(gold, y[a], y[b])
    (dest / "paired.json").write_text(
        json.dumps(
            {"metrics": stats, "comparisons": pairs, "answers": y},
            ensure_ascii=False,
            indent=2,
        )
    )
    for name, r in stats.items():
        print(name, r["correct"], r["wrong"], r["abstain"], r.get("total", 0))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
