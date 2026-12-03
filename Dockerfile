FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000
COPY requirements.txt requirements-base.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd -m appuser
COPY . .
RUN mkdir -p data && chown -R appuser:appuser /app
USER appuser
EXPOSE 8000
CMD ["sh","-c","uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
