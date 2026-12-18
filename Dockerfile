# Version en ligne : interface compilée + serveur FastAPI (lecture par l'API Claude).
FROM node:22-slim AS interface
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
RUN pip install --no-cache-dir "uv>=0.9,<1"
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 FICHES_AUTHENTIFICATION=1
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src/ src/
COPY gabarits/ gabarits/
COPY schemas/ schemas/
COPY config.yaml ./
RUN uv sync --frozen --no-dev
COPY --from=interface /app/frontend/dist frontend/dist
# data/ (base, PDF importés, images) : volume persistant, jamais dans l'image.
VOLUME /app/data
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "fiches", "serveur", "--hote", "0.0.0.0", "--port", "8000"]
