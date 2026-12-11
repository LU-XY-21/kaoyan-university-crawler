# crawler/score_line_spider.py
"""国家线爬虫：采集 2022-2026 五年"全国硕士研究生招生考试考生进入复试的初试成绩基本要求"。

数据源（均为教育部/研招网公开页面）：
- 2024/2025/2026：研招网 kp 公告页（HTML 表格，table01）
- 2022/2023：教育部/中国政府网发布的官方 PDF（pdfplumber 解析）

采集口径（五年可比）：
    14 个学科门类主行 + 教育学（体育学）+ 工学（照顾专业），各含 A/B 两区
    每年 = 16 类 × 2 区 = 32 条，5 年 ≈ 160 条

字段映射（score_line 表）：
    politics      = 单科（满分=100分）线（政治、英语同为 100 分科目，取同一值）
    english       = 单科（满分=100分）线
    math_or_pro1  = 单科（满分>100分）线（数学、专业课等）
    pro2          = 空（国家线不分专业课一/二）
    source        = 国家线

运行：python crawler/score_line_spider.py
"""

import csv
import os
import re
import time

import pdfplumber
import requests
from bs4 import BeautifulSoup

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_PATH = os.path.join(DATA_DIR, "score_lines.csv")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36",
    "Accept-Language": "zh-CN,zh;q=0.9",
}

# 网页数据源（2024-2026）
HTML_SOURCES = {
    2026: "https://yz.chsi.com.cn/kyzx/kp/202602/20260228/2293449093.html",
    2025: "https://yz.chsi.com.cn/kyzx/kp/202502/20250224/2293352975.html",
    2024: "https://yz.chsi.com.cn/kyzx/kp/202403/20240312/2293269492.html",
}
# PDF 数据源（2022-2023）
PDF_SOURCES = {
    2023: "http://www.moe.gov.cn/jyb_xwfb/gzdt_gzdt/s5987/202303/W020230310707949584507.pdf",
    2022: "https://www.gov.cn/xinwen/2022-03/13/5678807/files/43cf93365702462387167b58fd4d2467.pdf",
}

# 主门类（统一命名）
MAIN_CATEGORIES = ["哲学", "经济学", "法学", "教育学", "文学", "历史学",
                   "理学", "工学", "农学", "医学", "军事学", "管理学",
                   "艺术学", "交叉学科"]


def is_int(s):
    """判断单元格是否为整数（用于识别表格列结构）。"""
    return bool(re.fullmatch(r"-?\d+", str(s).strip()))


def expand_table(table):
    """把带 rowspan/colspan 的 HTML 表格展开成二维矩阵。"""
    rows = table.find_all("tr")
    grid = {}
    max_c = 0
    for r, tr in enumerate(rows):
        c = 0
        for cell in tr.find_all(["td", "th"]):
            while (r, c) in grid:
                c += 1
            text = cell.get_text(" ", strip=True)
            rs = int(cell.get("rowspan", 1))
            cs = int(cell.get("colspan", 1))
            for dr in range(rs):
                for dc in range(cs):
                    grid[(r + dr, c + dc)] = text
            c += cs
            max_c = max(max_c, c)
    return [[grid.get((r, c), "") for c in range(max_c)] for r in range(len(rows))]


def clean_major_name(text):
    """'医学[10] ④' -> '医学'；'交叉学科[14]' -> '交叉学科'。"""
    m = re.match(r"([\u4e00-\u9fa5]+)", str(text).strip())
    return m.group(1) if m else str(text).strip()


def map_category(major_name, sub_name):
    """把每年的行映射为统一类别名；不需要的行返回 None。

    major_name: 学科门类（已清洗为纯中文名）
    sub_name  : 一级学科/专业学位类别列
    """
    sub = str(sub_name or "")
    # 特色行
    if "体育" in sub:
        return "教育学（体育学）"
    if "工学照顾" in sub:
        return "工学（照顾专业）"
    # 只保留主行：各学科专业 / 其他学科专业
    if sub in ("各学科专业", "其他学科专业"):
        return major_name if major_name in MAIN_CATEGORIES else None
    # 其余（工商管理、会计、中医学等细分）不采集，保证五年口径一致
    return None


def parse_html_year(year, url):
    """解析 2024-2026 年网页表格，返回记录列表。"""
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.encoding = "utf-8"
    soup = BeautifulSoup(resp.text, "lxml")
    table = soup.find("table", class_="table01")
    if not table:
        raise RuntimeError(f"{year} 未找到 table01 表格")

    matrix = expand_table(table)
    records = []
    for row in matrix[2:]:                       # 跳过两行表头
        if len(row) < 7:
            continue
        major = clean_major_name(row[0])
        sub = row[1]
        cat = map_category(major, sub)
        if not cat:
            continue

        # 两种列结构：
        #   2025/2026: [门类, 类别, A总分, A100, A>100, B总分, B100, B>100, 少数民族, 备注]
        #   2024     : [门类, 类别, 类别, A总分, A100, A>100, B总分, B100, B>100, 备注]
        if is_int(row[2]):
            vals = row[2:8]
        elif len(row) >= 9 and is_int(row[3]):
            vals = row[3:9]
        else:
            continue
        if not all(is_int(v) for v in vals):
            continue

        a_total, a_100, a_150, b_total, b_100, b_150 = (int(v) for v in vals)
        records.extend([
            dict(year=year, category=cat, zone="A", total_score=a_total,
                 politics=a_100, english=a_100, math_or_pro1=a_150, pro2="", source="国家线"),
            dict(year=year, category=cat, zone="B", total_score=b_total,
                 politics=b_100, english=b_100, math_or_pro1=b_150, pro2="", source="国家线"),
        ])
    print(f"  {year} 网页解析：{len(records)} 条（{len(records)//2} 类×2区）")
    return records


def pdf_major_to_category(name):
    """PDF 学术学位表的名称 -> 统一类别名；跳过不采集的行。"""
    n = str(name).strip()
    if not n:
        return None
    if "少数民族" in n or "骨干" in n:          # 说明性/政策行
        return None
    if n.startswith("体育学"):
        return "教育学（体育学）"
    if n.startswith("工学照顾"):
        return "工学（照顾专业）"
    if n.startswith("中医"):                     # 中医照顾专业：2025/2026 无对应行，跳过
        return None
    # 去掉括号说明后比对主门类
    base = re.sub(r"（.*?）|\(.*?\)", "", n)
    base = re.sub(r"[③④⑤⑥]", "", base).strip()
    if base in MAIN_CATEGORIES:
        return base
    return None


def parse_pdf_year(year, url):
    """下载并解析 2022-2023 年 PDF 学术学位表（第1页），返回记录列表。"""
    pdf_path = os.path.join(DATA_DIR, f"fsx{year}.pdf")
    if not os.path.exists(pdf_path):
        resp = requests.get(url, headers=HEADERS, timeout=60)
        resp.raise_for_status()
        with open(pdf_path, "wb") as f:
            f.write(resp.content)
        print(f"  已下载 PDF：{pdf_path}（{len(resp.content)} 字节）")

    records = []
    with pdfplumber.open(pdf_path) as pdf:
        table = pdf.pages[0].extract_tables()[0]   # 第1页：学术学位类
    for row in table:
        cells = [("" if c is None else str(c).replace("\n", "")).strip() for c in row]
        if len(cells) < 7:
            continue
        cat = pdf_major_to_category(cells[0])
        if not cat:
            continue
        vals = cells[1:7]
        if not all(is_int(v) for v in vals):
            continue
        a_total, a_100, a_150, b_total, b_100, b_150 = (int(v) for v in vals)
        records.extend([
            dict(year=year, category=cat, zone="A", total_score=a_total,
                 politics=a_100, english=a_100, math_or_pro1=a_150, pro2="", source="国家线"),
            dict(year=year, category=cat, zone="B", total_score=b_total,
                 politics=b_100, english=b_100, math_or_pro1=b_150, pro2="", source="国家线"),
        ])
    print(f"  {year} PDF 解析：{len(records)} 条（{len(records)//2} 类×2区）")
    return records


def save(records):
    """按 (year, category, zone) 去重后写 CSV。"""
    seen = {}
    for r in records:
        seen[(r["year"], r["category"], r["zone"])] = r
    rows = sorted(seen.values(), key=lambda x: (x["year"], x["category"], x["zone"]))
    with open(CSV_PATH, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["year", "category", "zone", "total_score",
                                          "politics", "english", "math_or_pro1", "pro2", "source"])
        w.writeheader()
        w.writerows(rows)
    print(f"✅ 已保存 {len(rows)} 条分数线到 {CSV_PATH}")


def main():
    os.makedirs(DATA_DIR, exist_ok=True)
    all_records = []
    print("开始采集 2024-2026 网页数据 …")
    for year, url in sorted(HTML_SOURCES.items(), reverse=True):
        try:
            all_records += parse_html_year(year, url)
        except Exception as e:
            print(f"  ⚠ {year} 网页采集失败：{e}")
        time.sleep(1.5)

    print("开始采集 2022-2023 PDF 数据 …")
    for year, url in sorted(PDF_SOURCES.items(), reverse=True):
        try:
            all_records += parse_pdf_year(year, url)
        except Exception as e:
            print(f"  ⚠ {year} PDF 采集失败：{e}")
        time.sleep(1.5)

    save(all_records)


if __name__ == "__main__":
    main()
