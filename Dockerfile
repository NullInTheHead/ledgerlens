FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
WORKDIR /srv/app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -m -u 10001 reviewer && mkdir data && chown reviewer data
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY ledgerlens/ ledgerlens/
COPY docs/dev.json docs/test.json docs/
USER reviewer
RUN python -m ledgerlens.synthetic && python -m ledgerlens.web
EXPOSE 8764
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=4 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8764/health', timeout=3).read()"
CMD ["python", "-m", "uvicorn", "ledgerlens.web:app", "--host", "0.0.0.0", "--port", "8764"]
