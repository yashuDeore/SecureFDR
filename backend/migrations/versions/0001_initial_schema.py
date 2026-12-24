"""initial schema"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# Literal copies: a migration must not change when application code does.
PERMISSIONS = [
    "institution:read_own",
    "institution:update_own",
    "institution:read_all",
    "institution:manage",
    "fdr:create",
    "fdr:read_own",
    "fdr:read_all",
    "fdr:verify",
    "renewal:request",
    "renewal:decide",
    "release:request",
    "release:decide",
    "bank:simulate_check",
    "user:manage",
    "role:assign",
    "settings:manage",
    "report:read_all",
    "audit:read",
    "security:read",
]
ROLES = {
    "institution_admin": ("Institution Administrator", [
        "institution:read_own",
        "institution:update_own",
        "fdr:create",
        "fdr:read_own",
        "renewal:request",
        "release:request",
    ]),
    "verification_officer": ("AICTE Verification Officer", [
        "institution:read_all",
        "fdr:read_all",
        "fdr:verify",
        "renewal:decide",
        "release:decide",
        "report:read_all",
    ]),
    "super_admin": ("Super Administrator", [
        "institution:read_all",
        "institution:manage",
        "fdr:read_all",
        "user:manage",
        "role:assign",
        "settings:manage",
        "report:read_all",
        "audit:read",
        "security:read",
    ]),
    "bank_verifier": ("Bank Verification (Simulated)", [
        "bank:simulate_check",
    ]),
}

APPEND_ONLY = """
CREATE FUNCTION reject_audit_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE = 'insufficient_privilege';
END $$
"""


def upgrade() -> None:
    op.create_table('audit_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('actor_id', sa.Uuid(), nullable=True),
    sa.Column('actor_role', sa.String(length=32), nullable=True),
    sa.Column('action', sa.String(length=64), nullable=False),
    sa.Column('outcome', sa.Enum('success', 'failure', 'denied', name='outcome', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('target_type', sa.String(length=32), nullable=True),
    sa.Column('target_id', sa.String(length=64), nullable=True),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('request_id', sa.String(length=36), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('prev_hash', sa.String(length=64), nullable=False),
    sa.Column('entry_hash', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_audit_logs')),
    sa.UniqueConstraint('entry_hash', name=op.f('uq_audit_logs_entry_hash')),
    sa.UniqueConstraint('prev_hash', name=op.f('uq_audit_logs_prev_hash'))
    )
    op.create_index(op.f('ix_audit_logs_action'), 'audit_logs', ['action'], unique=False)
    op.create_index(op.f('ix_audit_logs_actor_id'), 'audit_logs', ['actor_id'], unique=False)
    op.create_index(op.f('ix_audit_logs_created_at'), 'audit_logs', ['created_at'], unique=False)
    op.create_index(op.f('ix_audit_logs_target_id'), 'audit_logs', ['target_id'], unique=False)
    op.create_table('institutions',
    sa.Column('name', sa.String(length=200), nullable=False),
    sa.Column('aicte_code', sa.String(length=32), nullable=False),
    sa.Column('state', sa.String(length=64), nullable=False),
    sa.Column('city', sa.String(length=64), nullable=False),
    sa.Column('address', sa.String(length=500), nullable=True),
    sa.Column('contact_email', sa.String(length=254), nullable=False),
    sa.Column('contact_phone', sa.String(length=20), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_institutions')),
    sa.UniqueConstraint('aicte_code', name=op.f('uq_institutions_aicte_code'))
    )
    op.create_index(op.f('ix_institutions_state'), 'institutions', ['state'], unique=False)
    op.create_table('permissions',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('code', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_permissions')),
    sa.UniqueConstraint('code', name=op.f('uq_permissions_code'))
    )
    op.create_table('roles',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.String(length=32), nullable=False),
    sa.Column('label', sa.String(length=64), nullable=False),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_roles')),
    sa.UniqueConstraint('name', name=op.f('uq_roles_name'))
    )
    op.create_table('role_permissions',
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('permission_id', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['permission_id'], ['permissions.id'], name=op.f('fk_role_permissions_permission_id_permissions'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_role_permissions_role_id_roles'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('role_id', 'permission_id', name=op.f('pk_role_permissions'))
    )
    op.create_table('users',
    sa.Column('email', sa.String(length=254), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('must_change_password', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('failed_logins', sa.Integer(), server_default='0', nullable=False),
    sa.Column('locked_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('email = lower(email)', name=op.f('ck_users_email_lowercase')),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], name=op.f('fk_users_role_id_roles')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_users')),
    sa.UniqueConstraint('email', name=op.f('uq_users_email'))
    )
    op.create_index(op.f('ix_users_role_id'), 'users', ['role_id'], unique=False)
    op.create_table('fdr_records',
    sa.Column('serial', sa.Integer(), sa.Identity(always=True), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.Column('created_by', sa.Uuid(), nullable=False),
    sa.Column('bank_name', sa.String(length=120), nullable=False),
    sa.Column('branch', sa.String(length=120), nullable=False),
    sa.Column('reference_number', sa.String(length=64), nullable=False),
    sa.Column('amount', sa.Numeric(precision=15, scale=2), nullable=False),
    sa.Column('issue_date', sa.Date(), nullable=False),
    sa.Column('maturity_date', sa.Date(), nullable=False),
    sa.Column('interest_rate', sa.Numeric(precision=5, scale=2), nullable=True),
    sa.Column('verification_status', sa.Enum('draft', 'submitted', 'pending_verification', 'under_review', 'verified', 'rejected', name='verification_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('admin_status', sa.Enum('active', 'expiring_soon', 'matured', 'renewal_pending', 'renewed', 'release_requested', 'released', 'closed', name='admin_status', native_enum=False, create_constraint=True, length=32), nullable=True),
    sa.Column('submitted_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("admin_status IS NULL OR verification_status = 'verified'", name=op.f('ck_fdr_records_admin_requires_verified')),
    sa.CheckConstraint("verification_status = 'draft' OR submitted_at IS NOT NULL", name=op.f('ck_fdr_records_submitted_has_date')),
    sa.CheckConstraint('amount > 0', name=op.f('ck_fdr_records_amount_positive')),
    sa.CheckConstraint('interest_rate IS NULL OR interest_rate BETWEEN 0 AND 100', name=op.f('ck_fdr_records_interest_range')),
    sa.CheckConstraint('maturity_date > issue_date', name=op.f('ck_fdr_records_maturity_after_issue')),
    sa.ForeignKeyConstraint(['created_by'], ['users.id'], name=op.f('fk_fdr_records_created_by_users')),
    sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], name=op.f('fk_fdr_records_institution_id_institutions')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fdr_records')),
    sa.UniqueConstraint('institution_id', 'bank_name', 'reference_number', name=op.f('uq_fdr_records_institution_id_bank_name_reference_number')),
    sa.UniqueConstraint('serial', name=op.f('uq_fdr_records_serial'))
    )
    op.create_index(op.f('ix_fdr_records_admin_status'), 'fdr_records', ['admin_status'], unique=False)
    op.create_index('ix_fdr_records_institution_status', 'fdr_records', ['institution_id', 'verification_status'], unique=False)
    op.create_index(op.f('ix_fdr_records_maturity_date'), 'fdr_records', ['maturity_date'], unique=False)
    op.create_index(op.f('ix_fdr_records_reference_number'), 'fdr_records', ['reference_number'], unique=False)
    op.create_index(op.f('ix_fdr_records_verification_status'), 'fdr_records', ['verification_status'], unique=False)
    op.create_table('institution_users',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('institution_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['institution_id'], ['institutions.id'], name=op.f('fk_institution_users_institution_id_institutions')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_institution_users_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('user_id', name=op.f('pk_institution_users'))
    )
    op.create_index(op.f('ix_institution_users_institution_id'), 'institution_users', ['institution_id'], unique=False)
    op.create_table('refresh_tokens',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('family_id', sa.Uuid(), nullable=False),
    sa.Column('token_hash', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('revoke_reason', sa.String(length=32), nullable=True),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_refresh_tokens_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_refresh_tokens')),
    sa.UniqueConstraint('token_hash', name=op.f('uq_refresh_tokens_token_hash'))
    )
    op.create_index(op.f('ix_refresh_tokens_expires_at'), 'refresh_tokens', ['expires_at'], unique=False)
    op.create_index(op.f('ix_refresh_tokens_family_id'), 'refresh_tokens', ['family_id'], unique=False)
    op.create_index(op.f('ix_refresh_tokens_user_id'), 'refresh_tokens', ['user_id'], unique=False)
    op.create_table('security_events',
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('event_type', sa.String(length=64), nullable=False),
    sa.Column('category', sa.Enum('authentication', 'authorization', 'session', 'rate_limit', 'document', 'privileged', name='category', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('severity', sa.Enum('low', 'medium', 'high', 'critical', name='severity', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=True),
    sa.Column('ip', sa.String(length=64), nullable=True),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('request_line', sa.String(length=300), nullable=True),
    sa.Column('request_id', sa.String(length=36), nullable=True),
    sa.Column('detail', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_security_events_user_id_users'), ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_security_events'))
    )
    op.create_index(op.f('ix_security_events_category'), 'security_events', ['category'], unique=False)
    op.create_index(op.f('ix_security_events_created_at'), 'security_events', ['created_at'], unique=False)
    op.create_index(op.f('ix_security_events_event_type'), 'security_events', ['event_type'], unique=False)
    op.create_index(op.f('ix_security_events_severity'), 'security_events', ['severity'], unique=False)
    op.create_index(op.f('ix_security_events_user_id'), 'security_events', ['user_id'], unique=False)
    op.create_table('fdr_documents',
    sa.Column('fdr_id', sa.Uuid(), nullable=False),
    sa.Column('uploaded_by', sa.Uuid(), nullable=False),
    sa.Column('stored_name', sa.String(length=64), nullable=False),
    sa.Column('original_name', sa.String(length=255), nullable=False),
    sa.Column('mime_type', sa.String(length=64), nullable=False),
    sa.Column('size_bytes', sa.Integer(), nullable=False),
    sa.Column('sha256', sa.String(length=64), nullable=False),
    sa.Column('scan_status', sa.Enum('pending', 'clean', 'infected', 'error', name='scan_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('scan_engine', sa.String(length=64), nullable=True),
    sa.Column('ocr_status', sa.Enum('pending', 'completed', 'failed', 'unavailable', name='ocr_status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('ocr_fields', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('size_bytes > 0', name=op.f('ck_fdr_documents_size_positive')),
    sa.ForeignKeyConstraint(['fdr_id'], ['fdr_records.id'], name=op.f('fk_fdr_documents_fdr_id_fdr_records')),
    sa.ForeignKeyConstraint(['uploaded_by'], ['users.id'], name=op.f('fk_fdr_documents_uploaded_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fdr_documents')),
    sa.UniqueConstraint('stored_name', name=op.f('uq_fdr_documents_stored_name'))
    )
    op.create_index(op.f('ix_fdr_documents_fdr_id'), 'fdr_documents', ['fdr_id'], unique=False)
    op.create_index(op.f('ix_fdr_documents_sha256'), 'fdr_documents', ['sha256'], unique=False)
    op.create_table('fdr_renewals',
    sa.Column('fdr_id', sa.Uuid(), nullable=False),
    sa.Column('requested_by', sa.Uuid(), nullable=False),
    sa.Column('new_reference_number', sa.String(length=64), nullable=False),
    sa.Column('new_amount', sa.Numeric(precision=15, scale=2), nullable=False),
    sa.Column('new_issue_date', sa.Date(), nullable=False),
    sa.Column('new_maturity_date', sa.Date(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'approved', 'rejected', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('decided_by', sa.Uuid(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status = 'pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)", name=op.f('ck_fdr_renewals_decision_recorded')),
    sa.CheckConstraint('new_amount > 0', name=op.f('ck_fdr_renewals_amount_positive')),
    sa.CheckConstraint('new_maturity_date > new_issue_date', name=op.f('ck_fdr_renewals_maturity_after_issue')),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], name=op.f('fk_fdr_renewals_decided_by_users')),
    sa.ForeignKeyConstraint(['fdr_id'], ['fdr_records.id'], name=op.f('fk_fdr_renewals_fdr_id_fdr_records')),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], name=op.f('fk_fdr_renewals_requested_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fdr_renewals'))
    )
    op.create_index(op.f('ix_fdr_renewals_fdr_id'), 'fdr_renewals', ['fdr_id'], unique=False)
    op.create_index(op.f('ix_fdr_renewals_status'), 'fdr_renewals', ['status'], unique=False)
    op.create_index('uq_fdr_renewals_one_pending', 'fdr_renewals', ['fdr_id'], unique=True, postgresql_where=sa.text("status = 'pending'"))
    op.create_table('fdr_verifications',
    sa.Column('fdr_id', sa.Uuid(), nullable=False),
    sa.Column('officer_id', sa.Uuid(), nullable=False),
    sa.Column('decision', sa.Enum('verified', 'rejected', 'flagged', name='decision', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('observations', sa.Text(), nullable=False),
    sa.Column('discrepancies', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('simulated_bank_check', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['fdr_id'], ['fdr_records.id'], name=op.f('fk_fdr_verifications_fdr_id_fdr_records')),
    sa.ForeignKeyConstraint(['officer_id'], ['users.id'], name=op.f('fk_fdr_verifications_officer_id_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_fdr_verifications'))
    )
    op.create_index(op.f('ix_fdr_verifications_fdr_id'), 'fdr_verifications', ['fdr_id'], unique=False)
    op.create_index(op.f('ix_fdr_verifications_officer_id'), 'fdr_verifications', ['officer_id'], unique=False)
    op.create_table('notifications',
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('fdr_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.String(length=48), nullable=False),
    sa.Column('title', sa.String(length=160), nullable=False),
    sa.Column('body', sa.Text(), nullable=False),
    sa.Column('dedupe_key', sa.String(length=160), nullable=False),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['fdr_id'], ['fdr_records.id'], name=op.f('fk_notifications_fdr_id_fdr_records')),
    sa.ForeignKeyConstraint(['user_id'], ['users.id'], name=op.f('fk_notifications_user_id_users'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_notifications')),
    sa.UniqueConstraint('user_id', 'dedupe_key', name=op.f('uq_notifications_user_id_dedupe_key'))
    )
    op.create_index(op.f('ix_notifications_fdr_id'), 'notifications', ['fdr_id'], unique=False)
    op.create_table('release_requests',
    sa.Column('fdr_id', sa.Uuid(), nullable=False),
    sa.Column('requested_by', sa.Uuid(), nullable=False),
    sa.Column('request_type', sa.Enum('release', 'refund', name='request_type', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('reason', sa.Text(), nullable=False),
    sa.Column('status', sa.Enum('pending', 'approved', 'rejected', name='status', native_enum=False, create_constraint=True, length=32), nullable=False),
    sa.Column('decided_by', sa.Uuid(), nullable=True),
    sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('decision_note', sa.Text(), nullable=True),
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("status = 'pending' OR (decided_by IS NOT NULL AND decided_at IS NOT NULL)", name=op.f('ck_release_requests_decision_recorded')),
    sa.CheckConstraint('decided_by IS NULL OR decided_by <> requested_by', name=op.f('ck_release_requests_no_self_approval')),
    sa.ForeignKeyConstraint(['decided_by'], ['users.id'], name=op.f('fk_release_requests_decided_by_users')),
    sa.ForeignKeyConstraint(['fdr_id'], ['fdr_records.id'], name=op.f('fk_release_requests_fdr_id_fdr_records')),
    sa.ForeignKeyConstraint(['requested_by'], ['users.id'], name=op.f('fk_release_requests_requested_by_users')),
    sa.PrimaryKeyConstraint('id', name=op.f('pk_release_requests'))
    )
    op.create_index(op.f('ix_release_requests_fdr_id'), 'release_requests', ['fdr_id'], unique=False)
    op.create_index(op.f('ix_release_requests_status'), 'release_requests', ['status'], unique=False)
    op.create_index('uq_release_requests_one_pending', 'release_requests', ['fdr_id'], unique=True, postgresql_where=sa.text("status = 'pending'"))

    op.execute(APPEND_ONLY)
    op.execute("CREATE TRIGGER audit_logs_append_only BEFORE UPDATE OR DELETE OR TRUNCATE ON audit_logs "
               "FOR EACH STATEMENT EXECUTE FUNCTION reject_audit_change()")

    permission_ids = {code: i for i, code in enumerate(PERMISSIONS, 1)}
    op.bulk_insert(sa.table("permissions", sa.column("id", sa.Integer), sa.column("code", sa.String)),
                   [{"id": i, "code": code} for code, i in permission_ids.items()])
    op.bulk_insert(sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String),
                            sa.column("label", sa.String)),
                   [{"id": i, "name": name, "label": label} for i, (name, (label, _)) in enumerate(ROLES.items(), 1)])
    op.bulk_insert(sa.table("role_permissions", sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer)),
                   [{"role_id": i, "permission_id": permission_ids[code]}
                    for i, (_, codes) in enumerate(ROLES.values(), 1) for code in codes])


def downgrade() -> None:
    op.drop_index('uq_release_requests_one_pending', table_name='release_requests', postgresql_where=sa.text("status = 'pending'"))
    op.drop_index(op.f('ix_release_requests_status'), table_name='release_requests')
    op.drop_index(op.f('ix_release_requests_fdr_id'), table_name='release_requests')
    op.drop_table('release_requests')
    op.drop_index(op.f('ix_notifications_fdr_id'), table_name='notifications')
    op.drop_table('notifications')
    op.drop_index(op.f('ix_fdr_verifications_officer_id'), table_name='fdr_verifications')
    op.drop_index(op.f('ix_fdr_verifications_fdr_id'), table_name='fdr_verifications')
    op.drop_table('fdr_verifications')
    op.drop_index('uq_fdr_renewals_one_pending', table_name='fdr_renewals', postgresql_where=sa.text("status = 'pending'"))
    op.drop_index(op.f('ix_fdr_renewals_status'), table_name='fdr_renewals')
    op.drop_index(op.f('ix_fdr_renewals_fdr_id'), table_name='fdr_renewals')
    op.drop_table('fdr_renewals')
    op.drop_index(op.f('ix_fdr_documents_sha256'), table_name='fdr_documents')
    op.drop_index(op.f('ix_fdr_documents_fdr_id'), table_name='fdr_documents')
    op.drop_table('fdr_documents')
    op.drop_index(op.f('ix_security_events_user_id'), table_name='security_events')
    op.drop_index(op.f('ix_security_events_severity'), table_name='security_events')
    op.drop_index(op.f('ix_security_events_event_type'), table_name='security_events')
    op.drop_index(op.f('ix_security_events_created_at'), table_name='security_events')
    op.drop_index(op.f('ix_security_events_category'), table_name='security_events')
    op.drop_table('security_events')
    op.drop_index(op.f('ix_refresh_tokens_user_id'), table_name='refresh_tokens')
    op.drop_index(op.f('ix_refresh_tokens_family_id'), table_name='refresh_tokens')
    op.drop_index(op.f('ix_refresh_tokens_expires_at'), table_name='refresh_tokens')
    op.drop_table('refresh_tokens')
    op.drop_index(op.f('ix_institution_users_institution_id'), table_name='institution_users')
    op.drop_table('institution_users')
    op.drop_index(op.f('ix_fdr_records_verification_status'), table_name='fdr_records')
    op.drop_index(op.f('ix_fdr_records_reference_number'), table_name='fdr_records')
    op.drop_index(op.f('ix_fdr_records_maturity_date'), table_name='fdr_records')
    op.drop_index('ix_fdr_records_institution_status', table_name='fdr_records')
    op.drop_index(op.f('ix_fdr_records_admin_status'), table_name='fdr_records')
    op.drop_table('fdr_records')
    op.drop_index(op.f('ix_users_role_id'), table_name='users')
    op.drop_table('users')
    op.drop_table('role_permissions')
    op.drop_table('roles')
    op.drop_table('permissions')
    op.drop_index(op.f('ix_institutions_state'), table_name='institutions')
    op.drop_table('institutions')
    op.drop_index(op.f('ix_audit_logs_target_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_created_at'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_actor_id'), table_name='audit_logs')
    op.drop_index(op.f('ix_audit_logs_action'), table_name='audit_logs')
    op.drop_table('audit_logs')
    op.execute("DROP FUNCTION reject_audit_change()")
