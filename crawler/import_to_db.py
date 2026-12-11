# crawler/import_to_db.py
"""把 data/schools.csv 清洗、分级后增量写入 MySQL 的 university 表。

- 按 school_code 去重：已存在则跳过，可重复运行（增量导入）。
- 层次标签（985/211/双一流/普通）由 utils.school_lists.classify 统一判定。
"""

import os
import sys
import pandas as pd

# 把项目根目录加入模块搜索路径，保证能 import app / models / utils
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app
from models import db, University
from utils.school_lists import classify


def clean_record(row):
    """把一行 CSV 数据清洗、分级成入库字典。"""
    is_double_first = str(row["school_type"]) == "双一流"
    return {
        "school_code": str(row["school_code"]).strip(),
        "school_name": str(row["school_name"]).strip(),
        "province": str(row["province"]).strip() or "未知",
        "city": None,  # 列表页无城市信息，后续可从详情页补充
        "school_type": classify(row["school_name"], is_double_first),
        "department": str(row["department"]).strip() or "其他",
        "is_34": str(row["is_34"]).strip() or "否",
    }


def main():
    df = pd.read_csv("data/schools.csv")
    added, skipped = 0, 0

    with app.app_context():
        for _, row in df.iterrows():
            data = clean_record(row)
            # 增量：编号已存在则跳过
            exists = University.query.filter_by(school_code=data["school_code"]).first()
            if exists:
                skipped += 1
                continue
            db.session.add(University(**data))
            added += 1

        db.session.commit()

    print(f"✅ 导入完成：新增 {added} 所，跳过(已存在) {skipped} 所")


if __name__ == "__main__":
    main()
