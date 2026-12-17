"""Initial schema.

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    relation_type = sa.Enum("main", "secondary", "discovering", "admired", "rival", "storyline", name="relation_type")
    op.create_table("competitions", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(255), nullable=False))
    op.create_table("teams", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("name", sa.String(255), nullable=False))
    op.create_table("users", sa.Column("id", sa.Integer(), primary_key=True))
    op.create_table("matches", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("competition_id", sa.Integer(), sa.ForeignKey("competitions.id"), nullable=False), sa.Column("home_team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False), sa.Column("away_team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False), sa.Column("kickoff_at", sa.DateTime(timezone=True), nullable=False))
    op.create_table("standings_snapshots", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("competition_id", sa.Integer(), sa.ForeignKey("competitions.id"), nullable=False), sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False), sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False), sa.Column("position", sa.Integer(), nullable=False))
    op.create_table("user_club_relations", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False), sa.Column("team_id", sa.Integer(), sa.ForeignKey("teams.id"), nullable=False), sa.Column("relation_type", relation_type, nullable=False), sa.UniqueConstraint("user_id", "team_id", "relation_type"))
    op.create_table("match_features", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id"), nullable=False, unique=True))
    op.create_table("match_feedback", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("match_id", sa.Integer(), sa.ForeignKey("matches.id"), nullable=False), sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False))


def downgrade():
    for table in ("match_feedback", "match_features", "user_club_relations", "standings_snapshots", "matches", "users", "teams", "competitions"):
        op.drop_table(table)
    sa.Enum(name="relation_type").drop(op.get_bind(), checkfirst=True)
