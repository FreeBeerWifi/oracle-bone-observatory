import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from odo.catalog import add, connect, inventory
from odo.prepare import neighbors
from odo.report import report
from odo.run import FIELDS, prompt, run, validate
from odo.score import score


def result():
    row = dict.fromkeys(FIELDS, "无")
    row.update(
        image_id="id",
        candidates=[],
        recognition_status="UNRESOLVED",
        preferred_interpretation=None,
        components=[],
        structural_features=["横线"],
        uncertainties=["细节"],
        additional_evidence_needed=["原片"],
        alternative_hypotheses=[],
    )
    return row


class Check(unittest.TestCase):
    def test_abstain(self):
        r = result()
        validate(r, "id")
        r["recognition_status"] = "IDENTIFIED"
        with self.assertRaises(ValueError):
            validate(r, "id")

    def test_direct(self):
        self.assertNotIn("LEAK", prompt("id", "direct", [{"label": "LEAK"}]))

    def test_nearest(self):
        rows = [("x", "bad", None), ("y", "bad", None), ("z", "ok", None)]
        self.assertEqual(
            [
                c["label"]
                for c in neighbors(rows, np.eye(3), "x", bytes([2, 1, 0]), {"y"})
            ],
            ["ok"],
        )

    def test_counts(self):
        s = score([("車", ["車（车）"], None), ("車", [], None), ("天", ["天"], "天")])
        self.assertEqual(
            (s["preferred"], s["answered"], s["top1"], s["macro"]), (1, 2, 2, 0.75)
        )

    def test_views(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = connect(Path(tmp))
            for x in ["one", "two"]:
                add(
                    db,
                    "source",
                    x,
                    "position",
                    "shape",
                    None,
                    "Q",
                    Image.new("L", (12, 8)),
                )
            counts = inventory(db)
            self.assertEqual(counts["unique_gray_pixels"], 1)
            self.assertEqual(counts["sources"]["source"]["views"], 2)
            db.close()

    @patch("odo.run.api")
    def test_resume(self, mock):
        mock.return_value = (json.dumps(result()), {})
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            Image.new("L", (4, 3)).save(folder / "id.png")
            (folder / "id.json").write_text("[]")
            (folder / "key.json").write_text('{"id":{"label":"人","section":"K"}}')
            tracks = ["direct", "evidence"]
            run(folder, "api", tracks, 1, {})
            with self.assertRaises(ValueError):
                report(folder, "api")
            run(folder, "api", tracks, 2, {})
            self.assertEqual(mock.call_count, 2)
            self.assertEqual(report(folder, "api")["neither"], 1)
            (folder / "id.png").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                report(folder, "api")


class Evidence(unittest.TestCase):
    def test_evidence(self):
        from odo.evidence import ablate, fusion, visible_cards

        a = {"id": "a", "channel": "E1", "label": "乙", "similarity": 0.9}
        b = {
            "id": "b",
            "channel": "E3",
            "label": "甲",
            "excerpt": "材料",
            "locator": "p1",
            "family": "x",
            "source": "来源",
            "reviewed": True,
            "masked": True,
            "independent": True,
            "authorized": True,
            "polarity": "support",
        }
        self.assertEqual(len(fusion([a, b])), 2)
        self.assertEqual(ablate([a, b])["E1"], fusion([b]))
        self.assertNotIn("locator", visible_cards([b])[0])
        with self.assertRaises(ValueError):
            fusion([a, b, b])
        with self.assertRaises(ValueError):
            fusion([{**b, "independent": False}])
        with self.assertRaises(ValueError):
            fusion([{**b, "channel": "E5"}])

    def test_conflict(self):
        from odo.union import build

        with tempfile.TemporaryDirectory() as tmp:
            db = connect(Path(tmp))
            for s in ["hust", "evobc"]:
                add(db, s, s, s, s, s, "Q", Image.new("L", (8, 9)))
            self.assertEqual(build(db)["读法分歧"], 1)
            self.assertEqual(
                db.execute("select count(*) from representatives").fetchone()[0], 1
            )
            db.close()

    def test_export(self):
        from odo.catalog import digest
        from odo.export import export

        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            p = d / "api/direct/id.json"
            p.parent.mkdir(parents=True)
            p.write_text(
                json.dumps(
                    {
                        "track": "direct",
                        "backend": "api",
                        "raw": json.dumps(result()),
                        "config": {},
                        "meta": {"model": "mock", "request_id": "PRIVATE"},
                        "finished": 0,
                        "input_hash": "x",
                        "missing": [],
                    }
                )
            )
            with self.assertRaises(ValueError):
                export(d, "api", d / "pub", set())
            export(d, "api", d / "pub", {digest(p.read_bytes())})
            self.assertNotIn("PRIVATE", (d / "pub/direct.jsonl").read_text())
