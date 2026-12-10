"""차단 여부 조회 (docs/design-docs/chat-architecture.md "차단", docs/product-specs/user-block.md).

채팅(전송·응답·이벤트)과 지원(등록·매칭)은 차단을 이 모듈로만 읽는다. 차단·해제 명령은
`app/services/user_auth/user_block_service.py`가 한다.
"""

from __future__ import annotations

import enum
from collections.abc import Iterable

from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.models.user_block import UserBlock


class BlockStatus(str, enum.Enum):
    """보는 사람 기준 차단 여부. 둘 다 차단했으면 내가 해제할 수 있는 `BLOCKED_BY_ME`를 보여준다."""

    NONE = "NONE"
    BLOCKED_BY_ME = "BLOCKED_BY_ME"
    BLOCKED_BY_PARTNER = "BLOCKED_BY_PARTNER"


def status_from(*, i_blocked: bool, partner_blocked: bool) -> BlockStatus:
    if i_blocked:
        return BlockStatus.BLOCKED_BY_ME
    if partner_blocked:
        return BlockStatus.BLOCKED_BY_PARTNER
    return BlockStatus.NONE


def _pair_query(db: Session, user_a: str, user_b: str):
    return db.query(UserBlock.blocker_id).filter(
        or_(
            and_(UserBlock.blocker_id == user_a, UserBlock.blocked_id == user_b),
            and_(UserBlock.blocker_id == user_b, UserBlock.blocked_id == user_a),
        )
    )


def blockers_between(db: Session, user_a: str, user_b: str, *, lock: bool = False) -> set[str]:
    """두 사람 사이에서 상대를 차단한 사람의 ID들.

    `lock=True`는 공유 잠금 조회(`FOR SHARE`)다. 잠금을 기다린 뒤에도 최신 커밋 값을 읽어야 할 때 쓴다
    (REPEATABLE READ의 일반 조회는 트랜잭션 첫 조회 시점의 값을 본다). 채팅 전송이 채팅방 행을 잠근 뒤 쓴다.
    """
    query = _pair_query(db, user_a, user_b)
    if lock:
        query = query.with_for_update(read=True)
    return {row[0] for row in query.all()}


def block_status(db: Session, viewer_id: str, partner_id: str, *, lock: bool = False) -> BlockStatus:
    blockers = blockers_between(db, viewer_id, partner_id, lock=lock)
    return status_from(i_blocked=viewer_id in blockers, partner_blocked=partner_id in blockers)


def is_blocked_between(db: Session, user_a: str, user_b: str) -> bool:
    """한쪽이라도 상대를 차단했는지. 지원 등록·매칭이 쓴다(CHAT-REQ-036)."""
    return bool(blockers_between(db, user_a, user_b))


def block_statuses(db: Session, viewer_id: str, partner_ids: Iterable[str]) -> dict[str, BlockStatus]:
    """채팅 목록처럼 상대가 여럿일 때 한 번에 읽는다."""
    partners = set(partner_ids)
    if not partners:
        return {}
    rows = (
        db.query(UserBlock.blocker_id, UserBlock.blocked_id)
        .filter(
            or_(
                and_(UserBlock.blocker_id == viewer_id, UserBlock.blocked_id.in_(partners)),
                and_(UserBlock.blocked_id == viewer_id, UserBlock.blocker_id.in_(partners)),
            )
        )
        .all()
    )
    i_blocked = {blocked for blocker, blocked in rows if blocker == viewer_id}
    blocked_me = {blocker for blocker, blocked in rows if blocked == viewer_id}
    return {
        partner: status_from(i_blocked=partner in i_blocked, partner_blocked=partner in blocked_me)
        for partner in partners
    }
