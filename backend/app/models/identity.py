import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, Column, ForeignKey, String, Table, false, true
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TimestampMixin
from app.models.mfa import UserMfa

role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True)
    label: Mapped[str] = mapped_column(String(64))
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions)


class Institution(IdMixin, TimestampMixin, Base):
    __tablename__ = "institutions"
    name: Mapped[str] = mapped_column(String(200))
    aicte_code: Mapped[str] = mapped_column(String(32), unique=True)
    state: Mapped[str] = mapped_column(String(64), index=True)
    city: Mapped[str] = mapped_column(String(64))
    address: Mapped[str | None] = mapped_column(String(500))
    contact_email: Mapped[str] = mapped_column(String(254))
    contact_phone: Mapped[str | None] = mapped_column(String(20))
    is_active: Mapped[bool] = mapped_column(server_default=true(), default=True)


class User(IdMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (CheckConstraint("email = lower(email)", name="email_lowercase"),)

    email: Mapped[str] = mapped_column(String(254), unique=True)
    full_name: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True)
    is_active: Mapped[bool] = mapped_column(server_default=true(), default=True)
    must_change_password: Mapped[bool] = mapped_column(server_default=false(), default=False)
    failed_logins: Mapped[int] = mapped_column(server_default="0", default=0)
    locked_until: Mapped[datetime | None]
    last_login_at: Mapped[datetime | None]

    role: Mapped[Role] = relationship(lazy="joined")
    membership: Mapped["InstitutionUser | None"] = relationship(
        back_populates="user", lazy="joined", cascade="all, delete-orphan")

    mfa: Mapped["UserMfa | None"] = relationship("UserMfa", lazy="joined", viewonly=True)

    @property
    def mfa_enabled(self) -> bool:
        return bool(self.mfa and self.mfa.enabled_at)

    @property
    def institution(self) -> Institution | None:
        return self.membership.institution if self.membership else None

    @property
    def institution_id(self) -> uuid.UUID | None:
        return self.membership.institution_id if self.membership else None


class InstitutionUser(Base):
    """user_id is the primary key, so a user can belong to at most one institution."""
    __tablename__ = "institution_users"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    institution_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("institutions.id"), index=True)

    user: Mapped[User] = relationship(back_populates="membership")
    institution: Mapped[Institution] = relationship(lazy="joined")


class RefreshToken(IdMixin, Base):
    """One row per issued token. Rows sharing family_id form one login session."""
    __tablename__ = "refresh_tokens"
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    family_id: Mapped[uuid.UUID] = mapped_column(index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime] = mapped_column(index=True)
    used_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]
    revoke_reason: Mapped[str | None] = mapped_column(String(32))
    ip: Mapped[str | None] = mapped_column(String(64))
    user_agent: Mapped[str | None] = mapped_column(String(255))
