"""Password reset links and system settings.

Revision ID: 0005
Revises: 0004
"""
import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

LIMITS = {"login_max_failures": (3, 10), "login_lock_minutes": (5, 1440), "session_hours": (1, 24),
          "review_reminder_days": (1, 30)}


def upgrade() -> None:
    op.create_table(
        "password_resets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_password_resets_user_id_users"),
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_password_resets")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_password_resets_token_hash")))
    op.create_table(
        "system_settings",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        *(sa.Column(name, sa.Integer(), nullable=False) for name in LIMITS),
        sa.CheckConstraint("id = 1", name=op.f("ck_system_settings_single_row")),
        *(sa.CheckConstraint(f"{name} BETWEEN {low} AND {high}", name=op.f(f"ck_system_settings_{name}"))
          for name, (low, high) in LIMITS.items()),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_system_settings")))
    op.execute("INSERT INTO system_settings VALUES (1, 5, 15, 12, 3)")


def downgrade() -> None:
    op.drop_table("system_settings")
    op.drop_table("password_resets")
