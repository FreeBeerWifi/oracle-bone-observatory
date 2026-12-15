import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from odo.analyze import metric
from odo.catalog import digest
from odo.paired import batch, pair
from odo.trial import sheet


class TrialChecks(unittest.TestCase):
    def test_direction(self):
        a = pair(["甲", "乙", "丙"], ["?", "乙", "一"], ["甲", "乙", "丙"])
        self.assertEqual((a["gained"], a["lost"], a["mcnemar_exact_p"]), (2, 0, 0.5))

    def test_alignment(self):
        with self.assertRaises(ValueError):
            metric(["甲"], [])
        self.assertEqual(metric(["甲", "乙"], ["?", "丁"])["wrong"], 1)

    def test_checksheet(self):
        with TemporaryDirectory() as folder:
            p = Path(folder)
            for i in range(100):
                Image.new("L", (8, 8), i).save(p / f"{i}.png")
            record = {
                "raw": json.dumps(["?"] * 100),
                "config": {"model": "gpt-6.3-astra", "effort": "medium"},
                "seconds": 2,
                "meta": {
                    "usage": {
                        "input_tokens": 10,
                        "cached_input_tokens": 1,
                        "output_tokens": 5,
                    }
                },
                "image_sha": digest(sheet(p, 0, 100)),
            }
            (p / "A-100-0-short.json").write_text(json.dumps(record))
            self.assertEqual(batch(p, p, "A", 100, "short")[1]["total"], 15)
            self.assertIsNone(batch(p, p, "B", 100, "short"))
            Image.new("L", (8, 8), 255).save(p / "0.png")
            with self.assertRaises(AssertionError):
                batch(p, p, "A", 100, "short")
