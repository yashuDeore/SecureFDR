"""Renewals: interest rate, link to the replacing FDR, and no self-approval.

Revision ID: 0003
Revises: 0002
"""
import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fdr_renewals", sa.Column("new_interest_rate", sa.Numeric(5, 2), nullable=True))
    op.add_column("fdr_renewals", sa.Column("new_fdr_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_fdr_renewals_new_fdr_id_fdr_records"), "fdr_renewals", "fdr_records",
                          ["new_fdr_id"], ["id"])
    op.create_unique_constraint(op.f("uq_fdr_renewals_new_fdr_id"), "fdr_renewals", ["new_fdr_id"])
    op.create_check_constraint(op.f("ck_fdr_renewals_no_self_approval"), "fdr_renewals",
                               "decided_by IS NULL OR decided_by <> requested_by")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_fdr_renewals_no_self_approval"), "fdr_renewals", type_="check")
    op.drop_constraint(op.f("uq_fdr_renewals_new_fdr_id"), "fdr_renewals", type_="unique")
    op.drop_constraint(op.f("fk_fdr_renewals_new_fdr_id_fdr_records"), "fdr_renewals", type_="foreignkey")
    op.drop_column("fdr_renewals", "new_fdr_id")
    op.drop_column("fdr_renewals", "new_interest_rate")
