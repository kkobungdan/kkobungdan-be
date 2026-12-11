from __future__ import annotations

import pytest

from app.core.time import utcnow_naive
from app.models.offer import Offer, OfferStatus
from app.models.proposal import ProposalStatus
from app.models.proposal_report import ProposalReport, ProposalReportReasonQuestion, ProposalReportStatus
from app.models.refund import Refund, RefundReason, RefundStatus


REASONS = (
    "광고 또는 스팸이에요",
    "욕설이나 혐오 표현이 있어요",
    "거짓 정보 같아요",
    "부적절한 사진이나 내용이에요",
    "기타",
)
ETC_REASON_INDEX = REASONS.index("기타")


def seed_reasons(db) -> list[ProposalReportReasonQuestion]:
    reasons = [
        ProposalReportReasonQuestion(
            question_text=text,
            display_order=index,
            is_active=True,
            requires_detail=text == "기타",
        )
        for index, text in enumerate(REASONS, start=1)
    ]
    db.add_all(reasons)
    db.commit()
    return reasons


@pytest.mark.scenario("PROPOSAL-TS-024")
def test_list_proposal_report_reasons_returns_active_ordered_questions(client, db, auth_headers):
    reasons = seed_reasons(db)
    db.add(ProposalReportReasonQuestion(question_text="비활성", display_order=6, is_active=False))
    db.commit()

    response = client.get("/v1/proposal-report-reasons", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["data"] == [
        {
            "id": reason.id,
            "questionText": reason.question_text,
            "displayOrder": reason.display_order,
            "requiresDetail": reason.question_text == "기타",
        }
        for reason in reasons
    ]


@pytest.mark.scenario("PROPOSAL-TS-025")
def test_create_proposal_report_validates_public_target_reporter_and_duplicate(client, db, factory, auth_headers, sample_user):
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    reporter = factory.user("01055550001")
    headers = factory.headers_for(reporter)

    response = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        headers=headers,
        json={"reasonQuestionId": reason.id, "detailReason": "반복 광고입니다."},
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "PENDING"
    assert data["reporterId"] == reporter.id
    assert data["reasonQuestionText"] == REASONS[0]
    assert data["detailReason"] == "반복 광고입니다."

    duplicate = client.post(f"/v1/proposal/{proposal.id}/reports", headers=headers, json={"reasonQuestionId": reason.id})
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_PROPOSAL_REPORT"

    self_report = client.post(f"/v1/proposal/{proposal.id}/reports", headers=auth_headers, json={"reasonQuestionId": reason.id})
    assert self_report.status_code == 403
    assert self_report.json()["error"]["code"] == "PROPOSAL_SELF_REPORT_NOT_ALLOWED"

    closed = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    closed_response = client.post(f"/v1/proposal/{closed.id}/reports", headers=headers, json={"reasonQuestionId": reason.id})
    assert closed_response.status_code == 409
    assert closed_response.json()["error"]["code"] == "PROPOSAL_NOT_REPORTABLE"

    invalid_reason = client.post(f"/v1/proposal/{proposal.id}/reports", headers=factory.headers_for(factory.user("01055550002")), json={"reasonQuestionId": 999})
    assert invalid_reason.status_code == 400


@pytest.mark.scenario("PROPOSAL-TS-026")
def test_create_proposal_report_requires_detail_only_for_etc_reason(client, db, factory, sample_user):
    """사유는 필수이고, 기타 사유를 고를 때만 상세 사유가 필수다. 분쟁·탈퇴와 같은 정책이다."""
    reasons = seed_reasons(db)
    etc_reason = reasons[ETC_REASON_INDEX]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)

    missing_reason = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        headers=factory.headers_for(factory.user("01055550020")),
        json={"detailReason": "사유를 고르지 않았습니다."},
    )
    assert missing_reason.status_code == 400
    assert missing_reason.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_detail = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        headers=factory.headers_for(factory.user("01055550021")),
        json={"reasonQuestionId": etc_reason.id},
    )
    assert missing_detail.status_code == 400
    assert missing_detail.json()["error"]["details"] == "detailReason"

    with_detail = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        headers=factory.headers_for(factory.user("01055550022")),
        json={"reasonQuestionId": etc_reason.id, "detailReason": "그 밖의 사유입니다."},
    )
    assert with_detail.status_code == 201
    assert with_detail.json()["data"]["reasonQuestionText"] == "기타"

    # 기타가 아닌 사유는 상세 사유 없이 신고된다.
    without_detail = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        headers=factory.headers_for(factory.user("01055550023")),
        json={"reasonQuestionId": reasons[0].id},
    )
    assert without_detail.status_code == 201
    data = without_detail.json()["data"]
    assert data["reasonQuestionId"] == reasons[0].id
    assert data["detailReason"] is None


@pytest.mark.scenario("PROPOSAL-TS-027")
def test_accept_proposal_report_moves_proposal_to_refund_and_rejects_waiting_offers(client, db, factory, sample_user, admin_headers):
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    waiting_runner = factory.user("01055550003")
    factory.offer(proposal.id, waiting_runner.id, OfferStatus.WAITING)
    reporter = factory.user("01055550004")
    report = ProposalReport(
        proposal_id=proposal.id,
        reporter_id=reporter.id,
        reason_question_id=reason.id,
        status=ProposalReportStatus.PENDING,
    )
    db.add(report)
    db.commit()
    db.refresh(report)

    response = client.post(f"/v1/admin/proposal-reports/{report.id}/accept", headers=admin_headers)

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ACCEPTED"
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.REFUND_PENDING
    offer = db.query(Offer).filter_by(proposal_id=proposal.id).one()
    assert offer.status == OfferStatus.REJECTED
    # 신고는 입금 확인 후에만 가능하므로 승인하면 항상 환불한다.
    refund = db.query(Refund).filter_by(proposal_id=proposal.id).one()
    assert refund.status == RefundStatus.PENDING
    assert refund.reason == RefundReason.PROPOSAL_REPORTED
    assert refund.amount == proposal.errand_fee
    assert refund.orderer_id == proposal.orderer_id
    assert refund.mission_id is None
    public = client.get("/v1/proposal", headers=factory.headers_for(reporter))
    assert proposal.id not in {item["id"] for item in public.json()["data"]["content"]}


@pytest.mark.scenario("PROPOSAL-TS-028")
def test_admin_can_reject_report_and_cannot_review_report_twice(client, db, factory, sample_user, admin_headers):
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    reporter = factory.user("01055550005")
    report = ProposalReport(proposal_id=proposal.id, reporter_id=reporter.id, reason_question_id=reason.id)
    db.add(report)
    db.commit()
    db.refresh(report)

    listing = client.get("/v1/admin/proposal-reports?status=PENDING", headers=admin_headers)
    assert listing.status_code == 200
    assert [item["id"] for item in listing.json()["data"]["content"]] == [report.id]

    rejected = client.post(f"/v1/admin/proposal-reports/{report.id}/reject", headers=admin_headers)
    assert rejected.status_code == 200
    assert rejected.json()["data"]["status"] == "REJECTED"
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.POSTED

    again = client.post(f"/v1/admin/proposal-reports/{report.id}/accept", headers=admin_headers)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "PROPOSAL_REPORT_NOT_REVIEWABLE"


@pytest.mark.scenario("PROPOSAL-TS-029")
def test_admin_report_views_expose_reporter_name(client, db, factory, sample_user, admin_headers):
    """관리자 웹이 신고자를 UUID가 아닌 이름으로 식별할 수 있어야 한다."""
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    reporter = factory.user("01055550006", name="신고한 사람")
    report = ProposalReport(proposal_id=proposal.id, reporter_id=reporter.id, reason_question_id=reason.id)
    db.add(report)
    db.commit()
    db.refresh(report)

    listing = client.get("/v1/admin/proposal-reports", headers=admin_headers)
    assert listing.json()["data"]["content"][0]["reporterName"] == "신고한 사람"

    reporter.withdraw(utcnow_naive())
    db.commit()

    listing = client.get("/v1/admin/proposal-reports", headers=admin_headers)
    assert listing.json()["data"]["content"][0]["reporterName"] == "탈퇴한 사용자"

    rejected = client.post(f"/v1/admin/proposal-reports/{report.id}/reject", headers=admin_headers)
    assert rejected.json()["data"]["reporterName"] == "탈퇴한 사용자"


@pytest.mark.scenario("PROPOSAL-TS-030")
def test_report_creation_response_omits_reporter_name(client, db, factory, sample_user):
    """앱 응답은 신고자 이름을 채우지 않는다. proposalStatus와 같은 관리자 전용 필드다."""
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    reporter = factory.user("01055550007", name="신고한 사람")

    response = client.post(
        f"/v1/proposal/{proposal.id}/reports",
        json={"reasonQuestionId": reason.id},
        headers=factory.headers_for(reporter),
    )

    assert response.status_code == 201
    assert response.json()["data"]["reporterName"] is None


def add_report(db, proposal, reporter, reason, status=ProposalReportStatus.PENDING) -> ProposalReport:
    report = ProposalReport(proposal_id=proposal.id, reporter_id=reporter.id, reason_question_id=reason.id, status=status)
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


@pytest.mark.scenario("PROPOSAL-TS-031")
def test_report_refund_is_listed_and_completes_to_refunded(client, db, factory, sample_user, admin_headers):
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    report = add_report(db, proposal, factory.user("01055550011"), reason)
    assert client.post(f"/v1/admin/proposal-reports/{report.id}/accept", headers=admin_headers).status_code == 200

    listing = client.get("/v1/admin/refund", params={"status": "PENDING"}, headers=admin_headers)
    assert listing.status_code == 200
    items = [item for item in listing.json()["data"]["content"] if item["proposalId"] == proposal.id]
    assert len(items) == 1
    assert items[0]["reason"] == "PROPOSAL_REPORTED"
    assert items[0]["proposalStatus"] == "REFUND_PENDING"

    completed = client.post(
        f"/v1/admin/refund/{items[0]['id']}/complete", json={"adminNote": "환불 완료"}, headers=admin_headers
    )
    assert completed.status_code == 200, completed.json()
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.REFUNDED


@pytest.mark.scenario("PROPOSAL-TS-032")
def test_accepting_another_report_after_take_down_only_updates_report(client, db, factory, sample_user, admin_headers):
    reason = seed_reasons(db)[0]
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    first = add_report(db, proposal, factory.user("01055550012"), reason)
    second = add_report(db, proposal, factory.user("01055550013"), reason)
    assert client.post(f"/v1/admin/proposal-reports/{first.id}/accept", headers=admin_headers).status_code == 200

    response = client.post(f"/v1/admin/proposal-reports/{second.id}/accept", headers=admin_headers)

    assert response.status_code == 200, response.json()
    assert response.json()["data"]["status"] == "ACCEPTED"
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.REFUND_PENDING
    assert db.query(Refund).filter_by(proposal_id=proposal.id).count() == 1

    # 행님이 직접 취소한 요청은 신고로 내려간 적이 없으므로 승인할 수 없다.
    cancelled = factory.proposal(sample_user.id, ProposalStatus.REFUND_PENDING)
    pending = add_report(db, cancelled, factory.user("01055550014"), reason)
    rejected = client.post(f"/v1/admin/proposal-reports/{pending.id}/accept", headers=admin_headers)
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "PROPOSAL_NOT_REPORTABLE"


def backfill_report_refunds(connection) -> None:
    """배포 때 실행하는 데이터 마이그레이션(0040)의 백필 함수를 그대로 부른다."""
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "alembic" / "versions" / "0040_report_accept_refund.py"
    spec = importlib.util.spec_from_file_location("report_accept_refund_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.backfill_report_refunds(connection)


@pytest.mark.scenario("PROPOSAL-TS-033")
def test_backfill_refunds_for_reported_proposals(db, factory, sample_user):
    from tests.conftest import TEST_ENGINE

    reason = seed_reasons(db)[0]
    reported = factory.proposal(sample_user.id, ProposalStatus.REPORTED, title="신고로 내려감")
    report = add_report(db, reported, factory.user("01055550015"), reason, ProposalReportStatus.ACCEPTED)
    report.reviewed_at = utcnow_naive().replace(microsecond=0)
    db.commit()
    reviewed_at = report.reviewed_at
    no_report_row = factory.proposal(sample_user.id, ProposalStatus.REPORTED, title="신고 기록 없음")
    already = factory.proposal(sample_user.id, ProposalStatus.REPORTED, title="환불 있음")
    existing = factory.refund(already, reason=RefundReason.ADMIN_CANCELLED)
    untouched = factory.proposal(sample_user.id, ProposalStatus.POSTED, title="공개 중")

    for _ in range(2):  # 두 번 실행해도 결과가 같다
        with TEST_ENGINE.begin() as connection:
            backfill_report_refunds(connection)

    db.rollback()
    for proposal in (reported, no_report_row):
        db.refresh(proposal)
        assert proposal.status == ProposalStatus.REFUND_PENDING
        refund = db.query(Refund).filter_by(proposal_id=proposal.id).one()
        assert refund.status == RefundStatus.PENDING
        assert refund.reason == RefundReason.PROPOSAL_REPORTED
        assert refund.amount == proposal.errand_fee
        assert refund.orderer_id == proposal.orderer_id
        assert refund.mission_id is None
    assert db.query(Refund).filter_by(proposal_id=reported.id).one().requested_at.replace(tzinfo=None) == reviewed_at

    # 이미 환불이 있으면 건드리지 않는다.
    db.refresh(already)
    assert already.status == ProposalStatus.REPORTED
    assert [r.id for r in db.query(Refund).filter_by(proposal_id=already.id).all()] == [existing.id]
    db.refresh(untouched)
    assert untouched.status == ProposalStatus.POSTED
    assert db.query(Refund).filter_by(proposal_id=untouched.id).count() == 0
