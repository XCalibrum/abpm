FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 10001 abpm && mkdir -p /data && chown -R abpm:abpm /data
COPY pyproject.toml ./
COPY app ./app
COPY modules ./modules
COPY alembic ./alembic
COPY alembic.ini ./
RUN pip install --upgrade pip && pip install .
USER abpm
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/api/health').status==200 else 1)"
# migracje przy starcie, potem serwer (ADR-001). W klastrze (ADR-005) migruje osobne zadanie `migrate`,
# a repliki api startują z ABPM_SKIP_MIGRATE=1.
CMD ["sh", "-c", "{ [ \"${ABPM_SKIP_MIGRATE:-0}\" = 1 ] || alembic upgrade head; } && uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips \"${FORWARDED_ALLOW_IPS:-127.0.0.1}\""]
