FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package*.json ./
RUN npm ci
COPY ui ./
RUN npm run build

FROM python:3.13-slim
WORKDIR /app
ENV STREAMCO_ROOT=/app PYTHONUNBUFFERED=1
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir .
COPY knowledge ./knowledge
COPY --from=ui /ui/dist ./ui/dist
RUN useradd --create-home app
USER app
EXPOSE 8000
CMD ["streamco", "serve", "--host", "0.0.0.0"]
