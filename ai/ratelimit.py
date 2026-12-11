# ai/ratelimit.py - 调用限额
# 目的：万一 API Key 泄露，或者有人在页面上疯狂点击，也不至于把额度刷光。
# 计数放内存里，进程重启就清零——课程项目够用，不需要引 Redis。

import datetime
import threading

from config import AI_MAX_PER_USER_DAY, AI_MAX_TOTAL_DAY

_lock = threading.Lock()

_state = {
    'date': None,
    'total': 0,
    'users': {},   # {用户名: 次数}
}


def _reset_if_new_day(today):
    if _state['date'] != today:
        _state['date'] = today
        _state['total'] = 0
        _state['users'] = {}


def check_and_consume(user):
    """检查额度并记一次调用。返回 (是否放行, 提示语)。"""
    today = datetime.date.today().isoformat()
    with _lock:
        _reset_if_new_day(today)

        if _state['total'] >= AI_MAX_TOTAL_DAY:
            return False, '今日全站 AI 调用额度（%d 次）已用完，明天再来。' % AI_MAX_TOTAL_DAY

        used = _state['users'].get(user, 0)
        if used >= AI_MAX_PER_USER_DAY:
            return False, '你今天已经问了 %d 次了，先消化一下前面的结果吧。' % AI_MAX_PER_USER_DAY

        _state['total'] += 1
        _state['users'][user] = used + 1
        return True, ''


def snapshot(user=None):
    """给页面显示的用量信息。"""
    today = datetime.date.today().isoformat()
    with _lock:
        _reset_if_new_day(today)
        return {
            'total_used': _state['total'],
            'total_limit': AI_MAX_TOTAL_DAY,
            'user_used': _state['users'].get(user, 0) if user else 0,
            'user_limit': AI_MAX_PER_USER_DAY,
        }