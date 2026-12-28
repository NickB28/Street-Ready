"""initial schema: quotes and transfers

Revision ID: 0001
Revises:
Create Date: 2026-12-28

Started from `alembic revision --autogenerate`, then corrected by hand (see NOTES.md).
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

STATUSES = "'CREATED', 'PROCESSING', 'COMPLETED', 'FAILED', 'CANCELLED'"


def upgrade() -> None:
    op.create_table(
        "quotes",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("send_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("target_currency", sa.String(length=3), nullable=False),
        sa.Column("mid_rate", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("customer_rate", sa.Numeric(precision=18, scale=8), nullable=False),
        sa.Column("fee", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("receive_amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("rates_as_of", sa.Date(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "target_currency IN ('MYR', 'INR', 'PHP', 'IDR', 'USD')",
            name=op.f("ck_quotes_currency_valid"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotes")),
    )
    op.create_table(
        "transfers",
        sa.Column("id", sa.String(length=40), nullable=False),
        sa.Column("quote_id", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=255), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("recipient_name", sa.String(length=70), nullable=False),
        sa.Column("account_number", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"status IN ({STATUSES})", name=op.f("ck_transfers_status_valid")),
        sa.ForeignKeyConstraint(
            ["quote_id"], ["quotes.id"], name=op.f("fk_transfers_quote_id_quotes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_transfers")),
        sa.UniqueConstraint("idempotency_key", name=op.f("uq_transfers_idempotency_key")),
        sa.UniqueConstraint("quote_id", name=op.f("uq_transfers_quote_id")),
    )
    op.create_index(
        "ix_transfers_created_at_id",
        "transfers",
        [sa.literal_column("created_at DESC"), sa.literal_column("id DESC")],
    )
    op.create_index(
        "ix_transfers_status_created_at_id",
        "transfers",
        ["status", sa.literal_column("created_at DESC"), sa.literal_column("id DESC")],
    )


def downgrade() -> None:
    op.drop_index("ix_transfers_status_created_at_id", table_name="transfers")
    op.drop_index("ix_transfers_created_at_id", table_name="transfers")
    op.drop_table("transfers")
    op.drop_table("quotes")
