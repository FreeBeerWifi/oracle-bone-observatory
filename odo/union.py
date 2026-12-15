"""以像素为单位建立待核清单，保留跨库分歧和字位。"""

import io
import json
import sys
import zipfile
from pathlib import Path

from PIL import Image

from .catalog import connect, pixels


def build(db):
    db.executescript("""
    DROP VIEW IF EXISTS representatives;
    DROP VIEW IF EXISTS groups_by_pixel;
    CREATE VIEW groups_by_pixel AS
    SELECT pixel, count(*) views, count(distinct source) sources,
      count(distinct label) readings,count(distinct occurrence) positions,
      count(distinct case when source='hust' then native end) hust_ids
    FROM views GROUP BY pixel;
    CREATE VIEW representatives AS
    SELECT * FROM (
      SELECT v.*,g.sources,g.readings,g.positions,g.hust_ids,
        row_number() over(partition by v.pixel order by
        case v.source when 'hust' then 1 when 'obimd' then 2 else 3 end,v.locator) priority
      FROM views v JOIN groups_by_pixel g USING(pixel)
    ) WHERE priority=1;
    """)
    return dict(
        db.execute("""select sources||'库匹配',count(*) from groups_by_pixel
             group by sources union all select '读法分歧',count(*) from groups_by_pixel where readings>1
             union all select '多位置待核',count(*) from groups_by_pixel where positions>1""")
    )


class Reader:
    def __init__(self, root, hust):
        self.root = root
        self.hust = hust
        self.archives = {}
        self.data = None

    def archive(self, name):
        if name not in self.archives:
            self.archives[name] = zipfile.ZipFile(
                self.root / name, metadata_encoding="gb18030"
            )
        return self.archives[name]

    def load(self, source, loc, pixel):
        if source == "hust":
            im = Image.open(self.hust / loc).convert("L")
        elif source == "evobc":
            im = Image.open(io.BytesIO(self.archive("Data-CN.zip").read(loc))).convert(
                "L"
            )
        elif source == "obimd":
            if self.data is None:
                self.data = json.loads((self.root / "data.json").read_text())
            m, _, i, j, k = loc.split(":")
            record = self.data[int(i)]
            group = record["RecordUtilSentenceGroupVoList"][int(j)]
            x, y, w, h = map(
                int, group["RecordUtilOracleCharVoList"][int(k)]["Position"].split(",")
            )
            plate = Image.open(
                io.BytesIO(self.archive(m.lower() + ".zip").read(record[m]))
            ).convert("L")
            im = plate.crop(
                (
                    max(0, x),
                    max(0, y),
                    min(plate.width, x + w),
                    min(plate.height, y + h),
                )
            )
        else:
            raise ValueError(source)
        if pixels(im) != pixel:
            raise ValueError("来源像素与索引不符")
        im.info.clear()
        return im

    def close(self):
        for z in self.archives.values():
            z.close()


if __name__ == "__main__":
    print(json.dumps(build(connect(Path(sys.argv[1]))), ensure_ascii=False, indent=2))
