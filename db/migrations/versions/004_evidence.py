"""Add private handover evidence and dispute-review snapshots."""

from alembic import op
import sqlalchemy as sa

revision = "004"
down_revision = "003"


def upgrade():
    op.create_table(
        "evidence",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "batch_id",
            sa.String(32),
            sa.ForeignKey("batches.id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "uploader_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("piece_no", sa.Integer(), nullable=True),
        sa.Column("condition", sa.String(16), nullable=False),
        sa.Column("notes", sa.String(1000), nullable=False),
        sa.Column("photo_sha256", sa.String(64), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("labelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("visibility", sa.String(16), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("visibility IN ('private','shared','acknowledged')"),
    )
    op.create_table(
        "dispute_reviews",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column(
            "batch_id",
            sa.String(32),
            sa.ForeignKey("batches.id"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "worker_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("snapshot_hash", sa.String(64), nullable=False),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("batch_id", "snapshot_hash"),
    )


def downgrade():
    op.drop_table("dispute_reviews")
    op.drop_table("evidence")
