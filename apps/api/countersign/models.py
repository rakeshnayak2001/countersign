from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, MetaData, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(column_0_label)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s",
            "pk": "pk_%(table_name)s",
        }
    )
    type_annotation_map = {  # noqa: RUF012
        datetime: DateTime(timezone=True),
        date: Date,
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
    }


class Vendor(Base):
    __tablename__ = "vendors"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    tax_id: Mapped[str] = mapped_column(unique=True)
    email: Mapped[str]
    bank_account: Mapped[str]
    bank_changed_at: Mapped[datetime | None]
    onboarded_at: Mapped[datetime]


class PurchaseOrder(Base):
    __tablename__ = "purchase_orders"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(unique=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"))
    currency: Mapped[str]
    lines: Mapped[list[Any]]  # [{sku, quantity, unit_price}]


class Receipt(Base):
    """What the warehouse says actually arrived."""

    __tablename__ = "receipts"
    id: Mapped[int] = mapped_column(primary_key=True)
    po_id: Mapped[int] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    lines: Mapped[list[Any]]  # [{sku, quantity}]


class Case(Base):
    __tablename__ = "cases"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(default="new")
    document_path: Mapped[str | None]
    document: Mapped[bytes | None] = mapped_column(deferred=True)  # used before document_path
    demo: Mapped[dict[str, Any] | None]  # the known answer, for the scripted demo model only
    thread_id: Mapped[str | None]  # the saved graph run that belongs to this case
    invoice: Mapped[dict[str, Any] | None]  # InvoiceData once extracted
    extraction: Mapped[dict[str, Any] | None]  # how it was read, and whether that was verified
    summary: Mapped[dict[str, Any] | None]  # what the agents found, for the person deciding
    notes: Mapped[list[Any]] = mapped_column(default=list)
    tags: Mapped[list[Any]] = mapped_column(default=list)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class Review(Base):
    """The Reviewer's opinion of one exact action. Editing the action leaves it unreviewed."""

    __tablename__ = "reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    action_hash: Mapped[str] = mapped_column(index=True)
    agrees: Mapped[bool]
    reason: Mapped[str]


class Approval(Base):
    __tablename__ = "approvals"
    __table_args__ = (
        CheckConstraint(
            "status in ('pending','approved','rejected','superseded','expired','used')",
            name="status",
        ),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    action: Mapped[dict[str, Any]]
    action_hash: Mapped[str]
    risk: Mapped[str]
    rules: Mapped[list[Any]]
    policy_version: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    created_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    decided_by: Mapped[str | None]
    decided_at: Mapped[datetime | None]
    reason: Mapped[str | None]
    verified: Mapped[bool] = mapped_column(default=False)


class Execution(Base):
    """One row per write that really happened. The unique key is what stops double payment."""

    __tablename__ = "executions"
    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(unique=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), index=True)
    action_hash: Mapped[str]
    approval_id: Mapped[int | None] = mapped_column(ForeignKey("approvals.id"))
    result: Mapped[dict[str, Any]]
    executed_at: Mapped[datetime]


class Payment(Base):
    """The mock ledger. No real money is ever moved."""

    __tablename__ = "payments"
    __table_args__ = (CheckConstraint("amount > 0", name="amount_positive"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"), unique=True)
    vendor_id: Mapped[int] = mapped_column(ForeignKey("vendors.id"), index=True)
    amount: Mapped[int] = mapped_column(BigInteger)
    currency: Mapped[str]
    account: Mapped[str]
    scheduled_at: Mapped[datetime]


class OutboxEmail(Base):
    """Emails are written here and never sent."""

    __tablename__ = "outbox_emails"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("cases.id"))
    to: Mapped[str]
    subject: Mapped[str]
    body: Mapped[str]


class Spend(Base):
    """Model cost per day, so a public demo has a hard ceiling."""

    __tablename__ = "spend"
    day: Mapped[date] = mapped_column(primary_key=True)
    cost_usd: Mapped[float] = mapped_column(default=0.0)


class AuditEvent(Base):
    """Append-only: a database trigger refuses UPDATE, DELETE and TRUNCATE."""

    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[int | None] = mapped_column(index=True)
    at: Mapped[datetime]
    actor: Mapped[str]
    event: Mapped[str]
    data: Mapped[dict[str, Any]]
