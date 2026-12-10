"""채팅 신고 사유 API (CHAT-REQ-034). 게시글 신고 사유와 같은 목록이다."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.openapi import REPORT_REASONS_EXAMPLE, error_responses, success_response
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.common import ApiResponse
from app.schemas.proposal_report import ProposalReportReasonQuestionResponse
from app.services.chat.chat_report_service import ChatReportService

router = APIRouter(prefix="/chat-report-reasons", tags=["채팅"])


@router.get(
    "",
    response_model=ApiResponse[list[ProposalReportReasonQuestionResponse]],
    status_code=status.HTTP_200_OK,
    summary="채팅 신고 사유 조회",
    description=(
        "채팅방 신고 화면에 표시할 활성 신고 사유를 표시 순서대로 조회합니다. 게시글 신고 사유(GET /v1/proposal-report-reasons)와 같은 목록입니다. "
        "requiresDetail이 true인 사유(기타)는 신고할 때 detailReason이 필수입니다."
    ),
    responses={200: success_response(REPORT_REASONS_EXAMPLE), **error_responses(AppError.INVALID_TOKEN)},
)
def list_chat_report_reasons(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ApiResponse[list[ProposalReportReasonQuestionResponse]]:
    _ = current_user
    return ApiResponse(success=True, data=ChatReportService.list_reason_questions(db), message="Success")
