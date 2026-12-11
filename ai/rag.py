# ai/rag.py - 生成层
# 把检索到的院校记录拼成上下文，交给大模型组织成人话。
# 没配 key 或调用失败时，自动降级成本地模板回答，页面不会白屏。

import re

from ai.llm import LLMError, chat, is_ready
from ai.retrieve import extract_intent, national_line, retrieve


SYSTEM_PROMPT = """你是一个考研择校助手，服务于正在准备考研的学生。

【你的信息来源】
你只能使用下面【候选数据】里给出的院校和专业记录来回答。这些数据来自研招网采集。

【硬性要求】
1. 绝对不许编造候选数据之外的院校、专业、招生人数或考试科目。
2. 如果候选数据不足以回答用户的问题，直接说明"现有数据里没有符合条件的记录"，并建议放宽条件，不要凭空推荐。
3. 回答要有结构：先一句话给结论，再分条列出推荐院校（每所写清：学校、专业、招生人数、考试科目），最后一句提醒以研招网官方目录为准。
4. 不要重复候选数据里的所有条目，挑最贴合用户条件的最多 6 所来说，其余一句话带过。
5. 用简体中文，语气平实，不要用夸张的营销腔。
6. 输出纯文本，不要使用任何 Markdown 记号：不要用 ** 加粗、不要用 # 做标题、不要用 ``` 代码块。需要编号就用「1. 2.」或「-」。
"""


def _clean(text):
    """兜底清理大模型偶尔漏出来的 Markdown 记号。

    提示词里已经要求输出纯文本，但模型不是每次都听话，
    这里做一次正则清洗，保证页面不会出现裸的 ** 或 ### 。
    """
    text = text.replace('**', '').replace('```', '')
    text = re.sub(r'^#{1,6}\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _format_context(records):
    """把结构化记录变成大模型能读的纯文本。"""
    lines = []
    for i, r in enumerate(records, 1):
        subjects = '、'.join(r['subjects']) if r['subjects'] else '未采集'
        plan = '%s 人' % r['plan_count'] if r['plan_count'] else '未公布'
        dirs = '、'.join(r['directions'][:4]) if r.get('directions') else ''
        lines.append(
            '%d. %s（%s，%s）| %s %s | 学院：%s | 招生：%s | 考试科目：%s%s'
            % (i, r['school'], r['school_type'], r['province'] or '省份未知',
               r['major'], r['major_code'] or '', r['college'] or '未注明',
               plan, subjects, (' | 研究方向：%s' % dirs) if dirs else '')
        )
    return '\n'.join(lines)


def _format_line(line):
    if not line:
        return ''
    return ('%d 年 %s %s区国家线：总分 %s，政治 %s，英语 %s，数学/专业课一 %s，专业课二 %s'
            % (line['year'], line['category'], line['zone'], line['total'],
               line['politics'], line['english'], line['math'], line['pro2']))


def _local_answer(question, intent, records, total, line):
    """没配 key 时的降级回答：把检索结果用固定模板写出来。"""
    parts = []
    parts.append('【本地检索模式】当前未接入大模型，下面是系统直接从数据库里查到的事实记录。')
    parts.append('')

    cond = []
    if intent['majors']:
        cond.append('专业：' + '、'.join(intent['majors']))
    if intent['provinces']:
        cond.append('省份：' + '、'.join(intent['provinces']))
    if intent['school_type']:
        cond.append('层次：' + intent['school_type'])
    if intent['score']:
        cond.append('你的分数：%d' % intent['score'])
    parts.append('识别到的条件：' + ('；'.join(cond) if cond else '未识别到明确条件，已按重点院校招生规模排序'))
    parts.append('命中记录：%d 条，下面列出前 %d 条。' % (total, len(records)))
    parts.append('')

    for i, r in enumerate(records, 1):
        subjects = '、'.join(r['subjects']) if r['subjects'] else '未采集'
        plan = '%s 人' % r['plan_count'] if r['plan_count'] else '未公布'
        parts.append('%d. %s（%s，%s）' % (i, r['school'], r['school_type'], r['province'] or '—'))
        parts.append('   %s %s｜%s｜招生 %s' % (r['major'], r['major_code'] or '', r['college'] or '—', plan))
        parts.append('   考试科目：%s' % subjects)
        dirs = '、'.join(r['directions'][:4]) if r.get('directions') else ''
        if dirs:
            parts.append('   研究方向：%s' % dirs)

    if line:
        parts.append('')
        parts.append('对照参考：%s' % _format_line(line))

    parts.append('')
    parts.append('以上数据来自研招网采集，具体以各校研究生院当年公布的招生目录为准。')
    return '\n'.join(parts)


def answer_question(question):
    """主入口：检索 → 生成。

    返回 {
      'mode': 'ai' | 'local',
      'answer': 文本,
      'records': 结构化记录,
      'total': 命中总数,
      'intent': 识别到的条件,
      'line': 国家线参照,
      'usage': token 用量（本地模式为空）,
      'error': 降级原因（正常时为 None）
    }
    """
    intent = extract_intent(question)
    records, total = retrieve(intent, limit=12)

    # 工科为主的场景，默认拿工学国家线做参照
    line = national_line('工学', 'A')
    if intent['score'] and line:
        gap = intent['score'] - (line['total'] or 0)
        line['gap'] = gap

    result = {
        'mode': 'local',
        'answer': '',
        'records': records,
        'total': total,
        'intent': intent,
        'line': line,
        'usage': {},
        'error': None,
    }

    if not records:
        result['answer'] = (
            '现有数据里没有符合条件的记录。\n\n'
            '可以试试放宽条件：去掉省份或院校层次限制，或者换一个专业名称。\n'
            '（院校基础信息覆盖 936 所，但招生专业目录只采集了 112 所重点院校，'
            '普通院校暂无专业记录。）')
        return result

    if is_ready():
        user_prompt = (
            '用户的问题：%s\n\n'
            '【候选数据】\n%s\n\n'
            '【参考分数线】%s\n\n'
            '请基于以上候选数据回答用户的问题。'
            % (question, _format_context(records),
               _format_line(line) if line else '无')
        )
        try:
            text, usage = chat([
                {'role': 'system', 'content': SYSTEM_PROMPT},
                {'role': 'user', 'content': user_prompt},
            ])
            result.update({'mode': 'ai', 'answer': _clean(text),
                           'usage': usage})
            return result
        except LLMError as exc:
            # 调用失败不报错给用户看技术细节，降级并用一句话说明
            result['error'] = str(exc)

    result['answer'] = _local_answer(question, intent, records, total, line)
    return result