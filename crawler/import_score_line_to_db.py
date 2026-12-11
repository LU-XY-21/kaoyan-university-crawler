# crawler/import_score_line_to_db.py
"""国家线数据入库：读取 data/score_lines.csv，写入 score_line 表。

- 每条 CSV 记录对应一个 (year, category, zone)，即某年某门类某区的国家线。
- 按 (year, category, zone) 去重，支持重复运行不产生脏数据。
- university_id 留空、source='国家线'，表示这是全国统一的国家线而非院校自划线。
- pro2 留空：国家线只给"单科(满分=100)"与"单科(满分>100)"两档，不区分专业课一/二。
"""

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app
from models import ScoreLine, db


def to_int(v):
    """空值返回 None，否则转 int。"""
    s = str(v).strip()
    return int(s) if s.isdigit() else None


def import_score_lines(csv_path):
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    print(f"CSV 共 {len(rows)} 条原始记录")

    added = skipped = 0
    with app.app_context():
        existing = {(s.year, s.category, s.zone) for s in ScoreLine.query.all()}

        batch = []
        for r in rows:
            year = to_int(r.get("year"))
            category = (r.get("category") or "").strip()
            zone = (r.get("zone") or "").strip()
            if not year or not category or not zone:
                continue
            key = (year, category, zone)
            if key in existing:
                skipped += 1
                continue
            batch.append(ScoreLine(
                year=year,
                category=category,
                zone=zone,
                total_score=to_int(r.get("total_score")),
                politics=to_int(r.get("politics")),
                english=to_int(r.get("english")),
                math_or_pro1=to_int(r.get("math_or_pro1")),
                pro2=to_int(r.get("pro2")),
                source=(r.get("source") or "国家线").strip(),
                university_id=None,
            ))
            existing.add(key)

        db.session.bulk_save_objects(batch)
        db.session.commit()
        added = len(batch)

    print(f"✅ 新增 {added} 条，跳过重复 {skipped} 条")
    with app.app_context():
        print(f"score_line 表现有总数: {ScoreLine.query.count()}")


if __name__ == "__main__":
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "score_lines.csv")
    if not os.path.exists(path):
        print(f"找不到数据文件: {path}")
        sys.exit(1)
    import_score_lines(path)
