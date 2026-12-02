"""Align account and deck fields with the documented schema."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def change_schema(upgrading):
    with op.batch_alter_table("users") as users:
        if upgrading:
            users.add_column(sa.Column("created_at", sa.DateTime(timezone=True),
                                       server_default=sa.func.now(), nullable=False))
            users.alter_column("email", existing_type=sa.String(320), type_=sa.String(254))
        else:
            users.drop_column("created_at")
            users.alter_column("email", existing_type=sa.String(254), type_=sa.String(320))
    with op.batch_alter_table("decks") as decks:
        if upgrading:
            decks.alter_column("name", existing_type=sa.String(255), type_=sa.String(100))
        else:
            decks.alter_column("name", existing_type=sa.String(100), type_=sa.String(255))


def migrate(upgrading):
    connection = op.get_bind()
    if connection.dialect.name != "sqlite":
        change_schema(upgrading)
        return
    # SQLite must rebuild both tables. Keep cascade deletion disabled during
    # the rebuild so existing sessions and deck contents survive.
    with op.get_context().autocommit_block():
        connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
        connection.exec_driver_sql("BEGIN")
        try:
            change_schema(upgrading)
            if connection.exec_driver_sql("PRAGMA foreign_key_check").first():
                raise RuntimeError("The audit schema migration would leave orphaned rows")
            connection.exec_driver_sql("COMMIT")
        except Exception:
            connection.exec_driver_sql("ROLLBACK")
            raise
        finally:
            connection.exec_driver_sql("PRAGMA foreign_keys=ON")


def upgrade():
    migrate(True)


def downgrade():
    migrate(False)
