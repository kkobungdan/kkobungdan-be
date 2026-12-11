"""Refund orderers of proposals taken down by an accepted report (신고 승인 환불).

Revision ID: 0040_report_accept_refund
Revises: 0039_proposal_reported_event
Create Date: 2026-12-11

docs/exec-plans/active/2026-12-11-report-accept-refund.md.
게시글 신고는 입금 확인 후(`POSTED`/`OFFERED`)에만 가능한데, 신고 승인이 요청을 `REPORTED`로 내리기만
하고 환불을 만들지 않았다. 이제 신고 승인은 요청을 `REFUND_PENDING`으로 보내고 `PROPOSAL_REPORTED`
환불을 만든다.

1. `refunds.reason` CHECK 허용값에 `PROPOSAL_REPORTED`를 더한다.
2. 환불이 없는 `REPORTED` 요청마다 `PENDING` 환불을 만들고 요청을 `REFUND_PENDING`으로 바꾼다.
   `requested_at`은 그 요청의 마지막 신고 승인 시각, 없으면 마이그레이션 시각(UTC)이다.
   여러 번 실행해도 결과가 같다. 이미 환불이 있는 요청은 건너뛴다.

되돌리기는 `PROPOSAL_REPORTED` 환불이 모두 `PENDING`일 때만 한다. 완료된 환불을 지우면 이체 기록이
사라지므로 그때는 중단한다.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op


revision = "0040_report_accept_refund"
down_revision = "0039_proposal_reported_event"
branch_labels = None
depends_on = None


TABLE = "refunds"
COLUMN = "reason"
CONSTRAINT = f"ck_{TABLE}_{COLUMN}_values"
OLD_VALUES = ("USER_CANCELLED", "ADMIN_CANCELLED", "DISPUTE_FAILED", "PAYMENT_EXPIRED")
NEW_VALUES = (*OLD_VALUES, "PROPOSAL_REPORTED")

# 같은 문장 안에서 백필 대상을 고정한다. 환불을 만든 요청만 상태를 바꾸기 위해 INSERT를 먼저 한다.
INSERT_REFUNDS_SQL = """
INSERT INTO refunds (
    proposal_id, mission_id, orderer_id, amount, reason, reason_detail, status,
    requested_at, created_at, updated_at
)
SELECT
    p.id,
    NULL,
    p.orderer_id,
    p.errand_fee,
    'PROPOSAL_REPORTED',
    NULL,
    'PENDING',
    COALESCE(
        (SELECT MAX(r.reviewed_at) FROM proposal_reports r
         WHERE r.proposal_id = p.id AND r.status = 'ACCEPTED'),
        UTC_TIMESTAMP(6)
    ),
    UTC_TIMESTAMP(6),
    UTC_TIMESTAMP(6)
FROM proposals p
LEFT JOIN refunds existing ON existing.proposal_id = p.id
WHERE p.status = 'REPORTED' AND existing.id IS NULL
"""

MOVE_PROPOSALS_SQL = """
UPDATE proposals p
JOIN refunds f ON f.proposal_id = p.id AND f.reason = 'PROPOSAL_REPORTED'
SET p.status = 'REFUND_PENDING'
WHERE p.status = 'REPORTED'
"""


def upgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    _replace_constraint(bind, NEW_VALUES)
    backfill_report_refunds(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if not sa.inspect(bind).has_table(TABLE):
        return
    processed = bind.execute(
        sa.text(f"SELECT COUNT(*) FROM {TABLE} WHERE {COLUMN} = 'PROPOSAL_REPORTED' AND status <> 'PENDING'")
    ).scalar_one()
    if processed:
        raise RuntimeError(
            f"처리된 PROPOSAL_REPORTED 환불이 {processed}건 있어 되돌릴 수 없다. 이체 기록을 지우게 된다."
        )
    bind.execute(
        sa.text(
            "UPDATE proposals p JOIN refunds f ON f.proposal_id = p.id AND f.reason = 'PROPOSAL_REPORTED' "
            "SET p.status = 'REPORTED' WHERE p.status = 'REFUND_PENDING'"
        )
    )
    bind.execute(sa.text(f"DELETE FROM {TABLE} WHERE {COLUMN} = 'PROPOSAL_REPORTED'"))
    _replace_constraint(bind, OLD_VALUES)


def backfill_report_refunds(connection) -> None:
    """환불이 없는 `REPORTED` 요청에 환불을 만들고 환불 대기로 옮긴다. 여러 번 실행해도 같다."""
    connection.execute(sa.text(INSERT_REFUNDS_SQL))
    connection.execute(sa.text(MOVE_PROPOSALS_SQL))


def _replace_constraint(bind, allowed: tuple[str, ...]) -> None:
    if _has_constraint(bind, CONSTRAINT):
        op.drop_constraint(CONSTRAINT, TABLE, type_="check")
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
