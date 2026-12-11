# data/_check_major_cover.py  统计专业目录覆盖情况
import sys
sys.path.insert(0, r"C:\Users\18882\Desktop\考研project")
from app import app
from models import University, Major

with app.app_context():
    total_uni = University.query.count()
    uni_with_major = University.query.join(Major, Major.university_id == University.id) \
        .distinct().count()
    print("院校总数:", total_uni)
    print("有专业数据的院校数:", uni_with_major)
    print("覆盖率: %.1f%%" % (uni_with_major / total_uni * 100))

    # 每所院校的专业条数
    rows = app.extensions["sqlalchemy"].session.execute(
        __import__("sqlalchemy").text(
            "SELECT u.school_name, u.province, u.school_type, COUNT(m.id) AS c "
            "FROM university u JOIN major m ON m.university_id = u.id "
            "GROUP BY u.id ORDER BY c DESC")).all()
    print("\n有数据的院校（按条数降序）:")
    for name, prov, typ, c in rows:
        print("  %-16s %-6s %-4s %3d 条" % (name, prov, typ, c))
    print("\n合计院校:", len(rows))

    # 用户关心的目标院校是否有数据
    focus = ["四川大学", "西南交通大学", "西南财经大学", "重庆大学", "电子科技大学"]
    print("\n目标院校检查:")
    for f in focus:
        u = University.query.filter(University.school_name.like("%" + f + "%")).first()
        if not u:
            print("  %s: 库中无此校" % f)
            continue
        n = Major.query.filter_by(university_id=u.id).count()
        print("  %s (id=%d): %d 条专业" % (u.school_name, u.id, n))
