# syntax=docker/dockerfile:1
FROM python:3.15-slim-bookworm AS build
ENV VIRTUAL_ENV=/opt/venv
RUN python -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"
WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --require-hashes -r requirements.txt

FROM python:3.15-slim-bookworm
ENV VIRTUAL_ENV=/opt/venv PATH=/opt/venv/bin:$PATH PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/backend:/app
RUN groupadd --gid 10001 nile && useradd --uid 10001 --gid 10001 --no-create-home nile
WORKDIR /app
COPY --from=build /opt/venv /opt/venv
COPY --chown=nile:nile backend ./backend
COPY --chown=nile:nile frontend ./frontend
COPY --chown=nile:nile admin ./admin
COPY --chown=nile:nile tests ./tests
COPY --chown=nile:nile docker ./docker
COPY --chown=nile:nile scripts/prod_check.py ./scripts/prod_check.py
RUN install -d -o nile -g nile /app/media /app/staticfiles
USER nile
EXPOSE 8000
CMD ["gunicorn", "--chdir", "/app/backend", "--bind", "0.0.0.0:8000", "--worker-class", "gthread", "--workers", "2", "--threads", "4", "--timeout", "30", "--error-logfile", "-", "config.wsgi:application"]
