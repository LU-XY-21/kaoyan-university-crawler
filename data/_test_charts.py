# data/_test_charts.py  验证 6 张图表能否正常生成与渲染
import sys
import re

sys.path.insert(0, r"C:\Users\18882\Desktop\考研project")
from app import app

app.config["TESTING"] = True
c = app.test_client()

keys = ["province_map", "type_pie", "key_province_bar",
        "gongxue_line", "category_bar", "major_bar"]

print("=== 单图页面 ===")
fail = 0
for k in keys:
    r = c.get("/chart/" + k)
    body = r.get_data(as_text=True)
    has_echarts = "echarts.min.js" in body
    has_init = "echarts.init" in body
    has_option = '"series"' in body
    ok = r.status_code == 200 and has_echarts and has_init and has_option
    if not ok:
        fail += 1
    print("[%s] %-18s status=%s len=%-6s echarts=%s init=%s series=%s"
          % ("OK  " if ok else "FAIL", k, r.status_code, len(body),
             has_echarts, has_init, has_option))

print("\n=== 地图页资源引用 ===")
r = c.get("/chart/province_map")
body = r.get_data(as_text=True)
for line in body.splitlines():
    if "src=" in line and "<script" in line:
        print("  ", line.strip()[:160])
print("  china.js 引用正确:", "/static/js/maps/china.js" in body)

print("\n=== 可视化主页面 ===")
r = c.get("/visualize")
body = r.get_data(as_text=True)
print("status:", r.status_code, " len:", len(body))
print("iframe 数量:", body.count("<iframe"))
print("包含 6 张图表链接:",
      all(("/chart/" + k) in body for k in keys))
print("导航含可视化入口:", 'href="/visualize"' in body)
print("无外部 CDN:", "assets.pyecharts.org" not in body)

print("\n=== 抽查图表数据 ===")
r = c.get("/chart/gongxue_line")
body = r.get_data(as_text=True)
for v in ["2022", "2023", "2024", "2025", "2026", "260", "273", "264"]:
    assert v in body, v
print("工学折线包含五年年份与关键分值: OK")

r = c.get("/chart/type_pie")
body = r.get_data(as_text=True)
# pyecharts 输出里中文是 \uXXXX 转义，用正则还原后再断言
re_body = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), body)
for v in ["985", "211", "双一流", "普通"]:
    ok = v in re_body
    print("  饼图含 %s: %s" % (v, ok))
    if not ok:
        fail += 1

# 饼图数据值应是 39 / 72 / 37 / 788，合计 936
vals = re.findall(r'"value":\s*(\d+)', body)
nums = [int(v) for v in vals]
print("  饼图数据值:", nums, "合计:", sum(nums))
if sum(nums) != 936 or [39, 72, 37, 788] != nums:
    print("  饼图数值不符")
    fail += 1

print("\n失败数:", fail)
