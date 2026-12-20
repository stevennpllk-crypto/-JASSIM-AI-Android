FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    JASSIM_HOST=0.0.0.0 \
    JASSIM_PORT=8787

WORKDIR /app
COPY pyproject.toml README.md ./
COPY jassim_cloud ./jassim_cloud

RUN pip install --no-cache-dir .

RUN useradd --system --uid 10001 --create-home jassim
USER 10001:10001

EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/health', timeout=2)"
CMD ["python", "-m", "jassim_cloud"]
