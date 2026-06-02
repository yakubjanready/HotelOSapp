# HotelOS — one image shared by every component (broker + services + dashboard).
# docker-compose runs a different command per container from this same image.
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

# Ports: dashboard (8000), broker (9000) and the four services (9001-9006).
EXPOSE 8000 9000 9001 9002 9003 9006

# Default: run the whole stack in a single container. docker-compose overrides
# this with a per-service command (e.g. "python -m services.reception").
CMD ["python", "run_all.py"]
