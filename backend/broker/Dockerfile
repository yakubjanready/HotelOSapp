# Custom message broker — pure standard library, no third-party deps.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
COPY common/ common/
COPY broker/ broker/
EXPOSE 9000
CMD ["python", "-m", "broker.broker"]
