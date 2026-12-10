"""Allow the PROPOSAL_REPORTED system chat event.

Revision ID: 0039_proposal_reported_event
Revises: 0038_chat_room_menu
Create Date: 2026-12-10

게시글 신고가 승인돼 채팅방이 닫힐 때 남기는 안내(CHAT-REQ-021, TD-027 해결)를 위해
`chat_messages.system_event`의 CHECK 허용값에 `PROPOSAL_REPORTED`를 더한다.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0039_proposal_reported_event"
down_revision = "0038_chat_room_menu"
branch_labels = None
depends_on = None


TABLE = "chat_messages"
COLUMN = "system_event"
CONSTRAINT = f"ck_{TABLE}_{COLUMN}_values"
OLD_VALUES = (
    "OFFER_CREATED",
    "MATCHED",
    "NOT_SELECTED",
    "OFFER_CANCELLED",
    "RUNNER_COMPLETED",
    "ORDERER_CONFIRMED",
    "ALL_CONFIRMED",
    "DISPUTE_RAISED",
    "DISPUTE_COMPLETED",
    "DISPUTE_FAILED",
    "PROPOSAL_CANCELLED",
    "ADMIN_CANCELLED_AFTER_MATCH",
    "PAYOUT_COMPLETED",
    "REFUND_COMPLETED",
)
NEW_VALUES = (*OLD_VALUES, "PROPOSAL_REPORTED")


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    _replace_constraint(bind, NEW_VALUES)


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    # 안내 채팅은 다시 만들 수 있는 기록이 아니지만, 이전 허용값을 어기므로 지운다.
    bind.execute(sa.text(f"DELETE FROM {TABLE} WHERE {COLUMN} = 'PROPOSAL_REPORTED'"))
    _replace_constraint(bind, OLD_VALUES)


def _replace_constraint(bind, allowed: tuple[str, ...]) -> None:
    if _has_constraint(bind, CONSTRAINT):
        op.drop_constraint(CONSTRAINT, TABLE, type_="check")

    # system_event는 일반 채팅에서 NULL이다. NULL은 CHECK를 통과한다.
    op.create_check_constraint(
        CONSTRAINT,
        TABLE,
        sa.text(f"{COLUMN} IN :allowed").bindparams(
            sa.bindparam("allowed", value=allowed, expanding=True, literal_execute=True)
        ),
    )


def _has_constraint(bind, constraint_name: str) -> bool:
    return (
        bind.execute(
            sa.text(
                "SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
                "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = :table "
                "AND CONSTRAINT_NAME = :name"
            ),
            {"table": TABLE, "name": constraint_name},
        ).scalar_one()
        > 0
    )
