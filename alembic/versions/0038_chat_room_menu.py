"""Chat room menu: pin/mute columns, chat_reports, user_blocks.

Revision ID: 0038_chat_room_menu
Revises: 0037_backfill_chat_rooms
Create Date: 2026-12-10

채팅방 메뉴(docs/exec-plans/active/2026-12-10-chat-room-menu.md).

- `chat_rooms`: 참여자별 상단 고정·알림 끄기 컬럼 (CHAT-REQ-032·033)
- `chat_reports`: 채팅방 신고 (CHAT-REQ-034). 상태값은 VARCHAR + 이름 붙인 CHECK (CLAUDE.md)
- `user_blocks`: 사용자 간 차단 관계 (CHAT-REQ-035)

베이스라인이 현재 모델 메타데이터로 테이블을 만들 수 있어, 이미 있는 컬럼·테이블은 건너뛴다.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0038_chat_room_menu"
down_revision = "0037_backfill_chat_rooms"
branch_labels = None
depends_on = None


ROOM_COLUMNS = [
    sa.Column("orderer_pinned", sa.Boolean(), nullable=False, server_default="0"),
    sa.Column("runner_pinned", sa.Boolean(), nullable=False, server_default="0"),
    sa.Column("orderer_muted", sa.Boolean(), nullable=False, server_default="0"),
    sa.Column("runner_muted", sa.Boolean(), nullable=False, server_default="0"),
]
REPORT_STATUSES = ("PENDING", "ACCEPTED", "REJECTED")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)

    existing = {column["name"] for column in inspector.get_columns("chat_rooms")}
    for column in ROOM_COLUMNS:
        if column.name not in existing:
            op.add_column("chat_rooms", column.copy())

    if not inspector.has_table("chat_reports"):
        op.create_table(
            "chat_reports",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("room_id", sa.BigInteger(), nullable=False),
            sa.Column("reporter_id", sa.String(length=36), nullable=False),
            sa.Column("reported_user_id", sa.String(length=36), nullable=False),
            sa.Column("reason_question_id", sa.BigInteger(), nullable=False),
            sa.Column("detail_reason", sa.String(length=500), nullable=True),
            sa.Column("status", sa.String(length=20), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint(_in("status", REPORT_STATUSES), name="ck_chat_reports_status_values"),
        )
        op.create_index("idx_chat_reports_room_reporter_status", "chat_reports", ["room_id", "reporter_id", "status"])
        op.create_index("idx_chat_reports_reported_user_id", "chat_reports", ["reported_user_id"])
        op.create_index("idx_chat_reports_status_created", "chat_reports", ["status", "created_at", "id"])

    if not inspector.has_table("user_blocks"):
        op.create_table(
            "user_blocks",
            sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
            sa.Column("blocker_id", sa.String(length=36), nullable=False),
            sa.Column("blocked_id", sa.String(length=36), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("blocker_id", "blocked_id", name="uk_user_blocks_blocker_blocked"),
        )
        op.create_index("idx_user_blocks_blocked_id", "user_blocks", ["blocked_id"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if inspector.has_table("user_blocks"):
        op.drop_table("user_blocks")
    if inspector.has_table("chat_reports"):
        op.drop_table("chat_reports")
    existing = {column["name"] for column in inspector.get_columns("chat_rooms")}
    for column in reversed(ROOM_COLUMNS):
        if column.name in existing:
            op.drop_column("chat_rooms", column.name)
