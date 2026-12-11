# Dockerfile - 一个镜像同时能跑 Flask 主站和 FastAPI AI 服务
# 用 build 参数或直接改 CMD 决定跑哪个

FROM python:3.12-slim

# 时区设成上海，容器里的时间戳才和本地对得上
ENV TZ=Asia/Shanghai \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# 先只拷依赖清单，装依赖这一步能被缓存，改代码不用重装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && rm -rf /root/.cache/pip

# 再拷代码
COPY . .

# 容器里不需要这些
RUN rm -rf .venv venv .git data/*.png data/*.zip 2>/dev/null || true

EXPOSE 5000 8000

# 默认跑 Flask 主站；AI 服务在 compose 里覆盖 command
CMD ["python", "-c", "from app import app; app.run(host='0.0.0.0', port=5000, debug=False, use_reloader=False)"]