"""只读组装匿名输入。离线复核成套的原始响应，不请求模型。"""

import json
import sys
from pathlib import Path

from .analyze import metric
from .catalog import digest
from .check_materials import check
from .materials import read

PIN = "c96c025a9e47c7ffb5d5f9a45fec3066b52d1bb24576840e76a29f432ba3cc98"


def jobs(folder):
    check(digest((folder / "manifest.json").read_bytes()) == PIN, "清单摘要")
    manifest = read(folder / "manifest.json")
    for i in range(1, 21):
        for track in "AB":
            board = f"boards/{i:02}.png"
            prompt = f"{track}/{i:02}.txt"
            for f in (board, prompt):
                check(digest((folder / f).read_bytes()) == manifest[f], f)
            yield {
                "job": f"{track}{i:02}",
                "board": board,
                "prompt": prompt,
                "image_sha": manifest[board],
                "prompt_sha": manifest[prompt],
                "model": "gpt-6.3-astra",
                "effort": "medium",
                "calibration": i <= 2,
            }


def unpack(job, response, *, width=False):
    for key in ["job", "image_sha", "prompt_sha", "model", "effort"]:
        check(job[key] == response[key], key)
    pred = json.loads(response["raw"])
    if width and isinstance(pred, list):
        pred = ["?" if x == "？" else x for x in pred]
    check(
        isinstance(pred, list)
        and len(pred) == 100
        and all(
            isinstance(x, str)
            and len(x) == 1
            and (
                x == "?"
                or "\u3400" <= x <= "\u9fff"
                or "\uf900" <= x <= "\ufaff"
                or 0x20000 <= ord(x) <= 0x323AF
            )
            for x in pred
        ),
        "数组不合规，保留原始响应",
    )
    return pred


def score(folder, responses, *, width=False):
    answers = {"A": [], "B": []}
    for job in jobs(folder):
        name = job["job"]
        answers[name[0]].extend(
            unpack(job, read(responses / (name + ".json")), width=width)
        )
    for f in ["vault/key.json", "vault/cards.json"]:
        check(digest((folder / f).read_bytes()) == read(folder / "manifest.json")[f], f)
    key = read(folder / "vault/key.json")
    answers["NN"] = [r[0][0] for r in read(folder / "vault/cards.json")]
    result = {}
    for section in "KH":
        for suffix, flag in [("", None), ("_prior600", True), ("_outside600", False)]:
            ids = [
                i
                for i, r in enumerate(key)
                if r["section"] == section
                and (flag is None or r["prior600_label"] == flag)
            ]
            gold = [key[i]["gold"] for i in ids]
            result[section + suffix] = {
                t: metric(gold, [a[i] for i in ids]) for t, a in answers.items()
            }
    for section in "UQ":
        result[section] = {
            t: {
                "abstain": sum(
                    a[i] == "?" for i, r in enumerate(key) if r["section"] == section
                )
            }
            for t, a in answers.items()
            if t != "NN"
        }
    return result


if __name__ == "__main__":
    p = Path(sys.argv[1])
    if len(sys.argv) == 2:
        for job in jobs(p):
            print(json.dumps(job))
    else:
        print(json.dumps(score(p, Path(sys.argv[2])), indent=2))
