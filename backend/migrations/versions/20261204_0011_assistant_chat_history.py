"""Add per-user assistant chat history with message-level cascading deletion.

Revision ID: 20261204_0011
Revises: 20261114_0010
Create Date: 2026-12-04
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa
# Make postgresql available in this file.
from sqlalchemy.dialects import postgresql


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261204_0011"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261114_0010"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Save “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” as operation keys.
_OPERATION_KEYS = (
    # Use “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” in the operation started above.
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


# Add conversations owned by individual users and messages that belong to those conversations. Cascading
# deletion lets the database remove a chat’s messages when its conversation is deleted.
def upgrade() -> None:
    # Create table.
    op.create_table(
        # Use “assistant_conversations” in the operation started above.
        "assistant_conversations",
        # Give this call yes for primary key.
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Use column using “owner_user_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “owner_user_id” in the operation started above.
            "owner_user_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Give this call no for nullable.
        sa.Column("title", sa.String(length=120), nullable=False, server_default="New chat"),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call “ck_assistant_conversation_title” for name.
        sa.CheckConstraint("char_length(title) BETWEEN 1 AND 120", name="ck_assistant_conversation_title"),
    )
    # Create index.
    op.create_index(
        # Use “ix_assistant_conversations_owner_updated” in the operation started above.
        "ix_assistant_conversations_owner_updated",
        # Use “assistant_conversations” in the operation started above.
        "assistant_conversations",
        # Use “owner_user_id” and “updated_at” and “conversation_id” in the operation started above.
        ["owner_user_id", "updated_at", "conversation_id"],
    )
    # Create table.
    op.create_table(
        # Use “assistant_messages” in the operation started above.
        "assistant_messages",
        # Give this call yes for primary key.
        sa.Column("message_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Use column using “conversation_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “assistant_conversations.conversation_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “conversation_id” in the operation started above.
            "conversation_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("assistant_conversations.conversation_id", ondelete="CASCADE"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Give this call no for nullable.
        sa.Column("sequence_number", sa.BigInteger(), nullable=False),
        # Give this call no for nullable.
        sa.Column("role", sa.String(length=16), nullable=False),
        # Give this call no for nullable.
        sa.Column("content", sa.Text(), nullable=False),
        # Give this call no for nullable.
        sa.Column("sources", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default=sa.text("'[]'::jsonb")),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call “uq_assistant_message_sequence” for name.
        sa.UniqueConstraint("conversation_id", "sequence_number", name="uq_assistant_message_sequence"),
        # Give this call “ck_assistant_message_role” for name.
        sa.CheckConstraint("role IN ('user', 'assistant')", name="ck_assistant_message_role"),
        # Give this call “ck_assistant_message_content_length” for name.
        sa.CheckConstraint("char_length(content) BETWEEN 1 AND 6000", name="ck_assistant_message_content_length"),
        # Give this call “ck_assistant_message_sources_array” for name.
        sa.CheckConstraint("jsonb_typeof(sources) = 'array'", name="ck_assistant_message_sources_array"),
    )
    # Create index.
    op.create_index(
        # Use “ix_assistant_messages_conversation_sequence” in the operation started above.
        "ix_assistant_messages_conversation_sequence",
        # Use “assistant_messages” in the operation started above.
        "assistant_messages",
        # Use “conversation_id” and “sequence_number” in the operation started above.
        ["conversation_id", "sequence_number"],
    )

    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “operation_key IN (” with operation keys in the operation started above.
        f"operation_key IN ({_OPERATION_KEYS})",
    )
    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_target_type” in the operation started above.
        "ck_security_audit_target_type",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “target_type IS NULL OR target_type IN ('ticket', 'document', 'access…” in the operation started above.
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat')",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM assistant_messages” on sa as message count.
    message_count = bind.execute(sa.text("SELECT count(*) FROM assistant_messages")).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key LIKE …” on sa as chat events.
    chat_events = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key LIKE …” on sa in the operation started above.
        sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key LIKE 'assistant.chat.%'")
    ).scalar_one()
    # Continue here if message count or chat events.
    if message_count or chat_events:
        # Stop this path by raising runtime error using “Assistant chat history or audit events exist; preserve revision 0011…”.
        raise RuntimeError("Assistant chat history or audit events exist; preserve revision 0011.")

    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_target_type” in the operation started above.
        "ck_security_audit_target_type",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “target_type IS NULL OR target_type IN ('ticket', 'document', 'access…” in the operation started above.
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Save replace using “'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read…”, empty text on operation keys as previous keys.
    previous_keys = _OPERATION_KEYS.replace(
        # Use “'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read…” in the operation started above.
        "'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', 'assistant.chat.delete', ",
        # Use empty text in the operation started above.
        "",
    )
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “operation_key IN (” with previous keys in the operation started above.
        f"operation_key IN ({previous_keys})",
    )
    # Run drop index using “ix_assistant_messages_conversation_sequence”.
    op.drop_index("ix_assistant_messages_conversation_sequence", table_name="assistant_messages")
    # Run drop table using “assistant_messages”.
    op.drop_table("assistant_messages")
    # Run drop index using “ix_assistant_conversations_owner_updated”.
    op.drop_index("ix_assistant_conversations_owner_updated", table_name="assistant_conversations")
    # Run drop table using “assistant_conversations”.
    op.drop_table("assistant_conversations")
