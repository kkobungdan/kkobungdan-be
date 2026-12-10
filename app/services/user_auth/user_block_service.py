"""사용자 차단·해제·차단 목록 (docs/product-specs/user-block.md, CHAT-REQ-035).

차단 여부 조회는 `app/services/chat/blocking.py`가 한다. 여기서는 기록만 바꾸고, 두 사람 사이의 채팅방에는
`ChatLifecycle`로 실시간 이벤트를 남긴다. 같은 트랜잭션이라 기록과 이벤트가 함께 성공하거나 함께 실패한다.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError, api_error
from app.models.user import User
from app.models.user_block import UserBlock
from app.schemas.user_block import BlockedUserResponse
from app.services.chat.chat_lifecycle import ChatLifecycle
from app.services.chat.chat_room_service import display_name


class UserBlockService:
    @staticmethod
    def block(db: Session, blocker_id: str, target_id: str) -> BlockedUserResponse:
        """차단한다. 이미 차단했으면 처음 차단 시각 그대로 성공한다."""
        if blocker_id == target_id:
            raise api_error(AppError.SELF_BLOCK_NOT_ALLOWED)
        target = db.query(User).filter(User.id == target_id, User.deleted.is_(False)).one_or_none()
        if target is None:
            raise api_error(AppError.BLOCK_TARGET_NOT_FOUND)

        # 채팅방을 먼저 잠그고 차단 기록을 바꾼다(채팅 전송과 같은 잠금 순서).
        rooms = ChatLifecycle.lock_rooms_between(db, blocker_id, target_id)
        existing = UserBlockService._find(db, blocker_id, target_id)
        if existing is None:
            existing = UserBlock(blocker_id=blocker_id, blocked_id=target_id)
            db.add(existing)
            try:
                db.flush()
            except IntegrityError:
                # 같은 차단이 동시에 들어와 다른 요청이 먼저 저장했다. 그 기록으로 응답한다.
                db.rollback()
                existing = UserBlockService._find(db, blocker_id, target_id)
                if existing is None:
                    raise
                return UserBlockService._response(target, existing)
            ChatLifecycle.on_block_changed(db, rooms)
        db.commit()
        db.refresh(existing)
        return UserBlockService._response(target, existing)

    @staticmethod
    def unblock(db: Session, blocker_id: str, target_id: str) -> None:
        """해제한다. 차단하지 않았거나 없는(탈퇴한) 사용자여도 성공이다."""
        rooms = ChatLifecycle.lock_rooms_between(db, blocker_id, target_id)
        # DELETE는 최신 커밋 값을 대상으로 하므로 잠금을 기다린 뒤에도 방금 생긴 차단을 지운다.
        deleted = (
            db.query(UserBlock)
            .filter(UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == target_id)
            .delete(synchronize_session=False)
        )
        if deleted:
            ChatLifecycle.on_block_changed(db, rooms)
        db.commit()

    @staticmethod
    def list_blocked(db: Session, blocker_id: str) -> list[BlockedUserResponse]:
        """내가 차단한 사용자를 최근에 차단한 순서로. 탈퇴한 사용자도 해제할 수 있게 보여준다."""
        rows = (
            db.query(UserBlock, User)
            .outerjoin(User, User.id == UserBlock.blocked_id)
            .filter(UserBlock.blocker_id == blocker_id)
            .order_by(UserBlock.created_at.desc(), UserBlock.id.desc())
            .all()
        )
        return [
            BlockedUserResponse(user_id=block.blocked_id, name=display_name(user), blocked_at=block.created_at)
            for block, user in rows
        ]

    @staticmethod
    def _find(db: Session, blocker_id: str, target_id: str) -> UserBlock | None:
        # 없는 행을 잠그는 조회는 범위 잠금을 걸어 동시 차단끼리 교착할 수 있다. 일반 조회로 읽고,
        # 그 사이 다른 요청이 저장했으면 유니크 제약(uk_user_blocks_blocker_blocked)이 막는다.
        return (
            db.query(UserBlock)
            .filter(UserBlock.blocker_id == blocker_id, UserBlock.blocked_id == target_id)
            .one_or_none()
        )

    @staticmethod
    def _response(target: User, block: UserBlock) -> BlockedUserResponse:
        return BlockedUserResponse(user_id=target.id, name=display_name(target), blocked_at=block.created_at)
