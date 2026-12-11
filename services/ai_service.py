# services/ai_service.py - AI 服务（FastAPI）
#
# 为什么要把 AI 部分单独拆成一个服务：
#   1. 主站 Flask 负责页面和数据库；AI 调用涉及外部网络、耗时长、还可能失败，
#      混在一起会让页面响应变慢，一挂全挂。
#   2. 拆开之后两边可以独立重启、独立扩缩容，也能单独给别人调接口。
#   3. 容器化时它们是两个镜像，一个崩了不影响另一个。
#
# 启动：python -m services.ai_service
# 接口：GET /health   POST /ask

import sys
from pathlib import Path

# 让这个文件能直接被 uvicorn 加载（把项目根目录加进搜索路径）
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi import FastAPI
from pydantic import BaseModel, Field

from flask import Flask

from config import (AI_ENABLED, AI_MODEL, DB_HOST, DB_NAME, DB_PASSWORD,
                    DB_PORT, DB_USER)
from models import db
from ai.rag import answer_question

app = FastAPI(
    title='考研院校 AI 问答服务',
    description='检索 MySQL 中的院校数据，调用大模型生成择校建议',
    version='1.0.0',
)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=300)


# ---------- 数据库上下文 ----------
# models.py 里的 db 需要绑定一个 Flask app 才能用 session 查库。
# 这里单独建一个"只为提供 app_context"的 Flask 实例，不对外暴露任何页面。
_inner = Flask('ai_service')
_inner.config['SQLALCHEMY_DATABASE_URI'] = (
    f'mysql+pymysql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}?charset=utf8mb4'
)
_inner.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(_inner)


@app.get('/health')
def health():
    """给主站和 Docker 健康检查用。"""
    return {
        'status': 'ok',
        'ai_enabled': AI_ENABLED,
        'model': AI_MODEL,
    }


@app.post('/ask')
def ask(req: AskRequest):
    """核心接口：收一个问题，返回检索结果 + 生成的回答。"""
    with _inner.app_context():
        result = answer_question(req.question.strip())
    result['via'] = 'ai-service'
    return result


if __name__ == '__main__':
    import uvicorn
    uvicorn.run(app, host='0.0.0.0', port=8000)