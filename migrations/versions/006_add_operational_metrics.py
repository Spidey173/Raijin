"""persist correlation and worker metric samples

Revision ID: 006_add_operational_metrics
Revises: 005_pipeline_quality_metadata
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "006_add_operational_metrics"
down_revision: Union[str, None] = "005_pipeline_quality_metadata"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("jobs", sa.Column("request_id", sa.String(length=128), nullable=True))
    op.add_column("jobs", sa.Column("duration_seconds", sa.Float(), nullable=True))
    op.add_column(
        "jobs", sa.Column("llm_call_latencies", sa.JSON(), server_default=sa.text("'[]'::json"), nullable=False)
    )
    op.add_column(
        "jobs", sa.Column("llm_failure_count", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("jobs", "llm_failure_count")
    op.drop_column("jobs", "llm_call_latencies")
    op.drop_column("jobs", "duration_seconds")
    op.drop_column("jobs", "request_id")
