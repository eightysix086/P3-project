"""Add per-user assistant chat history with message-level cascading deletion.

Revision ID: 20261204_0011
Revises: 20261114_0010
Create Date: 2026-12-04
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261204_0011"
down_revision: str | None = "20261114_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_OPERATION_KEYS = (
    "'ticket.search', 'ticket.read', 'document.search', 'document.read', "
    "'assistant.request', 'assistant.tool.search_tickets', "
    "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
    "'assistant.tool.get_document', 'assistant.tool.unknown', "
    "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
    "'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc', "
    "'assistant.tool.read_calendar', 'assistant.tool.draft_calendar_event', "
    "'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', "
    "'assistant.chat.delete', 'google.calendar.create', 'access.request', "
    "'approval.review', 'access.execute', 'audit.read', "
    "'authentication.login', 'authentication.logout'"
)


def upgrade() -> None:
    op.create_table(
        "assistant_conversations",
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "owner_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False, server_default="New chat"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 120", name="ck_assistant_conversation_title"),
    )
    op.create_index(
        "ix_assistant_conversations_owner_updated",
        "assistant_conversations",
        ["owner_user_id", "updated_at", "conversation_id"],
    )
    op.create_table(
        "assistant_messages",
        sa.Column("message_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "conversation_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("assistant_conversations.conversation_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_number", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("conversation_id", "sequence_number", name="uq_assistant_message_sequence"),
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_assistant_message_role"),
        sa.CheckConstraint("char_length(content) BETWEEN 1 AND 6000", name="ck_assistant_message_content_length"),
        sa.CheckConstraint("jsonb_typeof(sources) = 'array'", name="ck_assistant_message_sources_array"),
    )
    op.create_index(
        "ix_assistant_messages_conversation_sequence",
        "assistant_messages",
        ["conversation_id", "sequence_number"],
    )

    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({_OPERATION_KEYS})",
    )
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type",
        "security_audit_events",
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    message_count = bind.execute(sa.text("SELECT count(*) FROM assistant_messages")).scalar_one()
    chat_events = bind.execute(
        sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key LIKE 'assistant.chat.%'")
    ).scalar_one()
    if message_count or chat_events:
        raise RuntimeError("Assistant chat history or audit events exist; preserve revision 0011.")

    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type",
        "security_audit_events",
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    previous_keys = _OPERATION_KEYS.replace(
        "'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', 'assistant.chat.delete', ",
        "",
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({previous_keys})",
    )
    op.drop_index("ix_assistant_messages_conversation_sequence", table_name="assistant_messages")
    op.drop_table("assistant_messages")
    op.drop_index("ix_assistant_conversations_owner_updated", table_name="assistant_conversations")
    op.drop_table("assistant_conversations")
