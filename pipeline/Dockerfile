FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install deps first for layer caching
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install -e .

# App code
COPY . .
RUN pip install -e .

EXPOSE 8000

CMD ["uvicorn", "newsagent.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
