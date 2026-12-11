# ai/retrieve.py - 检索层
# 职责：从用户的中文问题里抽条件（分数/省份/院校层次/专业），
# 然后去 MySQL 里把相关的院校+专业记录捞出来，交给生成层。
#
# 为什么用 SQL 而不是向量检索：本项目的数据是强结构化的（院校、专业、分数线
# 都有明确字段），按字段精确过滤比语义相似度更准、更快、也更好解释。

import re

from models import db, University, Major, ScoreLine


# 口语词 → 库里真实专业名的映射（数据库里的名字比较正式，用户不会那么说）
MAJOR_ALIASES = {
    '计算机': ['计算机科学与技术', '计算机技术', '计算机系统结构'],
    '计科': ['计算机科学与技术'],
    '软工': ['软件工程'],
    '软件': ['软件工程'],
    '人工智能': ['人工智能', '电子信息'],
    '电子': ['电子信息', '电子科学与技术'],
    '通信': ['信息与通信工程'],
    '网安': ['网络空间安全'],
    '网络安全': ['网络空间安全'],
    '控制': ['控制科学与工程'],
    '自动化': ['控制科学与工程', '控制工程'],
    '金融': ['金融'],
    '会计': ['会计'],
    '统计': ['应用统计'],
    '数学': ['数学'],
    '法硕': ['法律（非法学）', '法律（法学）'],
    '法律': ['法律（非法学）', '法律（法学）'],
    '机械': ['机械', '机械工程'],
    '电气': ['电气工程'],
}

# 模块级缓存，避免每次提问都扫一遍全表
_MAJOR_NAMES = None
_PROVINCES = None


def _major_names():
    global _MAJOR_NAMES
    if _MAJOR_NAMES is None:
        rows = db.session.query(Major.major_name).distinct().all()
        # 按长度倒序，保证「计算机科学与技术」优先于「计算机」
        _MAJOR_NAMES = sorted({r[0] for r in rows if r[0]}, key=len, reverse=True)
    return _MAJOR_NAMES


def _provinces():
    global _PROVINCES
    if _PROVINCES is None:
        rows = db.session.query(University.province).distinct().all()
        _PROVINCES = sorted({r[0] for r in rows if r[0]}, key=len, reverse=True)
    return _PROVINCES


def extract_intent(question):
    """从问题里抽结构化条件。抽不到就留空，不做硬猜。"""
    intent = {
        'score': None,
        'provinces': [],
        'school_type': None,
        'majors': [],
        'year': None,
    }

    # 分数：优先匹配「380分」这种带单位的，避免把年份当分数
    m = re.search(r'(\d{3})\s*分', question)
    if m:
        score = int(m.group(1))
        if 100 <= score <= 500:
            intent['score'] = score

    # 年份
    m = re.search(r'(20\d{2})\s*年', question)
    if m:
        intent['year'] = int(m.group(1))

    # 省份
    for p in _provinces():
        if p in question:
            intent['provinces'].append(p)

    # 院校层次
    if '985' in question:
        intent['school_type'] = '985'
    elif '211' in question:
        intent['school_type'] = '211'
    elif '双一流' in question:
        intent['school_type'] = '双一流'

    # 专业：先查别名，再直接匹配库里的正式名称
    found = []
    for alias, reals in MAJOR_ALIASES.items():
        if alias in question:
            found.extend(reals)
    for name in _major_names():
        if name in question:
            found.append(name)

    # 去重并保序，同时剔除被更长名字包含的短名字
    uniq = []
    for name in found:
        if name not in uniq:
            uniq.append(name)
    intent['majors'] = [n for n in uniq
                        if not any(n != o and n in o for o in uniq)]

    return intent


def retrieve(intent, limit=12):
    """按条件查候选院校专业记录。返回 (记录列表, 命中总数)。"""
    query = db.session.query(Major, University).join(
        University, Major.university_id == University.id)

    if intent['provinces']:
        query = query.filter(University.province.in_(intent['provinces']))
    if intent['school_type']:
        query = query.filter(University.school_type == intent['school_type'])
    if intent['majors']:
        query = query.filter(Major.major_name.in_(intent['majors']))

    # 一道条件都没有时，默认给重点院校里招生规模最大的专业，避免空手而归
    if not (intent['provinces'] or intent['school_type'] or intent['majors']):
        query = query.filter(University.school_type.in_(['985', '211']))
        query = query.order_by(Major.plan_count.desc())
    else:
        query = query.order_by(University.id)

    total = query.count()
    rows = query.limit(limit).all()

    import json
    records = []
    for major, school in rows:
        subjects = []
        if major.exam_subjects:
            try:
                data = json.loads(major.exam_subjects)
                subjects = [str(x) for x in data] if isinstance(data, list) else [str(data)]
            except (ValueError, TypeError):
                subjects = [str(major.exam_subjects)]

        records.append({
            'school': school.school_name,
            'school_type': school.school_type,
            'province': school.province,
            'is_34': school.is_34 == '是',
            'major': major.major_name,
            'major_code': major.major_code,
            'college': major.college,
            'direction': major.research_direction,
            'plan_count': major.plan_count,
            'subjects': subjects,
        })

    return _merge_directions(records), total


def _merge_directions(records):
    """把同一专业的多个研究方向合并成一行。

    研招网一个专业下按研究方向拆成多行，招生人数是该专业合计，所以列表里
    会出现看着一模一样的几行。合并后表格更干净，也给大模型省 token。
    """
    merged = {}
    order = []
    for r in records:
        key = (r['school'], r['major_code'], r['major'],
               r['college'], r['plan_count'])
        if key in merged:
            d = (r.get('direction') or '').strip()
            if d and d not in merged[key]['directions']:
                merged[key]['directions'].append(d)
        else:
            item = dict(r)
            d = (r.get('direction') or '').strip()
            item['directions'] = [d] if d else []
            merged[key] = item
            order.append(key)
    return [merged[k] for k in order]


def national_line(category='工学', zone='A', year=None):
    """取某门类某年的国家线，用来给分数做参照。"""
    query = ScoreLine.query.filter_by(category=category, zone=zone)
    if year:
        query = query.filter_by(year=year)
    row = query.order_by(ScoreLine.year.desc()).first()
    if not row:
        return None
    return {
        'year': row.year,
        'category': row.category,
        'zone': row.zone,
        'total': row.total_score,
        'politics': row.politics,
        'english': row.english,
        'math': row.math_or_pro1,
        'pro2': row.pro2,
    }