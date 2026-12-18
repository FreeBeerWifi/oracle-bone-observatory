"""执行已冻结的双轨队列，不接触评分键。"""

import sys
from datetime import datetime
from pathlib import Path
from time import monotonic

from .catalog import digest
from .materials import read, write
from .round_inputs import jobs, unpack
from .run import cli


def run(folder, out, end, lane=0, lanes=1):
    out.mkdir(mode=0o700, exist_ok=True)
    for i, job in enumerate(jobs(folder)):
        if i >= end:
            break
        if (i // 2) % lanes != lane:
            continue
        if (out / "STOP").exists():
            return
        name = job["job"]
        dest = out / (name + ".json")
        if dest.exists():
            unpack(job, read(dest))
            continue
        lock = dest.with_suffix(".pending")
        lock.touch(exist_ok=False)
        start = datetime.now().astimezone().isoformat()
        now = monotonic()
        body = (folder / job["prompt"]).read_text()
        image = (folder / job["board"]).read_bytes()
        if (
            digest(body.encode()) != job["prompt_sha"]
            or digest(image) != job["image_sha"]
        ):
            raise ValueError(name)
        raw, meta = cli(job, body, image)
        record = {
            **job,
            "raw": raw,
            "meta": meta,
            "start": start,
            "end": datetime.now().astimezone().isoformat(),
            "seconds": round(monotonic() - now, 2),
        }
        write(lock, record)
        unpack(job, record)
        lock.rename(dest)
        print(
            name,
            record["seconds"],
            meta["usage"],
            digest(dest.read_bytes()),
            flush=True,
        )


def dispatch(folder, out, end, lanes):
    from concurrent.futures import ThreadPoolExecutor, as_completed

    with ThreadPoolExecutor(max_workers=lanes) as pool:
        futures = [
            pool.submit(run, folder, out, end, lane, lanes) for lane in range(lanes)
        ]
        for f in as_completed(futures):
            if f.exception():
                (out / "STOP").touch()
            f.result()


if __name__ == "__main__":
    dispatch(
        Path(sys.argv[1]),
        Path(sys.argv[2]),
        int(sys.argv[3]),
        int(sys.argv[4]) if len(sys.argv) > 4 else 1,
    )
