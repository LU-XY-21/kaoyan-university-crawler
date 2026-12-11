# crawler/major_spider.py
"""专业目录爬虫：抓取重点专业在重点院校的招生信息（学院/研究方向/考试科目/招生人数）。

数据来源：中国研究生招生信息网 硕士专业目录 https://yz.chsi.com.cn/zsml/
三层接口：
  1. zys.do    —— 查专业列表（按门类/学科/名称）
  2. zydws.do  —— 某专业的招生单位列表（含 schId/dwdm/sign）
  3. yjfxs.do  —— 某单位某专业的研究方向 + 考试科目 + 招生人数
"""

import csv
import json
import os
import re
import sys
import time
import requests

BASE = "https://yz.chsi.com.cn/zsml"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "X-Requested-With": "XMLHttpRequest",
}
DELAY = 1.0  # 每次请求间隔（秒）。yjfxs.do 未登录有IP总量配额，快速在配额内尽量多抓
import threading
_lock = threading.Lock()  # 全局限速锁（当前为单线程，保留以备扩展）


def post(path, data, ref_zydm=None, retries=1):
    """POST 请求接口并返回 JSON。

    ref_zydm: yjfxs.do 需要 Referer 指向专业详情页（zydetail.do?zydm=），
    否则接口判定未登录。zys/zydws 用 zsml 首页即可。
    yjfxs.do 未登录有IP总量配额，用尽后返回"请登录"且恢复很慢——
    等待重试几乎无效，故遇风控立即跳过（返回 None），不空耗。
    """
    headers = dict(HEADERS)
    if ref_zydm:
        headers["Referer"] = f"{BASE}/zydetail.do?zydm={ref_zydm}"
    else:
        headers["Referer"] = f"{BASE}/"
    with _lock:
        for attempt in range(1, retries + 1):
            try:
                resp = requests.post(BASE + path, headers=headers, data=data, timeout=25)
                resp.encoding = "utf-8"
                j = resp.json()
                if j.get("flag"):
                    return j
                msg = j.get("msg")
                if "登录" in str(msg):
                    print(f"  ⚠ 该条被风控跳过({path}): {msg}")
                    return None
                print(f"  接口返回非成功: {path} -> {msg}")
                return None
            except Exception as e:
                print(f"  请求失败({path})第{attempt}次: {e}")
            time.sleep(2)
    return None


# ========== 采集配置：重点专业 ==========
# 学术学位：xwlx=xs，mldm 为门类代码（08=工学等）
ACADEMIC_MAJORS = [
    {"zymc": "计算机科学与技术", "mldm": "08"},
    {"zymc": "软件工程", "mldm": "08"},
    {"zymc": "信息与通信工程", "mldm": "08"},
    {"zymc": "控制科学与工程", "mldm": "08"},
    {"zymc": "电子科学与技术", "mldm": "08"},
    {"zymc": "电气工程", "mldm": "08"},
    {"zymc": "机械工程", "mldm": "08"},
    {"zymc": "网络空间安全", "mldm": "08"},
    {"zymc": "人工智能", "mldm": "08"},
]
# 专业学位：xwlx=zyxw，yjxkdm 为专业领域代码
PROFESSIONAL_MAJORS = [
    {"zymc": "电子信息", "yjxkdm": "0854"},
    {"zymc": "计算机技术", "yjxkdm": "0854"},
    {"zymc": "软件工程", "yjxkdm": "0854"},
    {"zymc": "人工智能", "yjxkdm": "0854"},
    {"zymc": "机械", "yjxkdm": "0855"},
    {"zymc": "应用统计", "yjxkdm": "0252"},
    {"zymc": "金融", "yjxkdm": "0251"},
    {"zymc": "工商管理", "yjxkdm": "1251"},
]


def fetch_majors(major):
    """第1层：按专业配置查专业列表，返回匹配的专业(带zydm/sign等)。"""
    xwlx = "xs" if "mldm" in major else "zyxw"
    data = {
        "zydm": "", "zymc": major["zymc"], "xwlx": xwlx,
        "mldm": major.get("mldm", ""), "yjxkdm": major.get("yjxkdm", ""),
        "xxfs": "", "tydxs": "", "jsggjh": "", "jsxbjh": "",
        "start": "0", "curPage": "1", "pageSize": "10", "totalPage": "0", "totalCount": "0",
    }
    j = post("/rs/zys.do", data)
    if not j:
        return []
    return j["msg"].get("list", [])


def fetch_zydws(pro, target_school_codes):
    """第2层：某专业(zydm+sign)查招生单位列表，只保留目标院校。"""
    data = {
        "zydm": pro["zydm"], "zymc": pro["zymc"], "dwmc": "", "dwdm": "",
        "ssdm": "", "xxfs": "", "dwlxs": ["all"], "tydxs": "",
        "jsggjh": "", "jsxbjh": "",
        "start": "0", "curPage": "1", "pageSize": "20", "totalPage": "0", "totalCount": "0",
        "sign": pro.get("sign", ""),
    }
    j = post("/rs/zydws.do", data)
    if not j:
        return []
    units = []
    for u in j["msg"].get("list", []):
        if str(u.get("schId")) in target_school_codes:  # 只要目标院校
            units.append(u)
    return units


def fetch_yjfxs(pro, unit):
    """第3层：某单位某专业的研究方向/考试科目/招生人数，逐页抓取。"""
    rows = []
    start = 0
    while True:
        data = {
            "zydm": pro["zydm"], "zymc": pro["zymc"], "dwdm": unit["dwdm"],
            "xxfs": unit.get("mxxfs", ""), "dwlxs": unit.get("mdwlxs", ["all"]),
            "tydxs": unit.get("mtydxs", ""), "jsggjh": unit.get("mjsggjh", ""),
            "jsxbjh": unit.get("mjsxbjh", ""),
            "start": str(start), "pageSize": "20", "totalCount": "0",
        }
        j = post("/rs/yjfxs.do", data, ref_zydm=pro["zydm"])
        if not j:
            break
        msg = j["msg"]
        rows.extend(msg.get("list", []))
        if not msg.get("nextPageAvailable"):
            break
        start = msg.get("startOfNextPage", start + 20)
    return rows


def build_record(pro, unit, row):
    """把一层研究方向数据整理成 CSV 行。"""
    # 考试科目：从 kskmz[0] 的 km1..km4 提取
    exam_list = []
    if row.get("kskmz"):
        km = row["kskmz"][0]
        for key in ("km1Vo", "km2Vo", "km3Vo", "km4Vo"):
            vo = km.get(key)
            if vo and vo.get("kskmmc"):
                exam_list.append(f"{vo.get('kskmdm','')} {vo.get('kskmmc','')}")
    return {
        "schId": unit.get("schId"),
        "dwdm": unit.get("dwdm"),
        "school_name": unit.get("dwmc"),
        "college": row.get("yxsmc"),
        "major_code": row.get("zydm"),
        "major_name": row.get("zymc"),
        "research_direction": row.get("yjfxmc"),
        "exam_subjects": json.dumps(exam_list, ensure_ascii=False),
        "plan_count": parse_plan_count(row.get("nzsrsstr")),
        "plan_str": row.get("nzsrsstr"),
        "xwlx": row.get("xwlx"),
    }


def parse_plan_count(s):
    """从'专业：11(不含推免)'等文本解析出数字，失败返回 None。"""
    if not s:
        return None
    m = re.search(r"\d+", str(s))
    return int(m.group(0)) if m else None


def crawl(target_school_codes, max_majors=None, slice_=None):
    """主流程：遍历重点专业，抓取目标院校的招生信息。

    max_majors: 只抓前 N 个专业（调试用）。
    slice_: (start, end) 1-based 闭区间，配合分批抓取。
    """
    records = []
    configs = ACADEMIC_MAJORS + PROFESSIONAL_MAJORS
    if max_majors:
        configs = configs[:max_majors]
    if slice_:
        s, e = slice_
        configs = configs[s - 1:e]

    for idx, major in enumerate(configs, 1):
        print(f"\n[{idx}/{len(configs)}] 处理专业: {major['zymc']}")
        pros = fetch_majors(major)
        print(f"  匹配到 {len(pros)} 个专业条目")
        for pro in pros:
            units = fetch_zydws(pro, target_school_codes)
            if not units:
                continue
            print(f"    专业 {pro['zymc']}({pro['zydm']}) 在目标院校命中 {len(units)} 所")
            for unit in units:
                fx_rows = fetch_yjfxs(pro, unit)
                for row in fx_rows:
                    records.append(build_record(pro, unit, row))
                time.sleep(DELAY)
            time.sleep(DELAY)
        time.sleep(DELAY)

    return records


def save(records, filepath="data/majors.csv"):
    """追加写入并按键去重（schId+dwdm+major_code+research_direction 视为同一方向）。"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    seen = {}
    if os.path.exists(filepath):
        with open(filepath, encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                key = (row["schId"], row["dwdm"], row["major_code"], row["research_direction"])
                seen[key] = row
    for rec in records:
        key = (rec["schId"], rec["dwdm"], rec["major_code"], rec["research_direction"])
        seen[key] = rec
    rows = list(seen.values())
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader()
            w.writerows(rows)
    print(f"\n✅ 已保存 {len(rows)} 条专业数据（本次新增 {len(records)}）到 {filepath}")


if __name__ == "__main__":
    # 从 university 表加载目标院校（985/211/双一流）的 school_code
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from app import app
    from models import University

    with app.app_context():
        targets = {
            str(u.school_code)
            for u in University.query.filter(University.school_type.in_(["985", "211", "双一流"])).all()
        }
    print(f"目标重点院校共 {len(targets)} 所")

    # 全量抓取全部重点专业
    # 支持分批：通过环境变量 MAJOR_START/MAJOR_END 控制抓取范围（1-based，含端点）
    start_idx = int(os.environ.get("MAJOR_START", "1"))
    end_idx = int(os.environ.get("MAJOR_END", str(len(ACADEMIC_MAJORS) + len(PROFESSIONAL_MAJORS))))
    majors_csv = crawl(targets, slice_=(start_idx, end_idx))
    save(majors_csv)
