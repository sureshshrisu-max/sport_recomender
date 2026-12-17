"""Add watched and rating to feedback.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("match_feedback") as batch:
        batch.add_column(sa.Column("watched", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch.add_column(sa.Column("rating", sa.Integer(), nullable=True))
        batch.create_check_constraint("ck_feedback_rating", "rating IS NULL OR (rating >= 1 AND rating <= 5)")


def downgrade():
    with op.batch_alter_table("match_feedback") as batch:
        batch.drop_constraint("ck_feedback_rating", type_="check")
        batch.drop_column("rating")
        batch.drop_column("watched")
