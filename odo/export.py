"""仅导出获准预测。图像、源路径、请求编号与参考答案留在本地。"""

import argparse
import json
from pathlib import Path

from .catalog import digest
from .run import validate


def export(folder, backend, dest, approved):
    files = []
    for track in ("direct", "evidence"):
        records = []
        for p in sorted((folder / backend / track).glob("*.json")):
            data = json.loads(p.read_text())
            if data["track"] != track or data["backend"] != backend:
                raise ValueError("分片异常")
            if digest(p.read_bytes()) not in approved:
                continue
            prediction = json.loads(data["raw"])
            validate(prediction, p.stem)
            records.append(
                json.dumps(
                    {
                        "track": track,
                        "backend": backend,
                        "config": data["config"],
                        "reported_model": data["meta"]["model"],
                        "input_hash": data["input_hash"],
                        "prediction": prediction,
                        "missing": data["missing"],
                        "finished": data["finished"],
                        "raw_sha256": digest(data["raw"].encode()),
                    },
                    ensure_ascii=False,
                )
            )
        if records:
            files.append((track, "\n".join(records) + "\n"))
    if not files:
        raise ValueError("没有经核准的预测")
    dest.mkdir(parents=True, exist_ok=False)
    for track, data in files:
        (dest / (track + ".jsonl")).write_text(data)
    (dest / "manifest.json").write_text(
        json.dumps({t: digest(d.encode()) for t, d in files}, indent=2)
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("backend", choices=["api", "codex"])
    p.add_argument("approved", type=Path, help="逐项审查过的预测文件 SHA-256 清单")
    p.add_argument("dest", type=Path)
    args = p.parse_args()
    export(
        args.folder,
        args.backend,
        args.dest,
        {l.split()[0] for l in args.approved.read_text().splitlines() if l.strip()},
    )
