"""채팅방 신고 (docs/product-specs/chat-reporting.md, CHAT-REQ-034)."""

from __future__ import annotations

import enum

from sqlalchemy import BigInteger, Column, DateTime, Index, String

from app.core.database import Base
from app.core.time import utcnow_naive
from app.models.enum_type import enum_column


class ChatReportStatus(str, enum.Enum):
    """관리자 검토 상태. 게시글 신고와 같은 값이다."""

    PENDING = "PENDING"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"


class ChatReport(Base):
    """채팅방 참여자가 상대방을 신고한 기록.

    사유는 게시글 신고 사유(`proposal_report_reason_questions`)를 함께 쓴다. 같은 사람·같은 채팅방의
    `PENDING` 신고는 하나뿐이어야 하지만 처리 뒤에는 다시 신고할 수 있어 유니크 제약 대신
    채팅방 행 잠금 아래에서 확인한다.
    """

    __tablename__ = "chat_reports"

    id = Column(BigInteger, primary_key=True, autoincrement=True)
    room_id = Column(BigInteger, nullable=False)
    reporter_id = Column(String(36), nullable=False)
    reported_user_id = Column(String(36), nullable=False)
    reason_question_id = Column(BigInteger, nullable=False)
    detail_reason = Column(String(500), nullable=True)
    status = Column(
        enum_column(ChatReportStatus, 20, table="chat_reports", column="status"),
        nullable=False,
        default=ChatReportStatus.PENDING,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow_naive)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow_naive, onupdate=utcnow_naive)

    __table_args__ = (
        Index("idx_chat_reports_room_reporter_status", "room_id", "reporter_id", "status"),
        Index("idx_chat_reports_reported_user_id", "reported_user_id"),
        Index("idx_chat_reports_status_created", "status", "created_at", "id"),
    )


__all__ = ["ChatReport", "ChatReportStatus"]
