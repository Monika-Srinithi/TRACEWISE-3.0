FROM python:3.11-slim

WORKDIR /app

RUN pip install --no-cache-dir \
    fastapi uvicorn httpx sqlalchemy psycopg2-binary redis pydantic opentelemetry-api

COPY logistics_platform /app/logistics_platform

ENV PYTHONPATH=/app
