FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 MODEL_CACHE_DIR=/models REPOS_DIR=/repos

# git: the worker clones repositories
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*

# dependencies first: editing code later won't reinstall packages (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# The volumes mounted here inherit this ownership, so the non-root user can write to them.
RUN useradd --create-home appuser && mkdir -p /models /repos && chown appuser /models /repos

COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app

USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
