"""Keep the pending batch review in the actor's conversation."""

from alembic import op
import sqlalchemy as sa

revision = "002b"
down_revision = "002"


def upgrade():
    op.add_column("conversations", sa.Column("batch_review", sa.JSON(), nullable=True))


def downgrade():
    op.drop_column("conversations", "batch_review")
