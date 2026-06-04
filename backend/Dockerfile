# HotelOS — full backend image used for migrations/seeding and local all-in-one
# runs. Each domain service now ships its OWN slim image (see
# services/<name>/Dockerfile, auth/, gateway/, dashboard/, broker/); this image
# is the one that has alembic + every model + the seeders, so docker-compose
# uses it for the one-shot "seeder" container. It is also handy for `python
# run_all.py`, which boots the whole stack as local processes for development.
FROM python:3.11-slim

# Unbuffered stdout/stderr for clean container logs; no .pyc clutter.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Install dependencies first so this layer is cached across source changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy the application source.
COPY . .

# Ports exposed when this image runs the whole stack locally via run_all.py.
EXPOSE 8000 9000 9001 9002 9003 9006

# Default: boot the whole stack as local processes. docker-compose overrides
# this for the seeder (migrate + seed, then exit).
CMD ["python", "run_all.py"]
