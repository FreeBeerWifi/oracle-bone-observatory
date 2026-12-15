"""仅用仓库公开记录重新核算，离线运行，无需模型和私有源图。"""

import json
import re
import unittest
from pathlib import Path

from odo.analyze import metric
from odo.paired import pair, read

ROOT = Path(__file__).resolve().parents[1] / "results" / "compression"


class PublicResults(unittest.TestCase):
    def setUp(self):
        self.gold = [r["reference"] for r in read(ROOT / "check.json")]
        self.assertEqual(len(self.gold), 100)
        self.assertEqual(len(set(self.gold)), 100)

    def test_replay(self):
        report = read(ROOT / "paired.json")
        answers = report["answers"]
        for name, pred in answers.items():
            stats = report["metrics"][name]
            for key, value in metric(self.gold, pred).items():
                self.assertEqual(stats[key], value, name)
            if name.endswith("-NN"):
                continue
            if name.endswith("-B"):
                paths = [ROOT / (name.split("-")[0] + ".json")]
                size = 100
            else:
                group, mode = name.split("-")
                size = int(group[1:])
                paths = [
                    ROOT / f"{group[0]}-{size}-{i}-{mode}.json"
                    for i in range(0, 100, size)
                ]
            tokens = 0
            raw = []
            cards = []
            for idx, path in enumerate(paths):
                obj = read(path)
                reference = read(ROOT / f"A-{size}-{idx * size}-short.json")
                self.assertEqual(obj["image_sha"], reference["image_sha"])
                rows = json.loads(obj["raw"])
                self.assertEqual(len(rows), size)
                raw.extend([x[0] for x in rows] if name.endswith("-full") else rows)
                usage = obj["meta"]["usage"]
                tokens += usage["input_tokens"] + usage["output_tokens"]
                if name.startswith("B") or name.endswith("-B"):
                    for i, line in enumerate(obj["prompt"].splitlines()[1:], 1):
                        number, *items = line.split()
                        self.assertEqual(int(number), i)
                        self.assertEqual(len(items), 5)
                        cards.append([re.sub(r"[0-9]+$", "", item) for item in items])
            self.assertEqual(raw, pred)
            self.assertEqual(tokens, stats["total"])
            if cards:
                key = name.split("-")[0] if name.endswith("-B") else "original"
                self.assertEqual([r[0] for r in cards], answers[key + "-NN"])
                if key == "masked":
                    self.assertTrue(
                        set(self.gold).isdisjoint(c for row in cards for c in row)
                    )
                    self.assertEqual(
                        sum(p in row for p, row in zip(pred, cards)), stats["copied"]
                    )
                if key == "original":
                    self.assertEqual(
                        cards, [r["first5"] for r in read(ROOT / "check.json")]
                    )
        for name, stats in report["comparisons"].items():
            a, b = name.split(" -> ")
            self.assertEqual(pair(self.gold, answers[a], answers[b]), stats)

    def test_validation(self):
        data = read(ROOT / "local500-rows.json")
        gold = [r["label"] for r in data]
        self.assertEqual(len(data), 500)
        self.assertEqual(len(set(gold)), 500)
        self.assertEqual(len({r["pixel"] for r in data}), 500)
        self.assertTrue(set(gold).isdisjoint(self.gold))
        stats = read(ROOT / "local500.json")["metrics"]
        for method in ("raw", "blur", "shift", "mix"):
            for k in (1, 2, 3, 5):
                pred = [
                    r[method][0] if len(set(r[method][:k])) == 1 else "?" for r in data
                ]
                counts = metric(gold, pred)
                if k == 1:
                    counts["recall5"] = sum(r["label"] in r[method] for r in data)
                self.assertEqual(counts, stats[method + (str(k) if k > 1 else "")])
