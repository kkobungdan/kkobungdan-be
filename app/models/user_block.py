"""사용자 차단 (docs/product-specs/user-block.md, CHAT-REQ-035)."""

from __future__ import annotations

from sqlalchemy import BigInteger, Column, DateTime, Index, String, UniqueConstraint

from app.core.database import Base
from app.core.time import utcnow_naive


class UserBlock(Base):
    """`blocker_id`가 `blocked_id`를 차단했다. 방향이 있어 반대 방향은 다른 행이다. 해제하면 행을 지운다."""

    __tablename__ = "user_blocks"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    blocker_id = Column(String(36), nullable=False)
    blocked_id = Column(String(36), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow_naive)

    __table_args__ = (
        UniqueConstraint("blocker_id", "blocked_id", name="uk_user_blocks_blocker_blocked"),
        Index("idx_user_blocks_blocked_id", "blocked_id"),
    )


__all__ = ["UserBlock"]
