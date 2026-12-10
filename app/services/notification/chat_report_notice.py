"""채팅 신고 알림 (NOTI-REQ-002). 신고·처리 트랜잭션에 저장하고 라우터가 커밋 후 발송한다.

신고당한 사람이 신고자나 채팅방을 알 수 없게 채팅방·요청 ID는 담지 않는다.
"""
from sqlalchemy.orm import Session

from app.models.chat_report import ChatReport, ChatReportStatus
from app.models.notification import Notification, NotificationStatus, NotificationType
from app.models.user import User
from app.services.notification_outbox import track_created_notification


_COPY = {
    NotificationType.CHAT_REPORT_RECEIVED: ("신고 접수 완료", "신고가 접수되었어요. 검토 후 결과를 알려드릴게요."),
    NotificationType.CHAT_REPORT_ACCEPTED: ("신고 처리 완료", "운영 정책 위반이 확인되어 필요한 조치를 진행했어요."),
    NotificationType.CHAT_REPORT_REJECTED: ("신고 검토 완료", "신고 내용을 검토했으나 운영 정책 위반이 확인되지 않았어요."),
    NotificationType.CHAT_REPORT_WARNING: (
        "채팅 이용 경고",
        "운영 정책에 위반되는 채팅이 확인되었어요. 반복될 경우 서비스 이용이 제한될 수 있어요.",
    ),
}


def notify_report_received(db: Session, report: ChatReport) -> None:
    """신고한 사람에게만 접수를 알린다. 신고당한 사람에게는 알리지 않는다."""
    _notify(db, report, report.reporter_id, NotificationType.CHAT_REPORT_RECEIVED)


def notify_report_reviewed(db: Session, report: ChatReport) -> None:
    """승인은 신고한 사람에게 처리 완료, 신고당한 사람에게 경고. 반려는 신고한 사람에게만 알린다."""
    if report.status == ChatReportStatus.ACCEPTED:
        _notify(db, report, report.reporter_id, NotificationType.CHAT_REPORT_ACCEPTED)
        _notify(db, report, report.reported_user_id, NotificationType.CHAT_REPORT_WARNING)
    elif report.status == ChatReportStatus.REJECTED:
        _notify(db, report, report.reporter_id, NotificationType.CHAT_REPORT_REJECTED)


def _notify(db: Session, report: ChatReport, user_id: str, kind: NotificationType) -> None:
    user = db.get(User, user_id)
    if user is None or user.deleted:
        return  # 탈퇴한 사람에게는 저장하지 않는다
    title, body = _COPY[kind]
    notice = Notification(
        user_id=user_id,
        notification_type=kind,
        title=title,
        body=body,
        related_entity_type="chat_report",
        related_entity_id=report.id,
        status=NotificationStatus.PENDING if user.alarm_enabled is True else NotificationStatus.SKIPPED,
    )
    db.add(notice)
    track_created_notification(db, notice)
