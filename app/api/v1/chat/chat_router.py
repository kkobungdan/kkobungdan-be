"""Chat room API endpoints (docs/design-docs/chat-architecture.md "API")."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import SessionLocal, get_db
from app.core.errors import AppError
from app.core.firebase import get_notification_worker
from app.core.openapi import (
    CHAT_MESSAGE_LIST_EXAMPLE,
    CHAT_MESSAGE_SEND_EXAMPLE,
    CHAT_READ_ALL_EXAMPLE,
    CHAT_READ_EXAMPLE,
    CHAT_REPORT_CREATE_EXAMPLE,
    CHAT_ROOM_DETAIL_EXAMPLE,
    CHAT_ROOM_LIST_EXAMPLE,
    CHAT_ROOM_MUTE_EXAMPLE,
    CHAT_ROOM_PIN_EXAMPLE,
    CHAT_ROOM_UNMUTE_EXAMPLE,
    CHAT_ROOM_UNPIN_EXAMPLE,
    CHAT_UNREAD_COUNT_EXAMPLE,
    error_responses,
    success_response,
)
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.chat import (
    ChatMessageListResponse,
    ChatMessageResponse,
    ChatMessageSendRequest,
    ChatReadAllResponse,
    ChatReadRequest,
    ChatReadResponse,
    ChatReportCreateRequest,
    ChatReportResponse,
    ChatRoomDetailResponse,
    ChatRoomListResponse,
    ChatRoomPreferenceResponse,
    ChatUnreadSummaryResponse,
)
from app.schemas.common import ApiResponse
from app.services.chat.chat_message_service import ChatMessageService
from app.services.chat.chat_read_service import ChatReadService
from app.services.chat.chat_report_service import ChatReportService
from app.services.chat.chat_room_service import ChatRoomService, list_rooms
from app.services.notification_outbox import pop_pending_notification_ids


router = APIRouter(prefix="/chat-room", tags=["채팅"])


def _queue_created_notifications(background_tasks: BackgroundTasks, db: Session) -> None:
    """이번 요청에서 저장한 알림(PENDING)을 커밋 이후 발송하도록 예약한다."""
    notification_ids = pop_pending_notification_ids(db)
    if notification_ids:
        background_tasks.add_task(get_notification_worker().flush_pending, SessionLocal, notification_ids)

ROOM_ERRORS = error_responses(
    AppError.INVALID_TOKEN,
    AppError.VALIDATION_ERROR,
    AppError.FORBIDDEN,
    AppError.CHAT_ROOM_NOT_FOUND,
)


@router.get(
    "",
    response_model=ApiResponse[ChatRoomListResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅 목록 조회",
    description=(
        "행님·꼬붕 역할과 관계없이 내가 참여한 모든 채팅방을 조회합니다. 내가 고정한 채팅방(isPinned)이 먼저 오고, "
        "고정한 채팅방끼리와 나머지는 각각 마지막 채팅이 최신인 순서입니다. "
        "채팅이 없는 채팅방은 생성 시각으로 정렬합니다. 목록 조회는 읽음 처리하지 않습니다. "
        "다음 페이지는 응답의 nextCursor를 cursor로 넘겨 조회합니다. "
        "proposalId를 주면 그 요청에 걸린 내 채팅방만 같은 순서·페이지로 조회합니다. 내 채팅방이 없는 요청이면 빈 목록입니다."
    ),
    responses={200: success_response(CHAT_ROOM_LIST_EXAMPLE), **error_responses(AppError.INVALID_TOKEN, AppError.VALIDATION_ERROR)},
)
def list_chat_rooms(
    proposal_id: int | None = Query(None, gt=0, alias="proposalId", description="이 요청의 내 채팅방만 조회"),
    cursor: str | None = Query(None, max_length=200, description="이전 응답의 nextCursor"),
    size: int = Query(20, ge=1, le=50, description="페이지 크기"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomListResponse]:
    return ApiResponse(success=True, data=list_rooms(db, current_user.id, cursor, size, proposal_id=proposal_id), message="Success")


# 고정 경로(/unread-count, /read-all)는 /{room_id}보다 먼저 등록한다.
@router.get(
    "/unread-count",
    response_model=ApiResponse[ChatUnreadSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="안읽음 수 조회",
    description=(
        "행님·꼬붕 역할과 관계없이 내 채팅방별 안읽음 수와 전체 합계를 조회합니다. 안읽음이 있는 채팅방만 담습니다. "
        "종료된 채팅방과 차단한 상대의 채팅방도 포함합니다. 합계는 앱 아이콘 배지 계산에 씁니다."
    ),
    responses={200: success_response(CHAT_UNREAD_COUNT_EXAMPLE), **error_responses(AppError.INVALID_TOKEN)},
)
def get_unread_count(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatUnreadSummaryResponse]:
    return ApiResponse(success=True, data=ChatReadService.unread_summary(db, current_user.id), message="Success")


@router.post(
    "/read-all",
    response_model=ApiResponse[ChatReadAllResponse],
    status_code=status.HTTP_200_OK,
    summary="전체 읽음",
    description=(
        "역할과 관계없이 내 모든 채팅방을 요청 시점의 마지막 채팅까지 읽음 처리합니다. 그 뒤에 저장된 채팅은 읽지 않습니다. "
        "이미 더 뒤까지 읽은 채팅방은 그대로 두고, 상대방의 읽음 위치는 바꾸지 않습니다."
    ),
    responses={200: success_response(CHAT_READ_ALL_EXAMPLE), **error_responses(AppError.INVALID_TOKEN)},
)
def read_all_chat_rooms(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatReadAllResponse]:
    return ApiResponse(success=True, data=ChatReadService.read_all(db, current_user.id), message="Success")


@router.get(
    "/{room_id}",
    response_model=ApiResponse[ChatRoomDetailResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅방 상세 조회",
    description=(
        "채팅방 참여자(행님, 꼬붕)가 채팅방 상태와 요청·지원 상태, 읽음 위치, 내 고정·알림 끄기 여부, 차단 여부(blockStatus)를 조회합니다. "
        "참여자가 아니면 403입니다."
    ),
    responses={200: success_response(CHAT_ROOM_DETAIL_EXAMPLE), **ROOM_ERRORS},
)
def get_chat_room(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomDetailResponse]:
    return ApiResponse(success=True, data=ChatRoomService.get_detail(db, room_id, current_user.id), message="Success")


@router.get(
    "/{room_id}/messages",
    response_model=ApiResponse[ChatMessageListResponse],
    status_code=status.HTTP_200_OK,
    summary="채팅 조회",
    description=(
        "채팅을 저장 순서(seq 오름차순)로 조회합니다. 기본은 최근 30개, beforeSeq를 주면 그보다 앞선 30개, "
        "afterSeq를 주면 그 뒤의 채팅(최대 100개, 재연결 후 놓친 채팅 복구)입니다. 둘은 함께 쓸 수 없습니다. "
        "시스템 채팅의 내용은 보는 사람에 맞는 문구입니다."
    ),
    responses={200: success_response(CHAT_MESSAGE_LIST_EXAMPLE), **ROOM_ERRORS},
)
def list_chat_messages(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    before_seq: int | None = Query(None, ge=1, alias="beforeSeq", description="이 순번보다 앞선 채팅"),
    after_seq: int | None = Query(None, ge=0, alias="afterSeq", description="이 순번 뒤의 채팅"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatMessageListResponse]:
    data = ChatMessageService.list_messages(db, room_id, current_user.id, before_seq=before_seq, after_seq=after_seq)
    return ApiResponse(success=True, data=data, message="Success")


@router.post(
    "/{room_id}/messages",
    response_model=ApiResponse[ChatMessageResponse],
    status_code=status.HTTP_201_CREATED,
    summary="채팅 전송",
    description=(
        "ACTIVE 채팅방에 텍스트 채팅을 보냅니다. 같은 clientMessageId로 다시 보내면 처음 저장된 채팅으로 응답하고 "
        "한 번만 저장합니다. 같은 clientMessageId로 내용이나 채팅방이 다르면 409입니다. "
        "INACTIVE·CLOSED 채팅방이나 차단 중이면 409 CHAT_ROOM_NOT_SENDABLE입니다."
    ),
    responses={
        201: success_response(CHAT_MESSAGE_SEND_EXAMPLE),
        **error_responses(
            AppError.INVALID_TOKEN,
            AppError.VALIDATION_ERROR,
            AppError.FORBIDDEN,
            AppError.CHAT_ROOM_NOT_FOUND,
            AppError.CHAT_MESSAGE_ID_CONFLICT,
            AppError.CHAT_ROOM_NOT_SENDABLE,
        ),
    },
)
def send_chat_message(
    request: ChatMessageSendRequest,
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatMessageResponse]:
    return ApiResponse(success=True, data=ChatMessageService.send(db, room_id, current_user.id, request), message="Success")


@router.post(
    "/{room_id}/read",
    response_model=ApiResponse[ChatReadResponse],
    status_code=status.HTTP_200_OK,
    summary="읽음 처리",
    description=(
        "채팅방에 들어갔거나 보고 있는 중에 받은 채팅을 seq까지 읽음 처리합니다. 읽음 위치는 뒤로만 움직여서, "
        "이미 읽은 위치와 같거나 앞선 seq도 성공으로 응답하고 위치를 유지합니다. 채팅방에 없는 seq는 400 CHAT_READ_SEQ_INVALID입니다. "
        "채팅방 상태나 차단과 관계없이 읽을 수 있습니다."
    ),
    responses={200: success_response(CHAT_READ_EXAMPLE), **ROOM_ERRORS, **error_responses(AppError.CHAT_READ_SEQ_INVALID)},
)
def read_chat_room(
    request: ChatReadRequest,
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatReadResponse]:
    return ApiResponse(success=True, data=ChatReadService.read(db, room_id, current_user.id, request.seq), message="Success")


# ------------------------------------------------------------------ 채팅방 메뉴 (CHAT-REQ-032~034)

PREFERENCE_DESCRIPTION = (
    "나에게만 적용되고 상대방에게는 영향이 없습니다. 같은 요청을 반복해도 성공합니다. "
    "채팅방 상태(ACTIVE·INACTIVE·CLOSED)나 차단과 관계없이 바꿀 수 있고, 채팅방 version은 오르지 않으며 실시간 이벤트도 없습니다."
)


def _preference_route(summary: str, description: str, example: dict):
    return {
        "response_model": ApiResponse[ChatRoomPreferenceResponse],
        "status_code": status.HTTP_200_OK,
        "summary": summary,
        "description": f"{description} {PREFERENCE_DESCRIPTION}",
        "responses": {200: success_response(example), **ROOM_ERRORS},
    }


@router.put("/{room_id}/pin", **_preference_route("채팅방 상단 고정", "채팅방을 채팅 목록 맨 위에 고정합니다. 고정 개수 제한은 없습니다.", CHAT_ROOM_PIN_EXAMPLE))
def pin_chat_room(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomPreferenceResponse]:
    return ApiResponse(success=True, data=ChatRoomService.set_pinned(db, room_id, current_user.id, True), message="Success")


@router.delete("/{room_id}/pin", **_preference_route("채팅방 고정 해제", "채팅방 고정을 풉니다.", CHAT_ROOM_UNPIN_EXAMPLE))
def unpin_chat_room(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomPreferenceResponse]:
    return ApiResponse(success=True, data=ChatRoomService.set_pinned(db, room_id, current_user.id, False), message="Success")


@router.put(
    "/{room_id}/mute",
    **_preference_route(
        "채팅방 알림 끄기",
        "이 채팅방에서 상대가 보낸 일반 채팅의 푸시를 보내지 않습니다. 시스템 채팅(임무 안내) 푸시, 안읽음 수, 배지, 실시간 이벤트는 그대로입니다.",
        CHAT_ROOM_MUTE_EXAMPLE,
    ),
)
def mute_chat_room(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomPreferenceResponse]:
    return ApiResponse(success=True, data=ChatRoomService.set_muted(db, room_id, current_user.id, True), message="Success")


@router.delete("/{room_id}/mute", **_preference_route("채팅방 알림 켜기", "이 채팅방의 채팅 푸시를 다시 받습니다.", CHAT_ROOM_UNMUTE_EXAMPLE))
def unmute_chat_room(
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatRoomPreferenceResponse]:
    return ApiResponse(success=True, data=ChatRoomService.set_muted(db, room_id, current_user.id, False), message="Success")


@router.post(
    "/{room_id}/reports",
    response_model=ApiResponse[ChatReportResponse],
    status_code=status.HTTP_201_CREATED,
    summary="채팅방 신고",
    description=(
        "채팅방 참여자가 상대방을 신고합니다. 사유는 GET /v1/chat-report-reasons 목록에서 고릅니다. "
        "requiresDetail 사유(기타)는 detailReason이 필수이고, detailReason은 공백일 수 없으며 500자 이하입니다. "
        "같은 채팅방에 내 처리 대기 신고가 있으면 409 DUPLICATE_CHAT_REPORT입니다. "
        "신고해도 채팅방 상태와 채팅 전송은 그대로입니다. 신고한 사람에게 접수 알림(chat_report_received)을 보내고, "
        "상대에게는 알리지 않습니다."
    ),
    responses={
        201: success_response(CHAT_REPORT_CREATE_EXAMPLE),
        **error_responses(
            AppError.INVALID_TOKEN,
            AppError.VALIDATION_ERROR,
            AppError.FORBIDDEN,
            AppError.CHAT_ROOM_NOT_FOUND,
            AppError.DUPLICATE_CHAT_REPORT,
        ),
    },
)
def report_chat_room(
    request: ChatReportCreateRequest,
    background_tasks: BackgroundTasks,
    room_id: int = Path(..., gt=0, description="채팅방 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[ChatReportResponse]:
    report = ChatReportService.create(db, room_id, current_user.id, request)
    _queue_created_notifications(background_tasks, db)
    return ApiResponse(success=True, data=report, message="신고가 접수되었습니다.")
