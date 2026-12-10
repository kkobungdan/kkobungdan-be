"""관리자 채팅 조회 API (CHAT-REQ-002, docs/design-docs/chat-architecture.md "API"). 조회 전용이다."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.errors import AppError
from app.core.firebase import get_notification_worker
from app.core.openapi import (
    ADMIN_CHAT_MESSAGE_LIST_EXAMPLE,
    ADMIN_CHAT_REPORT_ACCEPTED_EXAMPLE,
    ADMIN_CHAT_REPORT_PAGE_EXAMPLE,
    ADMIN_CHAT_REPORT_REJECTED_EXAMPLE,
    ADMIN_CHAT_ROOM_LIST_EXAMPLE,
    error_responses,
    success_response,
)
from app.core.security import require_admin
from app.models.chat_report import ChatReportStatus
from app.schemas.chat import AdminChatMessageListResponse, AdminChatReportResponse, AdminChatRoomResponse
from app.schemas.common import ApiResponse, PageResponse
from app.services.chat.chat_admin_service import ChatAdminService
from app.services.chat.chat_report_service import ChatReportService
from app.services.notification_outbox import pop_pending_notification_ids

router = APIRouter(
    prefix="/admin/chat-room",
    tags=["관리자"],
    dependencies=[Depends(require_admin)],
    responses=error_responses(AppError.INVALID_TOKEN, AppError.FORBIDDEN),
)


@router.get(
    "",
    response_model=ApiResponse[list[AdminChatRoomResponse]],
    status_code=status.HTTP_200_OK,
    summary="요청의 채팅방 조회 (관리자 전용)",
    description="요청 하나에 지원한 꼬붕마다 있는 채팅방을 조회합니다. 참여자 양쪽의 읽음 위치를 함께 보여주며, 조회는 읽음 상태를 바꾸지 않습니다.",
    responses={200: success_response(ADMIN_CHAT_ROOM_LIST_EXAMPLE), **error_responses(AppError.VALIDATION_ERROR)},
)
def list_admin_chat_rooms(
    proposal_id: int = Query(..., gt=0, alias="proposalId", description="요청 ID"),
    db: Session = Depends(get_db),
) -> ApiResponse[list[AdminChatRoomResponse]]:
    return ApiResponse(success=True, data=ChatAdminService.list_rooms(db, proposal_id), message="Success")


@router.get(
    "/{room_id}/messages",
    response_model=ApiResponse[AdminChatMessageListResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅 조회 (관리자 전용)",
    description=(
        "채팅방의 채팅을 저장 순서로 조회합니다. 페이지 규칙은 참여자 조회와 같습니다(기본 최근 30개, beforeSeq, afterSeq). "
        "시스템 채팅은 행님에게 보이는 문구(content)와 꼬붕에게 보이는 문구(runnerContent)를 함께 보여줍니다. "
        "관리자는 채팅을 보낼 수 없고, 조회는 참여자의 읽음 상태를 바꾸지 않습니다."
    ),
    responses={
        200: success_response(ADMIN_CHAT_MESSAGE_LIST_EXAMPLE),
        **error_responses(AppError.VALIDATION_ERROR, AppError.CHAT_ROOM_NOT_FOUND),
    },
)
def list_admin_chat_messages(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    before_seq: int | None = Query(None, ge=1, alias="beforeSeq", description="이 순번보다 앞선 채팅"),
    after_seq: int | None = Query(None, ge=0, alias="afterSeq", description="이 순번 뒤의 채팅"),
    db: Session = Depends(get_db),
) -> ApiResponse[AdminChatMessageListResponse]:
    data = ChatAdminService.list_messages(db, room_id, before_seq=before_seq, after_seq=after_seq)
    return ApiResponse(success=True, data=data, message="Success")


# ------------------------------------------------------------------ 채팅 신고 (CHAT-REQ-034)

report_router = APIRouter(
    prefix="/admin/chat-reports",
    tags=["관리자"],
    dependencies=[Depends(require_admin)],
    responses=error_responses(AppError.INVALID_TOKEN, AppError.FORBIDDEN),
)


@report_router.get(
    "",
    response_model=ApiResponse[PageResponse[AdminChatReportResponse]],
    status_code=status.HTTP_200_OK,
    summary="채팅 신고 목록 조회 (관리자 전용)",
    description=(
        "채팅방 신고를 오래된 접수 순으로 조회합니다. roomId로 관리자 채팅 조회를 열어 대화를 확인합니다. "
        "proposalId를 주면 그 요청의 채팅방에서 들어온 신고만 돌려줍니다."
    ),
    responses={200: success_response(ADMIN_CHAT_REPORT_PAGE_EXAMPLE), **error_responses(AppError.VALIDATION_ERROR)},
)
def list_chat_reports(
    report_status: ChatReportStatus | None = Query(None, alias="status", description="이 상태의 신고만"),
    proposal_id: int | None = Query(None, gt=0, alias="proposalId", description="이 요청의 채팅방에서 들어온 신고만"),
    keyword: str | None = Query(None, description="신고 ID·요청 ID·신고자 ID·사유·상세 사유 검색"),
    page: int = Query(0, ge=0),
    size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> ApiResponse[PageResponse[AdminChatReportResponse]]:
    data = ChatReportService.list_reports(db, report_status, page, size, proposal_id, keyword)
    return ApiResponse(success=True, data=data)


REVIEW_DESCRIPTION = (
    "처리 대기(PENDING) 신고만 처리할 수 있습니다. 채팅방·요청·지원·차단은 바꾸지 않습니다. "
    "승인하면 신고한 사람에게 처리 완료(chat_report_accepted), 신고당한 사람에게 경고(chat_report_warning) 알림을 보내고, "
    "반려하면 신고한 사람에게만 검토 완료(chat_report_rejected) 알림을 보냅니다."
)


def _queue_created_notifications(background_tasks: BackgroundTasks, db: Session) -> None:
    """이번 요청에서 저장한 알림(PENDING)을 커밋 이후 발송하도록 예약한다."""
    notification_ids = pop_pending_notification_ids(db)
    if notification_ids:
        background_tasks.add_task(get_notification_worker().flush_pending, SessionLocal, notification_ids)


@report_router.post(
    "/{report_id}/accept",
    response_model=ApiResponse[AdminChatReportResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅 신고 승인 (관리자 전용)",
    description=REVIEW_DESCRIPTION,
    responses={
        200: success_response(ADMIN_CHAT_REPORT_ACCEPTED_EXAMPLE),
        **error_responses(AppError.VALIDATION_ERROR, AppError.CHAT_REPORT_NOT_FOUND, AppError.CHAT_REPORT_NOT_REVIEWABLE),
    },
)
def accept_chat_report(
    background_tasks: BackgroundTasks,
    report_id: int = Path(..., gt=0, description="신고 ID"),
    db: Session = Depends(get_db),
) -> ApiResponse[AdminChatReportResponse]:
    report = ChatReportService.accept(db, report_id)
    _queue_created_notifications(background_tasks, db)
    return ApiResponse(success=True, data=report, message="신고가 승인되었습니다.")


@report_router.post(
    "/{report_id}/reject",
    response_model=ApiResponse[AdminChatReportResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅 신고 반려 (관리자 전용)",
    description=REVIEW_DESCRIPTION,
    responses={
        200: success_response(ADMIN_CHAT_REPORT_REJECTED_EXAMPLE),
        **error_responses(AppError.VALIDATION_ERROR, AppError.CHAT_REPORT_NOT_FOUND, AppError.CHAT_REPORT_NOT_REVIEWABLE),
    },
)
def reject_chat_report(
    background_tasks: BackgroundTasks,
    report_id: int = Path(..., gt=0, description="신고 ID"),
    db: Session = Depends(get_db),
) -> ApiResponse[AdminChatReportResponse]:
    report = ChatReportService.reject(db, report_id)
    _queue_created_notifications(background_tasks, db)
    return ApiResponse(success=True, data=report, message="신고가 반려되었습니다.")
