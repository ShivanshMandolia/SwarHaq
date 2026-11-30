"""Store bounded conversation context and optional reported issue dates."""

from alembic import op
import sqlalchemy as sa

revision = "004b"
down_revision = "004"


def upgrade():
    op.add_column("conversations", sa.Column("voice_context", sa.JSON(none_as_null=True)))
    op.add_column("batches", sa.Column("issued_date", sa.Date()))


def downgrade():
    op.drop_column("batches", "issued_date")
    op.drop_column("conversations", "voice_context")
