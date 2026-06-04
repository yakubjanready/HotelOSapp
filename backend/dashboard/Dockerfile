# dashboard — its own image (shared database).
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

COPY requirements-base.txt requirements-base.txt
COPY dashboard/requirements.txt dashboard/requirements.txt
RUN pip install --no-cache-dir -r dashboard/requirements.txt

# Shared library + this component.
COPY common/ common/
COPY domain/ domain/
COPY dashboard/ dashboard/
EXPOSE 8000
CMD ["python", "-m", "dashboard.dashboard_service"]
