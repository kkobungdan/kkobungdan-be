"""채팅방 신고 (docs/product-specs/chat-reporting.md, CHAT-REQ-034).

신고는 채팅방 상태·차단·시스템 채팅을 바꾸지 않는다. 사유는 게시글 신고 사유 테이블을 함께 쓴다.
"""

from __future__ import annotations

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.errors import AppError, api_error
from app.core.time import utcnow_naive
from app.models.chat import ChatRoom
from app.models.chat_report import ChatReport, ChatReportStatus
from app.models.proposal_report import ProposalReportReasonQuestion
from app.models.user import User
from app.schemas.chat import AdminChatReportResponse, ChatReportCreateRequest, ChatReportResponse
from app.schemas.common import PageResponse
from app.schemas.proposal_report import ProposalReportReasonQuestionResponse
from app.services.chat.chat_room_service import ChatRoomService, display_name
from app.services.notification.chat_report_notice import notify_report_received, notify_report_reviewed


class ChatReportService:
    @staticmethod
    def list_reason_questions(db: Session) -> list[ProposalReportReasonQuestionResponse]:
        """게시글 신고와 같은 활성 사유를 같은 순서로 돌려준다."""
        questions = (
            db.query(ProposalReportReasonQuestion)
            .filter(ProposalReportReasonQuestion.is_active.is_(True))
            .order_by(ProposalReportReasonQuestion.display_order.asc(), ProposalReportReasonQuestion.id.asc())
            .all()
        )
        return [ProposalReportReasonQuestionResponse.model_validate(question) for question in questions]

    @staticmethod
    def create(db: Session, room_id: int, reporter_id: str, request: ChatReportCreateRequest) -> ChatReportResponse:
        """참여자가 상대방을 신고한다.

        같은 사람·같은 채팅방의 처리 대기 신고는 하나뿐이다. 처리 뒤에는 다시 신고할 수 있어 유니크 제약 대신
        채팅방 행을 잠근 뒤 잠그는 조회로 확인한다. 동시에 두 번 들어와도 뒤의 요청은 앞의 커밋을 본다.
        """
        room, role = ChatRoomService.get_room_for_participant(db, room_id, reporter_id)
        room = db.query(ChatRoom).filter(ChatRoom.id == room.id).populate_existing().with_for_update().one()
        pending = (
            db.query(ChatReport.id)
            .filter(
                ChatReport.room_id == room.id,
                ChatReport.reporter_id == reporter_id,
                ChatReport.status == ChatReportStatus.PENDING,
            )
            .with_for_update()
            .first()
        )
        if pending is not None:
            db.rollback()
            raise api_error(AppError.DUPLICATE_CHAT_REPORT)

        question = ChatReportService._resolve_reason_question(db, request.reason_question_id, request.detail_reason)
        report = ChatReport(
            room_id=room.id,
            reporter_id=reporter_id,
            reported_user_id=room.partner_of(role),
            reason_question_id=question.id,
            detail_reason=request.detail_reason,
            status=ChatReportStatus.PENDING,
        )
        db.add(report)
        db.flush()
        notify_report_received(db, report)  # 같은 트랜잭션에 저장, 라우터가 커밋 후 발송
        db.commit()
        db.refresh(report)
        return ChatReportResponse(
            id=report.id,
            room_id=report.room_id,
            reason_question_id=report.reason_question_id,
            reason_question_text=question.question_text,
            detail_reason=report.detail_reason,
            status=report.status,
            created_at=report.created_at,
        )

    @staticmethod
    def _resolve_reason_question(db: Session, question_id: int, detail_reason: str | None) -> ProposalReportReasonQuestion:
        """사유는 활성 사유여야 하고, requiresDetail 사유는 상세 사유가 있어야 한다(게시글 신고와 같은 규칙)."""
        question = (
            db.query(ProposalReportReasonQuestion)
            .filter(ProposalReportReasonQuestion.id == question_id, ProposalReportReasonQuestion.is_active.is_(True))
            .one_or_none()
        )
        if question is None:
            db.rollback()
            raise api_error(AppError.VALIDATION_ERROR, "reasonQuestionId")
        if question.requires_detail and detail_reason is None:
            db.rollback()
            raise api_error(AppError.VALIDATION_ERROR, "detailReason")
        return question

    # ------------------------------------------------------------------ 관리자

    @staticmethod
    def list_reports(
        db: Session,
        report_status: ChatReportStatus | None,
        page: int,
        size: int,
        proposal_id: int | None = None,
        keyword: str | None = None,
    ) -> PageResponse[AdminChatReportResponse]:
        """관리자 신고 목록. 요청 ID는 채팅방에 있어 채팅방을 붙여 거른다. 검색 기준은 게시글 신고 목록과 같다."""
        query = db.query(ChatReport).join(ChatRoom, ChatReport.room_id == ChatRoom.id)
        if report_status is not None:
            query = query.filter(ChatReport.status == report_status)
        if proposal_id is not None:
            query = query.filter(ChatRoom.proposal_id == proposal_id)
        if keyword:
            query = query.outerjoin(
                ProposalReportReasonQuestion, ChatReport.reason_question_id == ProposalReportReasonQuestion.id
            )
            conditions = [
                ChatReport.reporter_id.like(f"%{keyword}%"),
                ChatReport.detail_reason.like(f"%{keyword}%"),
                ProposalReportReasonQuestion.question_text.like(f"%{keyword}%"),
            ]
            if keyword.isdecimal():
                conditions.append(ChatReport.id == int(keyword))
                conditions.append(ChatRoom.proposal_id == int(keyword))
            query = query.filter(or_(*conditions))
        total = query.count()
        reports = query.order_by(ChatReport.created_at.asc(), ChatReport.id.asc()).offset(page * size).limit(size).all()
        return PageResponse.of(
            content=ChatReportService._to_admin_responses(db, reports),
            page_number=page,
            page_size=size,
            total_elements=total,
        )

    @staticmethod
    def accept(db: Session, report_id: int) -> AdminChatReportResponse:
        return ChatReportService._review(db, report_id, ChatReportStatus.ACCEPTED)

    @staticmethod
    def reject(db: Session, report_id: int) -> AdminChatReportResponse:
        return ChatReportService._review(db, report_id, ChatReportStatus.REJECTED)

    @staticmethod
    def _review(db: Session, report_id: int, result: ChatReportStatus) -> AdminChatReportResponse:
        """신고 기록을 바꾸고 결과 알림을 저장한다(NOTI-REQ-002). 채팅방·요청·지원·차단은 그대로다."""
        report = (
            db.query(ChatReport).filter(ChatReport.id == report_id).populate_existing().with_for_update().one_or_none()
        )
        if report is None:
            db.rollback()
            raise api_error(AppError.CHAT_REPORT_NOT_FOUND, f"id: {report_id}")
        if report.status != ChatReportStatus.PENDING:
            db.rollback()
            raise api_error(AppError.CHAT_REPORT_NOT_REVIEWABLE, f"status: {report.status.value}")
        report.status = result
        report.reviewed_at = utcnow_naive()
        notify_report_reviewed(db, report)
        db.commit()
        db.refresh(report)
        return ChatReportService._to_admin_responses(db, [report])[0]

    @staticmethod
    def _to_admin_responses(db: Session, reports: list[ChatReport]) -> list[AdminChatReportResponse]:
        if not reports:
            return []
        rooms = {r.id: r for r in db.query(ChatRoom).filter(ChatRoom.id.in_({r.room_id for r in reports})).all()}
        user_ids = {r.reporter_id for r in reports} | {r.reported_user_id for r in reports}
        users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}
        question_ids = {r.reason_question_id for r in reports}
        questions = {
            q.id: q.question_text
            for q in db.query(ProposalReportReasonQuestion).filter(ProposalReportReasonQuestion.id.in_(question_ids)).all()
        }
        return [
            AdminChatReportResponse(
                id=report.id,
                room_id=report.room_id,
                proposal_id=rooms[report.room_id].proposal_id,
                reporter_id=report.reporter_id,
                reporter_name=display_name(users.get(report.reporter_id)),
                reported_user_id=report.reported_user_id,
                reported_user_name=display_name(users.get(report.reported_user_id)),
                reason_question_id=report.reason_question_id,
                reason_question_text=questions.get(report.reason_question_id, ""),
                detail_reason=report.detail_reason,
                status=report.status,
                created_at=report.created_at,
                reviewed_at=report.reviewed_at,
            )
            for report in reports
        ]
