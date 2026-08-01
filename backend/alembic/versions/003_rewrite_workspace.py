"""Rewrite workspace + resume versions

Revision ID: 003_rewrite_workspace
Revises: 002_jobs
Create Date: 2026-07-25
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003_rewrite_workspace"
down_revision: Union[str, None] = "002_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("rewrite_requests", sa.Column("section_key", sa.String(length=255), nullable=True))
    op.add_column("rewrite_requests", sa.Column("label", sa.String(length=255), nullable=True))
    op.add_column(
        "rewrite_requests",
        sa.Column("status", sa.String(length=32), server_default="proposed", nullable=False),
    )
    op.add_column("rewrite_requests", sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "resume_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("resume_id", sa.Uuid(), nullable=False),
        sa.Column("analysis_run_id", sa.Uuid(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=128), nullable=False),
        sa.Column("structured_data", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["analysis_run_id"], ["analysis_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["resume_id"], ["resumes.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("resume_versions")
    op.drop_column("rewrite_requests", "decided_at")
    op.drop_column("rewrite_requests", "status")
    op.drop_column("rewrite_requests", "label")
    op.drop_column("rewrite_requests", "section_key")
