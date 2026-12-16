import json
import unittest

from odo.materials import plate, prompt
from odo.round_inputs import unpack


class MaterialTests(unittest.TestCase):
    def test_plate(self):
        self.assertEqual(plate([(None, None, None, "合000135正合89", "")]), {135, 89})

    def test_anonymity(self):
        b = prompt([[("甲", 0.9, "secret_source")]])
        self.assertNotIn("secret_source", b)
        self.assertIn("甲90", b)
        self.assertNotIn("甲90", prompt(None))

    def test_strict_alignment(self):
        job = {
            "job": "A01",
            "image_sha": "a",
            "prompt_sha": "b",
            "model": "m",
            "effort": "medium",
        }
        row = ["𠂤"] + ["?"] * 99
        record = dict(job, raw=json.dumps(row))
        self.assertEqual(unpack(job, record), row)
        for bad in [
            dict(record, job="B01"),
            dict(record, raw=json.dumps(row[:-1])),
            dict(record, raw=json.dumps(["!"] * 100)),
        ]:
            with self.assertRaises(ValueError):
                unpack(job, bad)
