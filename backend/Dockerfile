FROM python:3.12-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 FASTEMBED_CACHE_PATH=/opt/fastembed

# dependencies first: editing code later won't reinstall packages (layer cache)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# bake the reranker weights into the image so containers start offline and reproducibly
RUN python -c "from app import rerank; rerank.warmup()"

RUN useradd --create-home appuser && mkdir -p data/uploads && chown -R appuser /app /opt/fastembed
USER appuser
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]