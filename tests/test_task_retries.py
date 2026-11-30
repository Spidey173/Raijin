import os
from unittest.mock import patch
from uuid import UUID

from app import tasks
from app.config import settings
from app.models.job import Job
from app.models.summary import JobSummary
from app.models.transaction import Transaction
from app.tasks import process_csv_job


def make_job_with_source_file(db):
    job = Job(filename="transactions.csv", status="pending", owner_id="default-user")
    db.add(job)
    db.commit()
    with open("transactions.csv", "rb") as sample, open(
        f"{settings.UPLOAD_DIR}/{job.id}.csv", "wb"
    ) as destination:
        destination.write(sample.read())
    return job


def persisted_result_counts(db, job_id):
    job_uuid = UUID(str(job_id))
    return (
        db.query(Transaction).filter(Transaction.job_id == job_uuid).count(),
        db.query(JobSummary).filter(JobSummary.job_id == job_uuid).count(),
    )


def test_celery_task_redelivery_does_not_duplicate_rows(db):
    job = make_job_with_source_file(db)
    job_id = str(job.id)
    try:
        with patch("app.tasks.SessionLocal", lambda: db):
            first_result = process_csv_job.apply(args=(job_id,)).get()
            first_counts = persisted_result_counts(db, job_id)
            second_result = process_csv_job.apply(args=(job_id,)).get()
        assert "processed successfully" in first_result
        assert "already processed" in second_result
        assert first_counts == persisted_result_counts(db, job_id)
        assert first_counts == (db.query(Job).filter(Job.id == UUID(job_id)).one().row_count_clean, 1)
    finally:
        settings_path = f"{settings.UPLOAD_DIR}/{job_id}.csv"
        if os.path.exists(settings_path):
            os.remove(settings_path)


def test_mid_task_failure_then_retry_does_not_duplicate_rows(db, monkeypatch):
    job = make_job_with_source_file(db)
    job_id = str(job.id)
    failed_once = False
    original_detect_anomalies = tasks.detect_anomalies

    def fail_after_anomaly_detection_once(rows):
        nonlocal failed_once
        original_detect_anomalies(rows)
        if not failed_once:
            failed_once = True
            raise RuntimeError("simulated failure after anomaly detection")

    monkeypatch.setattr("app.tasks.detect_anomalies", fail_after_anomaly_detection_once)
    try:
        with patch("app.tasks.SessionLocal", lambda: db):
            failed_result = process_csv_job.apply(args=(job_id,)).get()
            assert "Job failed" in failed_result
            assert persisted_result_counts(db, job_id) == (0, 0)

            retry_result = process_csv_job.apply(args=(job_id,)).get()

        assert "processed successfully" in retry_result
        job_after_retry = db.query(Job).filter(Job.id == UUID(job_id)).one()
        assert persisted_result_counts(db, job_id) == (job_after_retry.row_count_clean, 1)
        assert job_after_retry.status == "completed"
    finally:
        settings_path = f"{settings.UPLOAD_DIR}/{job_id}.csv"
        if os.path.exists(settings_path):
            os.remove(settings_path)
