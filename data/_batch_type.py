# data/_batch_type.py  按院校层次批量补抓专业目录
# 用法: python data/_batch_type.py 211
import os, sys
sys.path.insert(0, r"C:\Users\18882\Desktop\考研project")
from app import app
from models import University, Major
from crawler.major_spider_focus import crawl_focus
from crawler.major_spider import save

level = sys.argv[1] if len(sys.argv) > 1 else "211"
with app.app_context():
    todo = [u.school_name for u in University.query.filter_by(school_type=level).all()
            if Major.query.filter_by(university_id=u.id).count() == 0]
print("待补 %s 院校 %d 所: %s" % (level, len(todo), "、".join(todo)))

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
csv_path = os.path.join(root, "data", "majors.csv")
if todo:
    # flush：每抓完一所就写盘，中途关机最多丢当前一所
    records = crawl_focus(todo, flush=lambda recs: save(recs, csv_path))
    if records:
        save(records, csv_path)
