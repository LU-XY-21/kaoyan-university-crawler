# crawler/import_major_to_db.py
"""专业目录数据入库：读取 data/majors.csv，关联 university 后写入 major 表。

- 按 schId 匹配 university.school_code，写入 university_id 外键。
- 每条研究方向视为一行；按 (university_id, major_code, research_direction) 去重，增量入库。
- plan_count 解析自 CSV 的数字列（plan_count），缺失则 NULL。
"""

import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app import app
from models import University, Major, db


def load_school_map():
    """schId -> university_id 映射。"""
    with app.app_context():
        return {str(u.school_code): u.id for u in University.query.all()}


def clean_rows(rows):
    """清洗：去掉空行、修正字段。"""
    cleaned = []
    for r in rows:
        if not r.get("school_name") and not r.get("major_code"):
            continue
        cleaned.append(r)
    return cleaned


def import_majors(csv_path):
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    rows = clean_rows(rows)
    print(f"CSV 共 {len(rows)} 条原始记录")

    school_map = load_school_map()
    print(f"university 表共有 {len(school_map)} 所院校")

    added = skipped = no_school = 0
    with app.app_context():
        # 已有记录键集合，用于增量去重
        existing = {
            (m.university_id, m.major_code, m.research_direction)
            for m in Major.query.all()
        }
        batch = []
        for r in rows:
            sch_id = str(r.get("schId") or "").strip()
            uid = school_map.get(sch_id)
            if not uid:
                no_school += 1
                continue
            major_code = (r.get("major_code") or "").strip()
            research_dir = (r.get("research_direction") or "").strip()
            key = (uid, major_code, research_dir)
            if key in existing:
                skipped += 1
                continue
            plan = r.get("plan_count")
            m = Major(
                university_id=uid,
                college=(r.get("college") or "").strip() or None,
                major_code=major_code or None,
                major_name=(r.get("major_name") or "").strip() or None,
                research_direction=research_dir or None,
                exam_subjects=(r.get("exam_subjects") or "").strip() or None,
                plan_count=int(plan) if str(plan).strip().isdigit() else None,
            )
            batch.append(m)
            existing.add(key)
        db.session.bulk_save_objects(batch)
        db.session.commit()
        added = len(batch)

    print(f"✅ 新增 {added} 条，跳过重复 {skipped} 条，未匹配院校 {no_school} 条")
    with app.app_context():
        print(f"major 表现有总数: {Major.query.count()}")


if __name__ == "__main__":
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "data", "majors.csv")
    if not os.path.exists(path):
        print(f"找不到数据文件: {path}")
        sys.exit(1)
    import_majors(path)
