# crawler/school_spider.py
"""院校信息爬虫：从研招网院校库采集招生单位基础信息。

数据来源：中国研究生招生信息网 https://yz.chsi.com.cn/sch/
每页20条，通过 start 参数翻页（start = (页码-1) * 20）。
"""

import re
import time
import csv
import os
import requests
from bs4 import BeautifulSoup

BASE_URL = "https://yz.chsi.com.cn/sch/"
PAGE_SIZE = 20
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0 Safari/537.36"
}
DELAY = 1.0  # 每页请求间隔(秒)，礼貌爬取，避免给对方服务器造成压力


def fetch_page(start, retries=3):
    """请求一页院校列表，返回 BeautifulSoup 对象；重试 retries 次仍失败则返回 None。"""
    url = BASE_URL if start == 0 else f"{BASE_URL}?start={start}"
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, headers=HEADERS, timeout=20)
            resp.encoding = "utf-8"
            if resp.status_code == 200:
                return BeautifulSoup(resp.text, "lxml")
            print(f"  请求异常 状态码={resp.status_code}，第{attempt}次重试")
        except requests.RequestException as e:
            print(f"  请求失败: {e}，第{attempt}次重试")
        time.sleep(2)
    print(f"  该页(start={start}) 多次重试失败，跳过")
    return None


def parse_item(item):
    """解析一张院校卡片，返回一条字典；解析失败返回 None。"""
    name_node = item.select_one("a.name")
    if not name_node:
        return None

    # 院校编号：从链接 schoolInfo--schId-367878.dhtml 中提取数字
    match = re.search(r"schId-(\d+)", name_node["href"])
    school_code = match.group(1) if match else None

    school_name = name_node.get_text(strip=True)

    # “双一流”标签（普通院校该标签不存在）
    tag_node = item.select_one("span.sch-tag")
    is_double_first = bool(tag_node and "双一流" in tag_node.get_text())

    # 部门行：省份 / 主管部门 / 其他标签，用 col-line 图标分隔线分段
    province = department = ""
    is_34 = "否"
    dep = item.select_one("div.sch-department")
    if dep:
        sections, current = [], []
        for node in dep.contents:
            classes = node.get("class", []) if hasattr(node, "get") else []
            if node.name == "span" and "col-line" in classes:
                sections.append(current)
                current = []
            elif node.name == "span" and "item-depart-title" in classes:
                continue  # 跳过“主管部门：”这个标题文字
            elif node.name == "i":
                continue  # 跳过定位图标
            else:
                text = node.get_text(strip=True) if hasattr(node, "get_text") else str(node).strip()
                if text:
                    current.append(text)
        sections.append(current)

        province = " ".join(sections[0]).strip() if sections else ""
        department = " ".join(sections[1]).strip() if len(sections) > 1 else ""
        rest_tags = " ".join(" ".join(sec) for sec in sections[2:])
        is_34 = "是" if "自划线" in rest_tags else "否"

    return {
        "school_code": school_code,
        "school_name": school_name,
        "province": province,
        "city": None,  # 列表页没有城市信息，后续可从详情页补充
        "school_type": "双一流" if is_double_first else "普通",
        "department": department,
        "is_34": is_34,
    }


def crawl_all_schools(max_pages=None):
    """遍历分页抓取全部院校；max_pages 用于调试时限制页数。返回字典列表。"""
    records = []
    page = 0
    while True:
        start = page * PAGE_SIZE
        soup = fetch_page(start)
        if soup is None:
            break

        items = soup.select("div.sch-item")
        if not items:
            break  # 已到末页，没有更多卡片

        for item in items:
            record = parse_item(item)
            if record:
                records.append(record)

        print(f"第 {page + 1} 页：抓取 {len(items)} 所，累计 {len(records)} 所")
        page += 1

        if max_pages and page >= max_pages:
            break
        time.sleep(DELAY)

    return records


def save_to_csv(records, filepath="data/schools.csv"):
    """把原始采集结果保存为 CSV 留档（后续入库以这份 CSV 为中间层）。"""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        if records:
            writer = csv.DictWriter(f, fieldnames=records[0].keys())
            writer.writeheader()
            writer.writerows(records)
    print(f"✅ 已保存 {len(records)} 条原始数据到 {filepath}")


if __name__ == "__main__":
    # 全量采集：max_pages=None 爬全部47页；调试时可改成 2 只爬前2页。
    schools = crawl_all_schools(max_pages=None)
    save_to_csv(schools)
