# ai/llm.py - 大模型调用封装
# 直接用 requests 调 DeepSeek 的 OpenAI 兼容接口，不额外装 SDK，
# 这样换任何一家国产模型（智谱、通义、硅基流动）只改 .env 里的 base_url 和 model。

import requests

from config import AI_API_KEY, AI_BASE_URL, AI_MODEL


class LLMError(Exception):
    """调用大模型失败（网络、额度、返回格式等），由上层决定降级。"""


def is_ready():
    """是否配置了 API Key。没配就说明只能走本地检索模式。"""
    return bool(AI_API_KEY)


def chat(messages, temperature=0.3, max_tokens=900, timeout=60):
    """发一轮对话请求。

    messages: [{'role': 'system'|'user'|'assistant', 'content': '...'}, ...]
    返回 (回答文本, 用量字典)
    """
    if not is_ready():
        raise LLMError('未配置 API Key')

    url = AI_BASE_URL + '/chat/completions'
    payload = {
        'model': AI_MODEL,
        'messages': messages,
        'temperature': temperature,
        'max_tokens': max_tokens,
        'stream': False,
    }
    headers = {
        'Authorization': 'Bearer ' + AI_API_KEY,
        'Content-Type': 'application/json',
    }

    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    except requests.RequestException as exc:
        raise LLMError('网络请求失败：%s' % exc) from exc

    if resp.status_code != 200:
        # 常见：401 密钥错误 / 402 余额不足 / 429 限流
        raise LLMError('接口返回 %s：%s' % (resp.status_code, resp.text[:200]))

    try:
        data = resp.json()
        content = data['choices'][0]['message']['content'].strip()
    except (KeyError, IndexError, ValueError) as exc:
        raise LLMError('返回格式异常') from exc

    return content, data.get('usage') or {}