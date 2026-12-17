"""Add storage for match scores.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("match_features") as batch:
        for name in ("stakes", "rivalry", "attacking", "closeness", "form", "quality", "underdog", "coolness", "entertainment", "story"):
            batch.add_column(sa.Column(name, sa.Float(), nullable=True))
        for name in ("used_default", "stake_details", "reasons"):
            batch.add_column(sa.Column(name, sa.JSON(), nullable=True))
        batch.add_column(sa.Column("weights_version", sa.String(40), nullable=True))
        batch.add_column(sa.Column("computed_at", sa.DateTime(timezone=True), nullable=True))
        batch.add_column(sa.Column("standings_snapshot_id", sa.Integer(), nullable=True))
        batch.create_foreign_key("fk_match_features_snapshot", "standings_snapshots", ["standings_snapshot_id"], ["id"])


def downgrade():
    with op.batch_alter_table("match_features") as batch:
        batch.drop_constraint("fk_match_features_snapshot", type_="foreignkey")
        for name in ("standings_snapshot_id", "computed_at", "weights_version", "reasons", "stake_details", "used_default", "story", "entertainment", "coolness", "underdog", "quality", "form", "closeness", "attacking", "rivalry", "stakes"):
            batch.drop_column(name)
