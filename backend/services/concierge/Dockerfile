# concierge service — its own image. Bundles the shared library and talks
# to the same PostgreSQL as every other service.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app

# Dependencies first (layer cache).
COPY requirements-base.txt requirements-base.txt
COPY services/concierge/requirements.txt services/concierge/requirements.txt
RUN pip install --no-cache-dir -r services/concierge/requirements.txt

# Shared library (ORM models + helpers; same DB for all services).
COPY common/ common/
COPY domain/ domain/
COPY auth/__init__.py auth/models.py auth/
COPY services/__init__.py services/

# This service's code.
COPY services/concierge/ services/concierge/
EXPOSE 9200
CMD ["python", "-m", "services.concierge"]
