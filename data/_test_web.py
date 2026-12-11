# data/_test_web.py  用 Flask test_client 巡检各页面
import re
import sys

sys.path.insert(0, r"C:\Users\18882\Desktop\考研project")
from app import app

app.config["TESTING"] = True
c = app.test_client()

cases = [
    ("/", ["数据概览", "936", "3319", "158", "985 院校"]),
    ("/schools", ["院校库检索", "北京大学", "共找到"]),
    ("/schools?school_type=985", ["985"]),
    ("/schools?keyword=四川", ["四川"]),
    ("/schools?province=北京&is_34=是", ["北京"]),
    ("/schools?page=2", ["第 2 /"]),
    ("/school/1", ["院校信息"]),
    ("/scorelines", ["历年国家线查询", "2026", "工学"]),
    ("/scorelines?year=2022&category=工学&zone=A", ["273", "五年总分线趋势"]),
    ("/scorelines?year=2025&category=哲学&zone=B", ["311"]),
    ("/scorelines?year=2099", ["没有分数线记录"]),
]

fail = 0
for url, keys in cases:
    r = c.get(url)
    body = r.get_data(as_text=True)
    missing = [k for k in keys if k not in body]
    ok = (r.status_code == 200) and (not missing)
    if not ok:
        fail += 1
    flag = "OK  " if ok else "FAIL"
    line = "[%s] %s status=%s len=%s" % (flag, url, r.status_code, len(body))
    if missing:
        line += " missing=%s" % missing
    print(line)

r = c.get("/school/1")
body = r.get_data(as_text=True)
print("\ndetail subjects rendered:", ("408" in body or "思想政治理论" in body))
print("detail plan_count rendered:", ("招生" in body and "人" in body))

r = c.get("/schools?school_type=985")
body = r.get_data(as_text=True)
m = re.search(r"共找到 <strong>(\d+)</strong>", body)
print("985 filter total:", m.group(1) if m else "NOT FOUND")

print("\nfailed cases:", fail)
