# auth — its own image (shared database).
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements-base.txt requirements-base.txt
COPY auth/requirements.txt auth/requirements.txt
RUN pip install --no-cache-dir -r auth/requirements.txt

# Shared library + this component.
COPY common/ common/
COPY domain/ domain/
COPY auth/ auth/
EXPOSE 8001
CMD ["python", "-m", "auth.main"]
