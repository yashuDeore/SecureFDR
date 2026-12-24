"""Reviewer on each FDR and the simulated bank check.

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("fdr_records", sa.Column("reviewer_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(op.f("fk_fdr_records_reviewer_id_users"), "fdr_records", "users", ["reviewer_id"], ["id"])
    op.create_index(op.f("ix_fdr_records_reviewer_id"), "fdr_records", ["reviewer_id"])
    op.create_check_constraint(op.f("ck_fdr_records_review_has_reviewer"), "fdr_records",
                               "verification_status <> 'under_review' OR reviewer_id IS NOT NULL")
    op.create_table(
        "bank_checks",
        sa.Column("fdr_id", sa.Uuid(), nullable=False),
        sa.Column("submission_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("requested_by", sa.Uuid(), nullable=False),
        sa.Column("status", sa.Enum("pending", "answered", "cancelled", name="status", native_enum=False,
                                    create_constraint=True, length=32), nullable=False),
        sa.Column("result", sa.Enum("match", "mismatch", "not_found", name="result", native_enum=False,
                                    create_constraint=True, length=32), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("answered_by", sa.Uuid(), nullable=True),
        sa.Column("answered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("answered_by IS NULL OR answered_by <> requested_by",
                           name=op.f("ck_bank_checks_no_self_answer")),
        sa.CheckConstraint("status <> 'answered' OR "
                           "(result IS NOT NULL AND answered_by IS NOT NULL AND answered_at IS NOT NULL)",
                           name=op.f("ck_bank_checks_answer_recorded")),
        sa.ForeignKeyConstraint(["fdr_id"], ["fdr_records.id"], name=op.f("fk_bank_checks_fdr_id_fdr_records")),
        sa.ForeignKeyConstraint(["requested_by"], ["users.id"], name=op.f("fk_bank_checks_requested_by_users")),
        sa.ForeignKeyConstraint(["answered_by"], ["users.id"], name=op.f("fk_bank_checks_answered_by_users")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_bank_checks")),
    )
    op.create_index(op.f("ix_bank_checks_fdr_id"), "bank_checks", ["fdr_id"])
    op.create_index(op.f("ix_bank_checks_status"), "bank_checks", ["status"])
    op.create_index("uq_bank_checks_one_pending", "bank_checks", ["fdr_id"], unique=True,
                    postgresql_where=sa.text("status = 'pending'"))


def downgrade() -> None:
    op.drop_table("bank_checks")
    op.drop_constraint(op.f("ck_fdr_records_review_has_reviewer"), "fdr_records", type_="check")
    op.drop_index(op.f("ix_fdr_records_reviewer_id"), table_name="fdr_records")
    op.drop_constraint(op.f("fk_fdr_records_reviewer_id_users"), "fdr_records", type_="foreignkey")
    op.drop_column("fdr_records", "reviewer_id")
