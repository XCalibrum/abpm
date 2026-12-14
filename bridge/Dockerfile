FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
RUN useradd --create-home --uid 10001 abpm
COPY pyproject.toml ./
COPY abpm_bridge ./abpm_bridge
RUN pip install --upgrade pip && pip install .
USER abpm
ENV ABPM_BRIDGE_HOST=0.0.0.0 ABPM_BRIDGE_PORT=8080
EXPOSE 8080
HEALTHCHECK --interval=15s --timeout=3s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8080/health').status==200 else 1)"
CMD ["python", "-m", "abpm_bridge"]
