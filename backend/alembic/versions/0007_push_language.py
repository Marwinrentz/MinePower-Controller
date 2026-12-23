"""Push-Mitteilungen in der Sprache des Geräts."""
import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {c["name"] for c in sa.inspect(op.get_bind()).get_columns("push_subscriptions")}
    if "lang" not in columns:
        op.add_column("push_subscriptions", sa.Column("lang", sa.String(5), nullable=False, server_default="de"))


def downgrade() -> None:
    op.drop_column("push_subscriptions", "lang")
