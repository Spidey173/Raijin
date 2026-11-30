"""store duplicate and anomaly rule metadata

Revision ID: 005_pipeline_quality_metadata
Revises: 004_add_users
Create Date: 2026-12-01

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "005_pipeline_quality_metadata"
down_revision: Union[str, None] = "004_add_users"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("anomaly_rule", sa.String(length=255), nullable=True))
    op.add_column("transactions", sa.Column("anomaly_score", sa.Float(), nullable=True))
    op.add_column(
        "transactions", sa.Column("possible_duplicate", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column(
        "job_summaries", sa.Column("dropped_duplicate_count", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "job_summaries", sa.Column("flagged_duplicate_count", sa.Integer(), server_default="0", nullable=False)
    )


def downgrade() -> None:
    op.drop_column("job_summaries", "flagged_duplicate_count")
    op.drop_column("job_summaries", "dropped_duplicate_count")
    op.drop_column("transactions", "possible_duplicate")
    op.drop_column("transactions", "anomaly_score")
    op.drop_column("transactions", "anomaly_rule")
