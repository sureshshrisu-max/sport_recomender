"""Capture the score inputs available when feedback is submitted.

Revision ID: 0006
Revises: 0005
"""
import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("match_feedback", sa.Column("score_snapshot", sa.JSON(), nullable=True))


def downgrade():
    with op.batch_alter_table("match_feedback") as batch:
        batch.drop_column("score_snapshot")
