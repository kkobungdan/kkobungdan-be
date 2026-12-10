"""채팅 실시간 이벤트 (`GET /v1/chat/ws`, docs/design-docs/chat-architecture.md "실시간").

서버가 보내는 이벤트를 이 모델로 만들고, 같은 모델을 OpenAPI `components/schemas`에 싣는다.
그래서 문서와 실제 이벤트가 같은 정의를 쓴다.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.chat import ChatRoomStatus, ChatRoomStatusReason
from app.models.offer import OfferStatus
from app.models.proposal import ProposalStatus
from app.schemas.chat import ChatMessageResponse
from app.services.chat.blocking import BlockStatus

MESSAGE_CREATED = "chat.message.created"
ROOM_UPDATED = "chat.room.updated"
READ_UPDATED = "chat.read.updated"
UNREAD_UPDATED = "chat.unread.updated"
PING = "ping"


def _type_field(value: str):
    # Literal은 `const`로 나온다. `const`를 모르는 생성기를 위해 값 1개짜리 `enum`도 함께 싣는다.
    return Field(..., description="이벤트 종류. 이 이벤트에서는 항상 같은 값", json_schema_extra={"enum": [value]})


class ChatMessageCreatedEvent(BaseModel):
    """채팅(일반·시스템)이 저장됐다. 두 참여자에게 보낸다. 시스템 채팅 문구는 받는 사람 기준이다."""

    type: Literal["chat.message.created"] = _type_field(MESSAGE_CREATED)
    room_id: int = Field(..., serialization_alias="roomId")
    message: ChatMessageResponse = Field(..., description="채팅 조회 응답과 같은 형식. `message.roomId`도 있다")

    model_config = ConfigDict(populate_by_name=True)


class ChatRoomUpdatedEvent(BaseModel):
    """채팅방 상태·`statusReason`·요청·지원 상태·차단이 바뀌었다. 두 참여자에게 보낸다."""

    type: Literal["chat.room.updated"] = _type_field(ROOM_UPDATED)
    room_id: int = Field(..., serialization_alias="roomId")
    status: ChatRoomStatus
    status_reason: ChatRoomStatusReason | None = Field(
        ..., serialization_alias="statusReason", description="채팅방 상태의 이유. 없으면 null(키는 항상 있다)"
    )
    proposal_status: ProposalStatus = Field(..., serialization_alias="proposalStatus")
    offer_status: OfferStatus = Field(..., serialization_alias="offerStatus")
    block_status: BlockStatus = Field(
        ...,
        serialization_alias="blockStatus",
        description="받는 사람 기준 차단 여부. 차단·해제하면 두 사람 사이의 모든 채팅방에 이 이벤트가 간다",
    )
    version: int = Field(..., description="채팅방 순서 값. 이미 받은 값보다 작으면 버린다")

    model_config = ConfigDict(populate_by_name=True)


class ChatReadUpdatedEvent(BaseModel):
    """상대방의 읽음 위치가 앞으로 움직였다. 상대방(읽지 않은 쪽)에게 보낸다."""

    type: Literal["chat.read.updated"] = _type_field(READ_UPDATED)
    room_id: int = Field(..., serialization_alias="roomId")
    last_read_seq: int = Field(..., serialization_alias="lastReadSeq", description="상대방이 마지막으로 읽은 채팅 seq")
    version: int = Field(..., description="채팅방 순서 값. 이미 받은 값보다 작으면 버린다")

    model_config = ConfigDict(populate_by_name=True)


class ChatUnreadUpdatedEvent(BaseModel):
    """내 안읽음 수가 바뀌었다. 새 채팅을 받은 쪽과 읽은 사람 본인에게 보낸다."""

    type: Literal["chat.unread.updated"] = _type_field(UNREAD_UPDATED)
    room_id: int = Field(..., serialization_alias="roomId")
    unread_count: int = Field(..., serialization_alias="unreadCount", description="이 채팅방의 내 안읽음 수")
    total_unread_count: int = Field(..., serialization_alias="totalUnreadCount", description="모든 채팅방의 내 안읽음 수 합계")

    model_config = ConfigDict(populate_by_name=True)


class ChatPingEvent(BaseModel):
    """연결 유지용. 30초마다 보낸다. 앱은 답하지 않는다."""

    type: Literal["ping"] = _type_field(PING)


#: OpenAPI에 싣는 이벤트 모델 (`type` 값 → 모델)
CHAT_REALTIME_EVENTS: dict[str, type[BaseModel]] = {
    MESSAGE_CREATED: ChatMessageCreatedEvent,
    ROOM_UPDATED: ChatRoomUpdatedEvent,
    READ_UPDATED: ChatReadUpdatedEvent,
    UNREAD_UPDATED: ChatUnreadUpdatedEvent,
    PING: ChatPingEvent,
}
