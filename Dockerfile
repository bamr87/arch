# The image versions follow the fleet image registry (bamr87/bamr87
# _data/fleet.yml `images:`); `tools/dash docker` bumps them.
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/.npmrc ./
RUN npm install --no-audit --no-fund
COPY frontend ./
RUN npm run build


FROM python:3.14-slim AS build
ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_CACHE_DIR=1
RUN python -m venv /opt/venv
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /src
COPY backend/pyproject.toml backend/README.md ./
COPY backend/src ./src
RUN pip install .


FROM python:3.14-slim

LABEL org.opencontainers.image.title="arch" \
      org.opencontainers.image.description="Architecture studio: one typed model, extracted from code, drawn, checked, and generated back into code." \
      org.opencontainers.image.source="https://github.com/bamr87/arch" \
      org.opencontainers.image.licenses="MIT"

RUN useradd --system --uid 10001 --user-group --no-create-home --shell /usr/sbin/nologin arch \
    && mkdir -p /models \
    && chown arch:arch /models

COPY --from=build /opt/venv /opt/venv
COPY library /app/library
# The library links to the studio's own design, so every studio can show how it is built.
COPY models/arch.arch.yml /app/models/arch.arch.yml
COPY --from=web /web/dist /app/static

ARG ARCH_COMMIT=dev
ARG ARCH_BUILT_AT=
ENV PATH=/opt/venv/bin:$PATH \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    ARCH_MODELS_DIR=/models \
    ARCH_LIBRARY_DIR=/app/library \
    ARCH_STATIC_DIR=/app/static \
    ARCH_COMMIT=$ARCH_COMMIT \
    ARCH_BUILT_AT=$ARCH_BUILT_AT

USER arch
WORKDIR /models
EXPOSE 8121

HEALTHCHECK --interval=15s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8121/readyz', timeout=3)"]

# Inside the container it listens on every interface; docker-compose.yml
# publishes it on 127.0.0.1 only.
CMD ["archstudio", "serve", "--host", "0.0.0.0", "--port", "8121"]
