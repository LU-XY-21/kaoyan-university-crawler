# utils/charts.py - pyecharts 可视化图表生成
"""把数据库里的院校、专业、分数线数据生成 pyecharts 图表。

设计要点：
- CurrentConfig.ONLINE_HOST 指向本地 static/js，图表所需的 echarts.min.js
  和 maps/china.js 都在本地，断网也能正常渲染；
- 每个 make_* 函数只负责查询数据库并返回 chart 对象，
  由 app.py 的 /chart/<key> 路由负责包成完整页面。
"""

import json
from collections import Counter

from pyecharts import options as opts
from pyecharts.charts import Bar, Line, Map, Pie
from pyecharts.globals import CurrentConfig
from sqlalchemy import text

from models import ScoreLine, db

# 使用本地 JS 资源，页面不依赖外网
CurrentConfig.ONLINE_HOST = "/static/js/"

# 统一配色
PALETTE = ["#1d4ed8", "#dc2626", "#ea580c", "#0d9488", "#7c3aed", "#64748b"]
TYPE_COLORS = {"985": ["#dc2626", "#b91c1c"],
               "211": ["#ea580c", "#c2410c"],
               "双一流": ["#2563eb", "#1d4ed8"],
               "普通": ["#94a3b8", "#64748b"]}

# 省份简称 -> 地图区域全称
# echarts 的 china 地图用法定全称（北京市 / 内蒙古自治区），
# 而院校库中存的是简称（北京 / 内蒙古），不转换会导致地图不着色。
PROVINCE_TO_MAP = {
    "北京": "北京市", "天津": "天津市", "河北": "河北省", "山西": "山西省",
    "内蒙古": "内蒙古自治区", "辽宁": "辽宁省", "吉林": "吉林省",
    "黑龙江": "黑龙江省", "上海": "上海市", "江苏": "江苏省",
    "浙江": "浙江省", "安徽": "安徽省", "福建": "福建省", "江西": "江西省",
    "山东": "山东省", "河南": "河南省", "湖北": "湖北省", "湖南": "湖南省",
    "广东": "广东省", "广西": "广西壮族自治区", "海南": "海南省",
    "重庆": "重庆市", "四川": "四川省", "贵州": "贵州省", "云南": "云南省",
    "西藏": "西藏自治区", "陕西": "陕西省", "甘肃": "甘肃省",
    "青海": "青海省", "宁夏": "宁夏回族自治区", "新疆": "新疆维吾尔自治区",
    "台湾": "台湾省", "香港": "香港特别行政区", "澳门": "澳门特别行政区",
}
MAP_TO_PROVINCE = {v: k for k, v in PROVINCE_TO_MAP.items()}


def _province_counts():
    """各省院校数量，按数量降序。"""
    rows = db.session.execute(text(
        "SELECT province, COUNT(*) AS c FROM university "
        "WHERE province IS NOT NULL GROUP BY province ORDER BY c DESC"
    )).all()
    return [(r[0], r[1]) for r in rows]


def province_map():
    """全国院校数量分布地图。"""
    data = _province_counts()
    # 转成地图能识别的法定全称，否则区域不着色
    mapped = [(PROVINCE_TO_MAP.get(p, p), c) for p, c in data]
    max_v = max(c for _, c in data) if data else 0
    m = Map(init_opts=opts.InitOpts(width="100%", height="460px", bg_color="#ffffff"))
    m.add("院校数量", mapped, "china", is_map_symbol_show=False)
    m.set_global_opts(
        title_opts=opts.TitleOpts(
            title="全国研究生招生单位分布",
            subtitle="共 %d 所，覆盖 %d 个省级行政区" % (sum(c for _, c in data), len(data)),
            pos_top="2%", pos_left="center"),
        visualmap_opts=opts.VisualMapOpts(
            max_=max_v, is_piecewise=True,
            pieces=[{"min": 100, "label": "100 所以上"},
                    {"min": 50, "max": 99, "label": "50–99 所"},
                    {"min": 30, "max": 49, "label": "30–49 所"},
                    {"min": 15, "max": 29, "label": "15–29 所"},
                    {"min": 1, "max": 14, "label": "14 所及以下"}],
            pos_left="4%", pos_bottom="6%"),
        tooltip_opts=opts.TooltipOpts(trigger="item", formatter="{b}：{c} 所"),
    )
    m.set_series_opts(label_opts=opts.LabelOpts(is_show=False))
    return m


def type_pie():
    """院校层次占比环形图。"""
    rows = db.session.execute(text(
        "SELECT school_type, COUNT(*) FROM university GROUP BY school_type"
    )).all()
    order = ["985", "211", "双一流", "普通"]
    data = [(t, next((c for s, c in rows if s == t), 0)) for t in order]
    total = sum(c for _, c in data) or 1

    p = Pie(init_opts=opts.InitOpts(width="100%", height="400px", bg_color="#ffffff"))
    p.add("", data, radius=["40%", "62%"], center=["50%", "52%"])
    p.set_colors([TYPE_COLORS[t][0] for t in order])
    p.set_global_opts(
        title_opts=opts.TitleOpts(title="院校层次结构", pos_top="2%", pos_left="center"),
        legend_opts=opts.LegendOpts(orient="vertical", pos_right="2%", pos_top="middle"),
        tooltip_opts=opts.TooltipOpts(
            trigger="item", formatter="{b}：{c} 所（{d}%）"),
    )
    p.set_series_opts(
        label_opts=opts.LabelOpts(formatter="{b}\n{d}%", font_size=11))
    return p


def key_province_bar():
    """重点院校（985/211/双一流）省份分布，横向柱状图取前 12。"""
    rows = db.session.execute(text(
        "SELECT province, COUNT(*) FROM university "
        "WHERE school_type IN ('985','211','双一流') AND province IS NOT NULL "
        "GROUP BY province ORDER BY COUNT(*) DESC, province LIMIT 12"
    )).all()
    names = [r[0] for r in rows][::-1]
    values = [r[1] for r in rows][::-1]
    total = db.session.execute(text(
        "SELECT COUNT(*) FROM university WHERE school_type IN ('985','211','双一流')"
    )).scalar()

    b = Bar(init_opts=opts.InitOpts(width="100%", height="400px", bg_color="#ffffff"))
    b.add_xaxis(names)
    b.add_yaxis("重点院校数", values, color="#1d4ed8",
                category_gap="45%", label_opts=opts.LabelOpts(is_show=True, position="right"))
    b.reversal_axis()
    b.set_global_opts(
        title_opts=opts.TitleOpts(
            title="重点院校省份分布（前 12）",
            subtitle="985 / 211 / 双一流 共 %d 所" % total,
            pos_top="2%", pos_left="center"),
        xaxis_opts=opts.AxisOpts(name="数量"),
        yaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=11)),
        legend_opts=opts.LegendOpts(is_show=False),
        tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
    )
    return b


def gongxue_line():
    """工学 A 区五年国家线趋势，双 Y 轴（总分 vs 单科）。"""
    rows = ScoreLine.query.filter_by(category="工学", zone="A").order_by(ScoreLine.year).all()
    years = [str(r.year) for r in rows]
    totals = [r.total_score for r in rows]
    singles = [r.math_or_pro1 for r in rows]

    line = Line(init_opts=opts.InitOpts(width="100%", height="400px", bg_color="#ffffff"))
    line.add_xaxis(years)
    line.add_yaxis("总分线（左轴）", totals, is_smooth=True, is_symbol_show=True,
                   color="#1d4ed8", yaxis_index=0,
                   label_opts=opts.LabelOpts(is_show=True, position="top", font_size=11),
                   linestyle_opts=opts.LineStyleOpts(width=3))
    line.add_yaxis("单科线（右轴，满分>100）", singles, is_smooth=True, is_symbol_show=True,
                   color="#ea580c", yaxis_index=1,
                   label_opts=opts.LabelOpts(is_show=True, position="right",
                                             font_size=10, distance=6),
                   linestyle_opts=opts.LineStyleOpts(width=2, type_="dashed"))
    line.extend_axis(yaxis=opts.AxisOpts(name="单科线", min_=30, max_=70,
                                         name_location="middle", name_gap=30))
    line.set_global_opts(
        title_opts=opts.TitleOpts(
            title="工学 A 区国家线五年趋势",
            subtitle="2022–2026 年总分线与单科线变化",
            pos_top="2%", pos_left="2%"),
        xaxis_opts=opts.AxisOpts(name="年份", type_="category", boundary_gap=False,
                                 name_location="middle", name_gap=28),
        yaxis_opts=opts.AxisOpts(name="总分", min_=240, max_=290,
                                 name_location="middle", name_gap=30),
        legend_opts=opts.LegendOpts(pos_top="3%", pos_right="3%"),
        tooltip_opts=opts.TooltipOpts(trigger="axis"),
    )
    return line


def category_bar():
    """2026 年各学科门类 A 区总分线对比（纵向柱状，按分数降序）。"""
    rows = ScoreLine.query.filter_by(year=2026, zone="A") \
        .filter(ScoreLine.category != "工学（照顾专业）") \
        .order_by(ScoreLine.total_score.desc()).all()
    names = [r.category for r in rows]
    values = [r.total_score for r in rows]

    b = Bar(init_opts=opts.InitOpts(width="100%", height="420px", bg_color="#ffffff"))
    b.add_xaxis(names)
    b.add_yaxis("总分线", values, color="#1d4ed8", category_gap="40%",
                label_opts=opts.LabelOpts(is_show=True, position="top", font_size=11))
    b.set_global_opts(
        title_opts=opts.TitleOpts(
            title="2026 年各学科门类 A 区总分线",
            subtitle="按总分线从高到低排列",
            pos_top="2%", pos_left="center"),
        xaxis_opts=opts.AxisOpts(
            axislabel_opts=opts.LabelOpts(rotate=35, font_size=11, interval=0)),
        yaxis_opts=opts.AxisOpts(name="总分", min_=120, max_=380),
        legend_opts=opts.LegendOpts(is_show=False),
        tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
    )
    return b


def major_bar():
    """重点专业招生记录数 Top 10（反映采集覆盖的专业结构）。"""
    rows = db.session.execute(text(
        "SELECT major_name, COUNT(*) AS c FROM major "
        "WHERE major_name IS NOT NULL GROUP BY major_name "
        "ORDER BY c DESC, major_name LIMIT 10"
    )).all()
    names = [r[0] for r in rows][::-1]
    values = [r[1] for r in rows][::-1]

    b = Bar(init_opts=opts.InitOpts(width="100%", height="400px", bg_color="#ffffff"))
    b.add_xaxis(names)
    b.add_yaxis("招生记录数", values, color="#0d9488", category_gap="45%",
                label_opts=opts.LabelOpts(is_show=True, position="right"))
    b.reversal_axis()
    b.set_global_opts(
        title_opts=opts.TitleOpts(
            title="招生记录最多的专业（Top 10）", pos_top="2%", pos_left="center"),
        xaxis_opts=opts.AxisOpts(name="记录数"),
        yaxis_opts=opts.AxisOpts(axislabel_opts=opts.LabelOpts(font_size=11)),
        legend_opts=opts.LegendOpts(is_show=False),
        tooltip_opts=opts.TooltipOpts(trigger="axis", axis_pointer_type="shadow"),
    )
    return b


# 图表注册表：key -> (生成函数, 说明文字)
CHART_REGISTRY = {
    "province_map": (province_map, "全国院校分布地图"),
    "type_pie": (type_pie, "院校层次占比"),
    "key_province_bar": (key_province_bar, "重点院校省份分布"),
    "gongxue_line": (gongxue_line, "工学 A 区五年国家线趋势"),
    "category_bar": (category_bar, "2026 年各门类总分线对比"),
    "major_bar": (major_bar, "招生记录最多的专业"),
}


def build_chart(key):
    """按 key 生成图表对象；不存在则返回 None。"""
    item = CHART_REGISTRY.get(key)
    return item[0]() if item else None
