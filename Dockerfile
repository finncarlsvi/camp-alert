FROM python:3.12-slim

WORKDIR /app

COPY pyproject.toml README.md ./
RUN pip install --no-cache-dir beautifulsoup4 "httpx[socks]" pydantic python-dotenv tenacity twilio

COPY src/ src/
COPY config/ config/

VOLUME /app/data

ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app/src

CMD ["python", "-m", "app.run", "--config", "/app/config/config.json"]
