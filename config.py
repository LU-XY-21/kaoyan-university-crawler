# config.py - 配置读取
# 所有敏感信息（数据库密码、API Key）都放在项目根目录的 .env 里，
# 这个文件只负责读出来。.env 已被 .gitignore 排除，不会被提交。

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def load_env(filename='.env'):
    """读取 .env 到环境变量。已有同名变量时不覆盖（方便临时用命令行覆盖）。"""
    path = BASE_DIR / filename
    if not path.exists():
        return
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


load_env()

# ========== 数据库 ==========
DB_USER = os.getenv('DB_USER', 'root')
DB_PASSWORD = os.getenv('DB_PASSWORD', '')
DB_HOST = os.getenv('DB_HOST', 'localhost')
DB_PORT = int(os.getenv('DB_PORT', '3306'))
DB_NAME = os.getenv('DB_NAME', 'kaoyan_db')

# ========== 大模型（DeepSeek，OpenAI 兼容接口） ==========
AI_API_KEY = os.getenv('DEEPSEEK_API_KEY', '').strip()
AI_BASE_URL = os.getenv('AI_BASE_URL', 'https://api.deepseek.com').rstrip('/')
AI_MODEL = os.getenv('AI_MODEL', 'deepseek-chat')

# 没配 key 时自动降级到本地检索模式，页面照样能用
AI_ENABLED = bool(AI_API_KEY)

# ========== AI 调用限额（防止 key 被刷） ==========
AI_MAX_PER_USER_DAY = int(os.getenv('AI_MAX_PER_USER_DAY', '30'))
AI_MAX_TOTAL_DAY = int(os.getenv('AI_MAX_TOTAL_DAY', '300'))

# ========== AI 服务地址 ==========
# 本地开发：独立进程跑在 8000 端口
# Docker 环境：compose 里会把它覆盖成 http://ai-service:8000
AI_SERVICE_URL = os.getenv('AI_SERVICE_URL', 'http://127.0.0.1:8000').rstrip('/')