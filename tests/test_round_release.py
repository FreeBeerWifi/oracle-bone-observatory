"""只使用公开材料校验原始预测、匿名位置、候选、用量和统计。"""

import json
import unittest
from collections import Counter
from pathlib import Path

from odo.catalog import digest
from odo.materials import PROMPT, read
from odo.round_inputs import PIN, unpack
from odo.round_report import summarize

BASE = Path(__file__).resolve().parents[1] / "results" / "round2000"


class RoundRelease(unittest.TestCase):
    def test_replay(self):
        manifest = read(BASE / "manifest.json")
        self.assertEqual(manifest["input"], PIN)
        for name, h in manifest["files"].items():
            self.assertEqual(digest((BASE / name).read_bytes()), h)
        rows = read(BASE / "items.json")
        self.assertEqual(len(rows), 2000)
        self.assertEqual(len({r["pixel"] for r in rows}), 2000)
        self.assertEqual(len({r["gold"] for r in rows if r["section"] in "KH"}), 1500)
        self.assertTrue(all(r["gold"] is None for r in rows if r["section"] in "UQ"))
        held = {r["gold"] for r in rows if r["section"] == "H"}
        self.assertTrue(held.isdisjoint(c for r in rows for c in r["neighbors"]))
        requests = read(BASE / "requests.json")
        self.assertEqual(len(requests), 40)
        total = 0
        for i, r in enumerate(requests):
            board = i // 2 + 1
            t = "AB"[i % 2]
            name = f"{t}{board:02}"
            self.assertEqual(name, r["job"])
            self.assertEqual(r["model"], "gpt-6.3-astra")
            self.assertEqual(r["effort"], "medium")
            self.assertEqual(r["image_sha"], requests[i - i % 2]["image_sha"])
            if name == "B19":
                with self.assertRaises(ValueError):
                    unpack(r, r)
                self.assertEqual(json.loads(r["raw"]).count("？"), 43)
            else:
                unpack(r, r)
            body = r.pop("text")
            self.assertEqual(digest(body.encode()), r["prompt_sha"])
            encoded = json.dumps(r, ensure_ascii=False, indent=1) + "\n"
            self.assertEqual(
                digest(encoded.encode()), manifest["records"][name + ".json"]
            )
            part = rows[(board - 1) * 100 : board * 100]
            self.assertEqual(
                Counter(x["section"] for x in part), {"K": 40, "H": 35, "U": 20, "Q": 5}
            )
            self.assertEqual([x[t] for x in part], unpack(r, r, width=True))
            if t == "A":
                self.assertEqual(body, PROMPT)
            else:
                for idx, (line, row) in enumerate(
                    zip(body.splitlines()[1:], part, strict=True), 1
                ):
                    n, *items = line.split()
                    self.assertEqual(int(n), idx)
                    self.assertEqual(row["board"], board)
                    self.assertEqual(row["cell"], idx)
                    self.assertEqual([v[0] for v in items], row["neighbors"])
                    self.assertEqual(row["NN"], items[0][0])
            usage = r["meta"]["usage"]
            total += usage["input_tokens"] + usage["output_tokens"]
        metrics = read(BASE / "metrics.json")
        self.assertEqual(metrics.pop("total_tokens"), total)
        for t, usage in metrics.pop("usage").items():
            for key, n in usage.items():
                self.assertEqual(
                    n,
                    sum(r["meta"]["usage"][key] for r in requests if r["job"][0] == t),
                )
        self.assertEqual(
            metrics.pop("strict19"), summarize([r for r in rows if r["board"] != 19])
        )
        self.assertEqual(metrics, summarize(rows))
