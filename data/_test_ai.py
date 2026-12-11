# data/_test_ai.py - 第8周 AI 问答模块回归测试
# 除最后一组外不调用真实大模型接口，避免浪费额度。

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import app
from ai import rag, ratelimit
from ai.retrieve import extract_intent, retrieve, national_line

ok, fail = 0, 0


def check(name, cond, extra=''):
    global ok, fail
    if cond:
        ok += 1
        print(f'  [OK]   {name}')
    else:
        fail += 1
        print(f'  [FAIL] {name}  {extra}')


with app.app_context():
    print('--- 1. 条件抽取 ---')
    it = extract_intent('我考 380 分，想留在四川读软件工程')
    check('抽出分数 380', it['score'] == 380, it['score'])
    check('抽出省份 四川', '四川' in it['provinces'], it['provinces'])
    check('抽出专业 软件工程', '软件工程' in it['majors'], it['majors'])

    it = extract_intent('北京 985 的计算机专业')
    check('抽出 985', it['school_type'] == '985', it['school_type'])
    check('抽出北京', '北京' in it['provinces'], it['provinces'])
    check('计算机别名展开', '计算机科学与技术' in it['majors'], it['majors'])

    it = extract_intent('工学 2026 年国家线是多少')
    check('抽出年份 2026', it['year'] == 2026, it['year'])
    check('年份不会被当成分数', it['score'] is None, it['score'])

    it = extract_intent('帮我推荐几个学校')
    check('无明确条件时不硬猜', not it['provinces'] and not it['majors'])

    print('--- 2. 检索 ---')
    it = extract_intent('四川的软件工程')
    recs, total = retrieve(it)
    check('检索有结果', total > 0, total)
    check('记录字段完整', all(k in recs[0] for k in
                         ['school', 'major', 'plan_count', 'subjects']))
    check('全部命中四川', all(r['province'] == '四川' for r in recs))

    it = extract_intent('西藏的金融')
    recs, total = retrieve(it)
    check('无匹配时返回空', total == 0, total)

    print('--- 3. 国家线参照 ---')
    line = national_line('工学', 'A')
    check('工学 A 区有数据', line is not None)
    check('2026 工学 A 区总分 264', line['total'] == 264, line['total'])

    print('--- 4. 无 key 时降级到本地检索 ---')
    origin = rag.is_ready
    rag.is_ready = lambda: False
    try:
        res = rag.answer_question('四川的软件工程')
        check('模式为 local', res['mode'] == 'local', res['mode'])
        check('降级回答有内容', len(res['answer']) > 50)
        check('降级回答标注了模式', '本地检索模式' in res['answer'])
        check('降级时无 token 用量', not res['usage'])
    finally:
        rag.is_ready = origin

    print('--- 5. 空结果的处理 ---')
    origin = rag.is_ready
    rag.is_ready = lambda: False
    try:
        res = rag.answer_question('西藏的金融')
        check('空结果给出解释', '没有符合条件的记录' in res['answer'])
    finally:
        rag.is_ready = origin

    print('--- 6. Markdown 清理 ---')
    cleaned = rag._clean('**东华大学**\n\n## 标题\n```\n代码\n```\n\n\n\n结尾')
    check('去掉 ** 加粗', '**' not in cleaned, cleaned[:30])
    check('去掉 # 标题', '##' not in cleaned)
    check('去掉 ``` 代码块', '```' not in cleaned)
    check('压缩多余空行', '\n\n\n' not in cleaned)

    print('--- 7. 限额 ---')
    ratelimit._state.update({'date': None, 'total': 0, 'users': {}})
    allowed, msg = ratelimit.check_and_consume('测试用户')
    check('首次调用放行', allowed, msg)
    snap = ratelimit.snapshot('测试用户')
    check('用量记录为 1', snap['user_used'] == 1, snap['user_used'])
    ratelimit._state.update({'date': None, 'total': 0, 'users': {}})

    print('--- 8. 页面路由 ---')
    c = app.test_client()
    r = c.get('/ai')
    check('/ai 返回 200', r.status_code == 200, r.status_code)
    body = r.get_data(as_text=True)
    check('页面有输入框', 'name="question"' in body)
    check('页面有示例问题', 'example-chip' in body)
    check('导航含 AI 问答', 'AI 问答' in body)

    r = c.post('/ai/ask', data={'question': ''}, follow_redirects=False)
    check('空问题被拦下并重定向', r.status_code == 302, r.status_code)

    print('--- 9. 真实调用大模型（消耗少量额度）---')
    res = rag.answer_question('工学 2026 年国家线是多少')
    check('走的是 AI 模式', res['mode'] == 'ai', res['error'])
    check('返回了 token 用量', bool(res['usage'].get('total_tokens')))
    check('回答里有 264', '264' in res['answer'], res['answer'][:120])

print(f'\nfailed cases: {fail}   passed: {ok}')
sys.exit(1 if fail else 0)