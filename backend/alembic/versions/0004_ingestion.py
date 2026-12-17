"""Add provider identifiers, standings fields, and raw response cache.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    for table in ("competitions", "teams", "matches"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("provider_id", sa.Integer(), nullable=True))
            batch.create_unique_constraint(f"uq_{table}_provider_id", ["provider_id"])
    with op.batch_alter_table("matches") as batch:
        batch.add_column(sa.Column("status", sa.String(40), nullable=True))
        batch.add_column(sa.Column("home_goals", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("away_goals", sa.Integer(), nullable=True))
    for name in ("played", "points", "goals_for", "goals_against"):
        op.add_column("standings_snapshots", sa.Column(name, sa.Integer(), nullable=True))
    op.create_table("raw_response_cache", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("competition_code", sa.String(32), nullable=False), sa.Column("resource", sa.String(32), nullable=False), sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False), sa.Column("payload", sa.JSON(), nullable=False))


def downgrade():
    op.drop_table("raw_response_cache")
    with op.batch_alter_table("standings_snapshots") as batch:
        for name in ("goals_against", "goals_for", "points", "played"):
            batch.drop_column(name)
    with op.batch_alter_table("matches") as batch:
        for name in ("away_goals", "home_goals", "status"):
            batch.drop_column(name)
    for table in ("matches", "teams", "competitions"):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"uq_{table}_provider_id", type_="unique")
            batch.drop_column("provider_id")
