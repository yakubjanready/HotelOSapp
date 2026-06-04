# gateway — its own image (shared database).
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements-base.txt requirements-base.txt
COPY gateway/requirements.txt gateway/requirements.txt
RUN pip install --no-cache-dir -r gateway/requirements.txt

# Shared library + this component.
COPY common/ common/
COPY domain/ domain/
COPY gateway/ gateway/
EXPOSE 8080
CMD ["python", "-m", "gateway.main"]
