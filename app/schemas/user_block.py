"""사용자 차단 API 스키마 (docs/product-specs/user-block.md, CHAT-REQ-035)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class BlockedUserResponse(BaseModel):
    """내가 차단한 사용자."""

    user_id: str = Field(..., serialization_alias="userId")
    name: str = Field(..., description="이름. 탈퇴했으면 '탈퇴한 사용자'")
    blocked_at: datetime = Field(..., serialization_alias="blockedAt", description="처음 차단한 시각. 다시 차단해도 바뀌지 않는다")

    model_config = ConfigDict(populate_by_name=True)
