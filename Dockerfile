# syntax=docker/dockerfile:1
ARG PYTHON_IMAGE=python:3.11-slim-bookworm
ARG NODE_IMAGE=node:24-bookworm-slim
FROM ${NODE_IMAGE} AS source
ARG UPSTREAM_REF=e75dbf259525a1afbcc7da74114b22d23080767e
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates && rm -rf /var/lib/apt/lists/*
RUN echo "$UPSTREAM_REF" | grep -Eq '^[0-9a-f]{40}$' \
 && git init /src && cd /src \
 && git remote add origin https://github.com/modelscope/evalscope.git \
 && git fetch --depth 1 origin "$UPSTREAM_REF" && git checkout --detach FETCH_HEAD \
 && test "$(git rev-parse HEAD)" = "$UPSTREAM_REF" && rm -rf .git
WORKDIR /src/evalscope/web
ENV PUPPETEER_SKIP_DOWNLOAD=true
RUN npm ci --no-audit --no-fund && npm run build && rm -rf node_modules

FROM ${PYTHON_IMAGE} AS builder
RUN apt-get update && apt-get install -y --no-install-recommends build-essential git && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PIP_NO_CACHE_DIR=1
COPY --from=source /src /opt/app
WORKDIR /opt/app
RUN pip install --upgrade pip setuptools wheel \
 && pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip freeze | grep '^torch==' > /tmp/cpu-constraints.txt \
 && pip install -c /tmp/cpu-constraints.txt '.[service,perf]' gunicorn \
 && pip check \
 && pip freeze > /opt/dependencies.txt

FROM ${PYTHON_IMAGE} AS runtime
ARG UPSTREAM_REF=e75dbf259525a1afbcc7da74114b22d23080767e
LABEL org.opencontainers.image.source="https://github.com/MrTCardiffUK/evalscope-docker" \
      org.opencontainers.image.title="evalscope CPU packaging" \
      io.github.upstream.repository="modelscope/evalscope" \
      io.github.upstream.revision="$UPSTREAM_REF"
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates tini libgomp1 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --gid 10001 app && useradd --uid 10001 --gid app --create-home app \
 && mkdir -p /data && chown app:app /data
COPY --from=builder /opt/venv /opt/venv
COPY --from=builder /opt/dependencies.txt /opt/dependencies.txt
ENV EVALSCOPE_OUTPUT_DIR=/data/outputs
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HOME=/data XDG_CACHE_HOME=/data/cache HF_HOME=/data/cache/huggingface \
    MODELSCOPE_CACHE=/data/cache/modelscope CUDA_VISIBLE_DEVICES=""
COPY container/healthcheck.py /usr/local/bin/healthcheck.py
WORKDIR /data
USER 10001:10001
EXPOSE 9005
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 CMD ["python", "/usr/local/bin/healthcheck.py"]
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["gunicorn", "--bind", "0.0.0.0:9005", "--workers", "1", "--threads", "8", "--timeout", "300", "evalscope.service:create_app(outputs='/data/outputs')"]
