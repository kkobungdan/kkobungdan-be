"""User account endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.openapi import (
    USER_ALARM_EXAMPLE,
    USER_BLOCK_EXAMPLE,
    USER_BLOCK_LIST_EXAMPLE,
    USER_DETAIL_EXAMPLE,
    USER_FCM_TOKEN_EXAMPLE,
    USER_NAME_EXAMPLE,
    USER_WITHDRAWAL_REASONS_EXAMPLE,
    USER_WITHDRAWAL_EXAMPLE,
    error_responses,
    no_content_response,
    success_response,
)
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.user import (
    ApiResponse,
    UserAlarmRequest,
    UserDetailResponse,
    UserFcmTokenRequest,
    UserNameUpdateRequest,
    UserWithdrawalReasonQuestionResponse,
    UserWithdrawalRequest,
    UserWithdrawalResponse,
)
from app.schemas.user_block import BlockedUserResponse
from app.services.user_auth.user_block_service import UserBlockService
from app.services.user_auth.user_profile_service import UserProfileService
from app.services.user_auth.user_withdrawal_service import UserWithdrawalService


router = APIRouter(prefix="/user", tags=["사용자"])


@router.get(
    "/detail",
    response_model=ApiResponse[UserDetailResponse],
    summary="내 정보 조회",
    description="현재 로그인한 사용자의 상세 정보를 조회합니다.",
    responses={
        200: success_response(USER_DETAIL_EXAMPLE),
        **error_responses(AppError.INVALID_TOKEN, AppError.USER_NOT_FOUND),
    },
)
def get_user_detail(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = UserProfileService.get_user_detail(db, current_user)
    return {"success": True, "data": data.model_dump(by_alias=True)}


@router.patch(
    "/alarm",
    summary="알림 설정 변경",
    description="현재 사용자의 알림 수신 여부를 변경합니다.",
    responses={
        200: success_response(USER_ALARM_EXAMPLE),
        **error_responses(AppError.INVALID_TOKEN, AppError.VALIDATION_ERROR, AppError.USER_NOT_FOUND),
    },
)
def update_alarm(
    payload: UserAlarmRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    UserProfileService.update_alarm(db, current_user, payload.alarm_enabled)
    return {"success": True, "data": None, "message": "알람 설정이 업데이트되었습니다."}


@router.patch(
    "/name",
    summary="닉네임 변경",
    description="현재 사용자의 닉네임을 변경합니다.",
    responses={
        200: success_response(USER_NAME_EXAMPLE),
        **error_responses(AppError.INVALID_TOKEN, AppError.VALIDATION_ERROR, AppError.USER_NOT_FOUND),
    },
)
def update_name(
    payload: UserNameUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    UserProfileService.update_name(db, current_user, payload.name)
    return {"success": True, "data": None, "message": "닉네임이 업데이트되었습니다."}


@router.patch(
    "/fcm-token",
    summary="FCM 토큰 저장",
    description="현재 사용자의 FCM 토큰을 저장하거나 갱신합니다.",
    responses={
        200: success_response(USER_FCM_TOKEN_EXAMPLE),
        **error_responses(AppError.INVALID_TOKEN, AppError.VALIDATION_ERROR, AppError.USER_NOT_FOUND),
    },
)
def update_fcm_token(
    payload: UserFcmTokenRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    UserProfileService.update_fcm_token(db, current_user, payload.fcm_token)
    return {"success": True, "data": None, "message": "FCM 토큰이 업데이트되었습니다."}


@router.get(
    "/withdrawal-reasons",
    response_model=ApiResponse[list[UserWithdrawalReasonQuestionResponse]],
    summary="회원 탈퇴 사유 조회",
    description="회원 탈퇴 화면에 표시할 활성 탈퇴 사유를 조회합니다.",
    responses={
        200: success_response(USER_WITHDRAWAL_REASONS_EXAMPLE),
        **error_responses(AppError.INVALID_TOKEN),
    },
)
def list_withdrawal_reasons(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _ = current_user
    return ApiResponse(success=True, data=UserWithdrawalService.list_reason_questions(db), message="Success")


@router.delete(
    "",
    response_model=ApiResponse[UserWithdrawalResponse],
    summary="회원 탈퇴",
    description="현재 사용자의 개인정보를 삭제합니다. 탈퇴 사유는 필수이고, 해당 사유의 `requiresDetail`이 `true`(기타)이면 상세 사유도 필수입니다. 종결되지 않은 요청, 지원, 임무 또는 환불이 있으면 탈퇴할 수 없습니다. 입금 확인 대기(`HOLDING`) 요청도 차단 대상이며, 대기 중인 지원(`WAITING`)만 탈퇴와 함께 자동 취소됩니다.",
    responses={
        200: success_response(USER_WITHDRAWAL_EXAMPLE),
        **error_responses(
            AppError.INVALID_TOKEN,
            AppError.VALIDATION_ERROR,
            AppError.USER_NOT_FOUND,
            AppError.USER_WITHDRAWAL_BLOCKED,
        ),
    },
)
def withdraw_user(
    payload: UserWithdrawalRequest = Body(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    withdrawal = UserWithdrawalService.withdraw_user(db, current_user, payload)
    return ApiResponse(success=True, data=withdrawal, message="회원 탈퇴가 완료되었습니다.")


# ------------------------------------------------------------------ 차단 (CHAT-REQ-035, docs/product-specs/user-block.md)

BLOCK_EFFECT = (
    "한쪽이라도 차단하면 두 사람 사이의 모든 채팅방에서 양쪽 모두 채팅을 보낼 수 없고(409 CHAT_ROOM_NOT_SENDABLE), "
    "새 지원(403 OFFER_BLOCKED)과 대기 지원 매칭(403 OFFER_MATCH_BLOCKED)이 거부됩니다. "
    "채팅방·요청·지원은 목록에서 숨기지 않고, 진행 중인 임무의 완료·분쟁·정산은 그대로입니다. "
    "차단·해제는 두 사람 사이의 채팅방마다 chat.room.updated(blockStatus)로 양쪽에 실시간 전달됩니다."
)


@router.get(
    "/blocks",
    response_model=ApiResponse[list[BlockedUserResponse]],
    summary="차단 목록 조회",
    description="내가 차단한 사용자를 최근에 차단한 순서로 조회합니다. 탈퇴한 사용자는 이름이 '탈퇴한 사용자'이고 해제할 수 있습니다. 나를 차단한 사람은 나오지 않습니다.",
    responses={200: success_response(USER_BLOCK_LIST_EXAMPLE), **error_responses(AppError.INVALID_TOKEN)},
)
def list_blocked_users(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[BlockedUserResponse]]:
    return ApiResponse(success=True, data=UserBlockService.list_blocked(db, current_user.id), message="Success")


@router.post(
    "/{user_id}/block",
    response_model=ApiResponse[BlockedUserResponse],
    status_code=status.HTTP_200_OK,
    summary="사용자 차단",
    description=f"사용자를 차단합니다. 이미 차단했어도 성공하고 처음 차단한 시각을 유지합니다. 상대에게 알리지 않습니다. {BLOCK_EFFECT}",
    responses={
        200: success_response(USER_BLOCK_EXAMPLE),
        **error_responses(
            AppError.INVALID_TOKEN,
            AppError.VALIDATION_ERROR,
            AppError.SELF_BLOCK_NOT_ALLOWED,
            AppError.BLOCK_TARGET_NOT_FOUND,
        ),
    },
)
def block_user(
    user_id: str = Path(..., min_length=1, max_length=36, description="차단할 사용자 ID (채팅방 partnerId)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[BlockedUserResponse]:
    return ApiResponse(success=True, data=UserBlockService.block(db, current_user.id, user_id), message="Success")


@router.delete(
    "/{user_id}/block",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="사용자 차단 해제",
    description="내가 한 차단을 해제합니다. 차단하지 않았거나 없는(탈퇴한) 사용자여도 성공합니다. 상대도 나를 차단했다면 그 차단은 그대로입니다.",
    responses={204: no_content_response(), **error_responses(AppError.INVALID_TOKEN, AppError.VALIDATION_ERROR)},
)
def unblock_user(
    user_id: str = Path(..., min_length=1, max_length=36, description="차단을 해제할 사용자 ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    UserBlockService.unblock(db, current_user.id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
