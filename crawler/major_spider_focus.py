# crawler/major_spider_focus.py
"""按“指定院校”补抓专业目录（第 3 周爬虫的定向版）。

为什么需要它：
    major_spider.py 走的是“专业 → 全部招生单位”的维度，一个专业有 274 所招生单位、
    每页只返回 10 条，靠翻页命中目标院校要 28 页/专业，19 个专业就是 500+ 请求，
    未登录 IP 配额撑不住，跑到一半就被风控截断——这正是库里 936 所院校只有 31 所
    有数据、且几乎全在北京的原因。

本脚本改用反向策略：
    zydws.do 支持 dwmc（学校名）精确过滤，一校一专业只花 1 个请求，
    5 所院校 × 19 个专业 ≈ 95 个第 2 层请求，配额可控。

用法：
    python crawler/major_spider_focus.py                       # 默认抓 5 所目标院校
    python crawler/major_spider_focus.py 四川大学 重庆大学      # 指定院校
"""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from crawler.major_spider import (
    ACADEMIC_MAJORS, PROFESSIONAL_MAJORS, DELAY,
    post, fetch_majors, fetch_yjfxs, build_record, save,
)

# 默认目标：用户报考与关注的核心院校
DEFAULT_SCHOOLS = ["四川大学", "西南交通大学", "西南财经大学", "重庆大学", "电子科技大学"]
MAX_FAIL_STREAK = 3   # 连续失败多少次判定为被风控，停止并保存


def fetch_zydw_by_name(pro, school_name):
    """第 2 层（定向版）：按学校名精确查该专业的招生单位，只取完全同名的一条。"""
    data = {
        "zydm": pro["zydm"], "zymc": pro["zymc"], "dwmc": school_name, "dwdm": "",
        "ssdm": "", "xxfs": "", "dwlxs": ["all"], "tydxs": "",
        "jsggjh": "", "jsxbjh": "",
        "start": "0", "curPage": "1", "pageSize": "20",
        "totalPage": "0", "totalCount": "0", "sign": pro.get("sign", ""),
    }
    j = post("/rs/zydws.do", data, retries=1)
    if not j:
        return None                      # None 表示请求失败/风控，False 表示查无此校
    for u in j["msg"].get("list", []):
        if u.get("dwmc") == school_name:
            return u
    return False


def crawl_focus(schools, configs=None, flush=None):
    """主流程：按院校 × 专业定向抓取，遇连续风控即停。

    flush: 可选回调，签名 flush(records)。每抓完一所院校就调用一次，
           用于把已抓数据立刻落盘——中途关机/断网最多丢当前这一所，
           不会让整轮白跑（追加去重，反复重跑安全）。
    """
    records = []
    configs = configs or (ACADEMIC_MAJORS + PROFESSIONAL_MAJORS)
    fail_streak = 0
    blocked = False

    for si, school in enumerate(schools, 1):
        print(f"\n===== [{si}/{len(schools)}] {school} =====")
        before = len(records)
        for mi, major in enumerate(configs, 1):
            if blocked:
                break
            pros = fetch_majors(major)
            if not pros:
                fail_streak += 1
                print(f"  [{mi}/{len(configs)}] {major['zymc']}: 专业列表为空（风控？）")
                if fail_streak >= MAX_FAIL_STREAK:
                    blocked = True
                time.sleep(DELAY)
                continue

            hit = 0
            for pro in pros:
                unit = fetch_zydw_by_name(pro, school)
                if unit is None:                     # 风控
                    fail_streak += 1
                    if fail_streak >= MAX_FAIL_STREAK:
                        print("  ⚠ 连续风控，停止抓取")
                        blocked = True
                        break
                    time.sleep(DELAY)
                    continue
                fail_streak = 0
                if not unit:                         # 该校没招这个专业
                    continue
                rows = fetch_yjfxs(pro, unit)
                if rows:
                    hit += len(rows)
                    for row in rows:
                        records.append(build_record(pro, unit, row))
                time.sleep(DELAY)
            print(f"  [{mi}/{len(configs)}] {major['zymc']}: {hit} 条方向")
        if flush and len(records) > before:
            flush(records)                           # 本校抓完立刻落盘
            print(f"  ↳ 已落盘（累计 {len(records)} 条）")
        time.sleep(DELAY)

    print(f"\n本轮共抓 {len(records)} 条" + ("（因风控提前停止）" if blocked else ""))
    return records


if __name__ == "__main__":
    schools = sys.argv[1:] or DEFAULT_SCHOOLS
    print("目标院校:", "、".join(schools))
    data = crawl_focus(schools)
    if data:
        save(data, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                "data", "majors.csv"))
    else:
        print("没有抓到数据，未写入 CSV")
