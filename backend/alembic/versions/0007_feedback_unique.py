"""One feedback row per user and match.

Revision ID: 0007
Revises: 0006
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    # Keep only the latest row where duplicates already exist.
    op.execute("DELETE FROM match_feedback WHERE id NOT IN (SELECT MAX(id) FROM match_feedback GROUP BY user_id, match_id)")
    with op.batch_alter_table("match_feedback") as batch:
        batch.create_unique_constraint("uq_feedback_user_match", ["user_id", "match_id"])


def downgrade():
    with op.batch_alter_table("match_feedback") as batch:
        batch.drop_constraint("uq_feedback_user_match", type_="unique")
