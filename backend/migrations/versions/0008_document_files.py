"""Optional storage of document contents in the database, for hosts without lasting files.

Revision ID: 0008
Revises: 0007
"""
import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_files",
        sa.Column("stored_name", sa.String(64), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.ForeignKeyConstraint(["stored_name"], ["fdr_documents.stored_name"], ondelete="CASCADE",
                                deferrable=True, initially="DEFERRED",
                                name="fk_document_files_stored_name_fdr_documents"),
        sa.PrimaryKeyConstraint("stored_name", name="pk_document_files"))


def downgrade() -> None:
    op.drop_table("document_files")
