FROM python:3.12-slim AS builder

ENV VIRTUAL_ENV=/opt/venv
RUN python -m venv "$VIRTUAL_ENV"
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

RUN groupadd --system raijin \
    && useradd --system --gid raijin --home-dir /app --shell /usr/sbin/nologin raijin

WORKDIR /app
COPY --from=builder /opt/venv /opt/venv
COPY --chown=raijin:raijin app/ /app/app/
COPY --chown=raijin:raijin migrations/ /app/migrations/
COPY --chown=raijin:raijin alembic.ini /app/alembic.ini
RUN mkdir -p /app/uploads && chown -R raijin:raijin /app/uploads

USER raijin
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
