FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-web.txt ./
RUN pip install --no-cache-dir -r requirements-web.txt && useradd --system --uid 10019 --no-create-home --shell /usr/sbin/nologin economy19
COPY economy ./economy
COPY data ./data
USER 10019:10019
CMD ["python","-m","uvicorn","economy.server18:factory","--factory","--host","0.0.0.0","--port","8796","--no-proxy-headers","--no-access-log","--workers","1"]
