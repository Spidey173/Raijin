from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from redis import Redis
from sqlalchemy import func, text
from sqlalchemy.exc import SQLAlchemyError

from app.routers import jobs_router, auth_router
from app.config import settings
from app.database import get_db
from app.models.job import Job
from app.models.summary import JobSummary
from app.observability import bind_request_context, configure_logging

configure_logging()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_security_settings()
    yield


app = FastAPI(
    title="Raijin — AI-Powered Transaction Processing Pipeline API",
    description="Raijin: Asynchronous CSV parser, transaction cleaner, anomaly detector, and multi-provider AI categorizer/summarizer.",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# Set up CORS securely
cors_origins = [orig.strip() for orig in settings.CORS_ORIGINS.split(",") if orig.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins if cors_origins else ["*"],
    allow_credentials=False if "*" in cors_origins else True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.middleware("http")(bind_request_context)

# Include routers
app.include_router(auth_router)
app.include_router(jobs_router)

@app.get("/health", status_code=status.HTTP_200_OK, tags=["Health"])
def health_check():
    """
    Health check endpoint for container environments and status monitors.
    """
    return {
        "status": "healthy",
        "service": "raijin-api"
    }


@app.get("/ready", status_code=status.HTTP_200_OK, tags=["Health"])
def readiness_check(db=Depends(get_db)):
    checks = {"database": "ok", "redis": "ok"}
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        checks["database"] = "error"

    redis_client = Redis.from_url(settings.REDIS_URL, socket_connect_timeout=1, socket_timeout=1)
    try:
        redis_client.ping()
    except Exception:
        checks["redis"] = "error"
    finally:
        redis_client.close()

    if "error" in checks.values():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "not_ready", "checks": checks},
        )
    return {"status": "ready", "checks": checks}


@app.get("/metrics", tags=["Observability"], include_in_schema=False)
def metrics(db=Depends(get_db)):
    registry = CollectorRegistry()
    jobs_by_status = Gauge(
        "raijin_jobs_by_status", "Current jobs grouped by status", ["status"], registry=registry
    )
    job_duration = Histogram(
        "raijin_job_duration_seconds",
        "Completed or failed job processing duration",
        registry=registry,
    )
    anomalies = Counter("raijin_anomalies_detected_total", "Anomalies stored by completed jobs", registry=registry)
    llm_latency = Histogram(
        "raijin_llm_call_latency_seconds", "LLM provider call latency", registry=registry
    )
    llm_failures = Counter("raijin_llm_failures_total", "LLM output or provider failures", registry=registry)

    for job_status, count in db.query(Job.status, func.count(Job.id)).group_by(Job.status).all():
        jobs_by_status.labels(status=job_status).set(count)

    job_measurements = db.query(Job.duration_seconds, Job.llm_call_latencies, Job.llm_failure_count).all()
    for duration_seconds, latencies, failure_count in job_measurements:
        if duration_seconds is not None:
            job_duration.observe(max(0.0, duration_seconds))
        for latency in latencies or []:
            llm_latency.observe(max(0.0, float(latency)))
        if failure_count:
            llm_failures.inc(failure_count)

    anomaly_count = db.query(func.coalesce(func.sum(JobSummary.anomaly_count), 0)).scalar() or 0
    if anomaly_count:
        anomalies.inc(anomaly_count)

    return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="0.0.0.0", port=8000, reload=True)
