"""Track versioned return and payment proposals alongside the immutable ledger."""

from alembic import op
import sqlalchemy as sa

revision = "003"
down_revision = "002b"


def upgrade():
    op.create_table(
        "settlement_proposals",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("batch_id", sa.String(32), sa.ForeignKey("batches.id"), nullable=False, index=True),
        sa.Column("proposer_id", sa.String(36), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("kind", sa.String(12), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("snapshot_hash", sa.String(64), nullable=False),
        sa.Column("batch_version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('return','payment')"),
        sa.CheckConstraint("status IN ('pending','confirmed','declined')"),
    )


def downgrade():
    op.drop_table("settlement_proposals")
