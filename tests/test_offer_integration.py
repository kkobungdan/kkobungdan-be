from __future__ import annotations

import pytest

from datetime import datetime, timedelta, timezone

from app.models.dispute_survey import DisputeSurveyQuestion, DisputeSurveyTargetType
from app.models.dispute_evidence import DisputeEvidence
from app.models.notification import Notification, NotificationStatus
from app.models.offer import Offer, OfferStatus
from app.models.proposal import Proposal, ProposalStatus


def offer_payload(proposal_id: int, **overrides) -> dict:
    payload = {"proposalId": proposal_id, "greeting": "안녕하세요! 지원합니다."}
    payload.update(overrides)
    return payload


def dispute_question(
    target_type: DisputeSurveyTargetType,
    question_text: str = "분쟁 사유를 선택해주세요.",
    display_order: int = 1,
    is_active: bool = True,
    requires_detail: bool = False,
) -> DisputeSurveyQuestion:
    return DisputeSurveyQuestion(
        target_type=target_type,
        question_text=question_text,
        display_order=display_order,
        is_active=is_active,
        requires_detail=requires_detail,
    )






@pytest.mark.scenario("OFFER-TS-001")
def test_create_offer_with_greeting_marks_proposal_offered(client, db, factory, sample_user):
    runner = factory.user("01077770001", name="Runner One")
    factory.settlement_account(runner)
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)

    response = client.post(
        "/v1/offer",
        json=offer_payload(proposal.id),
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["message"] == "지원이 접수되었습니다."
    assert body["data"] == {
        "id": body["data"]["id"],
        "proposalId": proposal.id,
        "ordererId": sample_user.id,
        "ordererName": sample_user.name,
        "ordererLevel": sample_user.level,
        "runnerId": runner.id,
        "runnerName": "Runner One",
        "runnerLevel": runner.level,
        "status": "WAITING",
        "acceptedAt": None,
        "runnerConfirmedAt": None,
        "ordererConfirmedAt": None,
        "disputedAt": None,
        "resolvedAt": None,
        "chatRoomId": body["data"]["chatRoomId"],
        "createdAt": body["data"]["createdAt"],
    }
    assert isinstance(body["data"]["chatRoomId"], int)

    db.refresh(proposal)
    offer = db.query(Offer).filter(Offer.id == body["data"]["id"]).one()
    assert offer.status == OfferStatus.WAITING
    assert proposal.status == ProposalStatus.OFFERED
    assert offer.accepted_at is None
    assert offer.runner_confirmed_at is None
    assert offer.orderer_confirmed_at is None
    assert offer.disputed_at is None
    assert offer.resolved_at is None
    assert proposal.matched_at is None
    assert proposal.runner_confirmed_at is None
    assert proposal.orderer_confirmed_at is None
    assert proposal.disputed_at is None
    assert proposal.resolved_at is None


@pytest.mark.scenario("OFFER-TS-002")
def test_create_offer_requires_runner_settlement_account(client, db, factory, sample_user):
    runner = factory.user("01077770034", name="계좌 없는 꼬붕")
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)

    response = client.post(
        "/v1/offer",
        json=offer_payload(proposal.id),
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "SETTLEMENT_ACCOUNT_REQUIRED"
    assert db.query(Offer).filter(Offer.proposal_id == proposal.id, Offer.runner_id == runner.id).first() is None
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.POSTED


@pytest.mark.scenario("OFFER-TS-003")
def test_create_offer_creates_system_chats_for_alarm_enabled_users(client, db, factory, sample_user):
    sample_user.alarm_enabled = True
    runner = factory.user("01077770031", name="Runner Notify")
    factory.settlement_account(runner)
    runner.alarm_enabled = True
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    db.commit()


    response = client.post(
        "/v1/offer",
        json=offer_payload(proposal.id),
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 201
    offer_id = response.json()["data"]["id"]
    for role, title in (("ORDERER", "누군가 지원했어요! 👀"), ("RUNNER", "지원 완료! ✅")):
        notice = system_notice(db, offer_id, "OFFER_CREATED", role)
        assert notice.system_title == title


@pytest.mark.scenario("OFFER-TS-004")
def test_create_offer_stores_system_chats_when_alarm_disabled(client, db, factory, sample_user):
    runner = factory.user("01077770032")
    factory.settlement_account(runner)
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)


    response = client.post(
        "/v1/offer",
        json=offer_payload(proposal.id),
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 201
    offer_id = response.json()["data"]["id"]
    for role in ("ORDERER", "RUNNER"):
        assert system_notice(db, offer_id, "OFFER_CREATED", role).content
    from tests.test_chat_integration import FakePushSender, run_chat_push
    sender = FakePushSender()
    run_chat_push(sender)
    assert sender.sent == []


@pytest.mark.scenario("OFFER-TS-005")
def test_create_offer_does_not_queue_legacy_notifications(
    client,
    db,
    factory,
    sample_user,
    monkeypatch,
):
    queued_ids = []

    class RecordingWorker:
        def flush_pending(self, db_factory, notification_ids=None):
            _ = db_factory
            queued_ids.extend(notification_ids or [])

    sample_user.alarm_enabled = True
    runner = factory.user("01077770033")
    factory.settlement_account(runner)
    runner.alarm_enabled = True
    stale = factory.notification(sample_user.id, status=NotificationStatus.PENDING)
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    db.commit()
    monkeypatch.setattr(
        "app.api.v1.offer.offer_router.get_notification_worker",
        lambda: RecordingWorker(),
    )

    response = client.post(
        "/v1/offer",
        json=offer_payload(proposal.id),
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 201
    offer_id = response.json()["data"]["id"]
    current_ids = {
        notification.id
        for notification in db.query(Notification)
        .filter(Notification.related_entity_type == "offer", Notification.related_entity_id == offer_id)
        .all()
    }
    assert queued_ids == []
    assert current_ids == set()
    assert db.query(Notification).count() == 1
    assert stale.id not in queued_ids


@pytest.mark.scenario("OFFER-TS-006")
def test_create_second_offer_keeps_proposal_offered(client, db, factory, sample_user):
    runner1 = factory.user("01077770002")
    runner2 = factory.user("01077770003")
    factory.settlement_account(runner1)
    factory.settlement_account(runner2)
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)

    first = client.post("/v1/offer", json=offer_payload(proposal.id), headers=factory.headers_for(runner1))
    second = client.post("/v1/offer", json=offer_payload(proposal.id), headers=factory.headers_for(runner2))

    assert first.status_code == 201
    assert second.status_code == 201
    db.refresh(proposal)
    assert proposal.status == ProposalStatus.OFFERED


@pytest.mark.scenario("OFFER-TS-007")
def test_get_offers_returns_latest_first_and_supports_multi_status_filter(client, db, factory, sample_user):
    runner1 = factory.user("01077770004", name="Old Runner")
    runner2 = factory.user("01077770005", name="New Runner")
    runner3 = factory.user("01077770019", name="Accepted Runner")
    other_orderer = factory.user("01077770006")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    other_proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)

    old_offer = Offer(proposal_id=proposal.id, runner_id=runner1.id, status=OfferStatus.WAITING)
    new_offer = Offer(proposal_id=proposal.id, runner_id=runner2.id, status=OfferStatus.REJECTED)
    accepted_offer = Offer(proposal_id=proposal.id, runner_id=runner3.id, status=OfferStatus.ACCEPTED)
    other_offer = Offer(proposal_id=other_proposal.id, runner_id=runner1.id)
    db.add_all([old_offer, new_offer, accepted_offer, other_offer])
    db.commit()

    response = client.get(f"/v1/offer?proposalId={proposal.id}", headers=factory.headers_for(other_orderer))
    assert response.status_code == 200
    items = response.json()["data"]
    assert [item["id"] for item in items] == [accepted_offer.id, new_offer.id, old_offer.id]
    assert [item["runnerName"] for item in items] == ["Accepted Runner", "New Runner", "Old Runner"]
    assert all("openChatUrl" not in item for item in items)
    assert all("acceptedAt" in item for item in items)
    assert all("runnerConfirmedAt" in item for item in items)
    assert all("ordererConfirmedAt" in item for item in items)
    assert all("deliveryCompletedAt" not in item for item in items)
    assert all("receiptConfirmedAt" not in item for item in items)

    filtered = client.get(
        f"/v1/offer?proposalId={proposal.id}&status=WAITING&status=ACCEPTED",
        headers=factory.headers_for(other_orderer),
    )
    assert filtered.status_code == 200
    filtered_items = filtered.json()["data"]
    assert [item["id"] for item in filtered_items] == [accepted_offer.id, old_offer.id]

    invalid = client.get(f"/v1/offer?proposalId={proposal.id}&status=INVALID", headers=factory.headers_for(other_orderer))
    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.scenario("OFFER-TS-008")
def test_get_offer_detail_allows_any_logged_in_user(client, db, factory, sample_user):
    runner = factory.user("01077770007", name="Detail Runner")
    runner.level = 4
    sample_user.level = 2
    db.commit()
    stranger = factory.user("01077770008")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id)
    db.add(offer)
    db.commit()

    runner_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(runner))
    orderer_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(sample_user))
    stranger_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(stranger))

    assert runner_response.status_code == 200
    assert orderer_response.status_code == 200
    assert stranger_response.status_code == 200
    assert "missionId" not in runner_response.json()["data"]
    assert runner_response.json()["data"]["openChatUrl"] is None
    assert runner_response.json()["data"]["acceptedAt"] is None
    assert runner_response.json()["data"]["runnerConfirmedAt"] is None
    assert runner_response.json()["data"]["ordererConfirmedAt"] is None
    assert "matchedAt" not in runner_response.json()["data"]
    assert "deliveryCompletedAt" not in runner_response.json()["data"]
    assert "receiptConfirmedAt" not in runner_response.json()["data"]
    assert runner_response.json()["data"]["ordererId"] == sample_user.id
    assert runner_response.json()["data"]["ordererName"] == sample_user.name
    assert runner_response.json()["data"]["ordererLevel"] == 2
    assert runner_response.json()["data"]["runnerName"] == "Detail Runner"
    assert runner_response.json()["data"]["runnerLevel"] == 4


@pytest.mark.scenario("OFFER-TS-009")
def test_get_offer_detail_returns_state_timestamps_when_accepted(client, db, factory, sample_user):
    runner = factory.user("01077770020")
    proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()
    db.refresh(offer)

    response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(runner))

    assert response.status_code == 200
    assert response.json()["data"]["acceptedAt"] is not None
    assert response.json()["data"]["runnerConfirmedAt"] is None
    assert response.json()["data"]["ordererConfirmedAt"] is None
    assert "matchedAt" not in response.json()["data"]
    assert "deliveryCompletedAt" not in response.json()["data"]
    assert "receiptConfirmedAt" not in response.json()["data"]
    assert response.json()["data"]["openChatUrl"] is None
    assert "missionId" not in response.json()["data"]


@pytest.mark.scenario("OFFER-TS-010")
def test_get_offer_detail_returns_open_chat_url_only_to_matched_participants(client, db, factory, sample_user):
    """오픈채팅방 URL은 관리자가 입금 확인 때 요청에 저장한 값을 매칭 당사자에게만 내려준다."""
    runner = factory.user("01077770029")
    stranger = factory.user("01077770030")
    proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    proposal.open_chat_url = "https://open.kakao.com/o/example"
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()

    orderer_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(sample_user))
    runner_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(runner))
    stranger_response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(stranger))

    assert orderer_response.status_code == 200
    assert runner_response.status_code == 200
    assert stranger_response.status_code == 200
    assert orderer_response.json()["data"]["openChatUrl"] == "https://open.kakao.com/o/example"
    assert runner_response.json()["data"]["openChatUrl"] == "https://open.kakao.com/o/example"
    assert stranger_response.json()["data"]["openChatUrl"] is None


@pytest.mark.scenario("OFFER-TS-011")
def test_get_offer_detail_masks_open_chat_url_before_accepted_status(client, db, factory, sample_user):
    runner = factory.user("01077770031")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    proposal.open_chat_url = "https://open.kakao.com/o/example"
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.WAITING)
    db.add(offer)
    db.commit()

    response = client.get(f"/v1/offer/{offer.id}", headers=factory.headers_for(runner))

    assert response.status_code == 200
    assert response.json()["data"]["openChatUrl"] is None


@pytest.mark.scenario("OFFER-TS-012")
def test_get_own_offers_supports_paging_and_multi_status_filter(client, db, factory, sample_user):
    runner = factory.user("01077770009")
    other_runner = factory.user("01077770010")
    proposal1 = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    proposal2 = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    proposal3 = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    waiting = Offer(proposal_id=proposal1.id, runner_id=runner.id, status=OfferStatus.WAITING)
    accepted = Offer(proposal_id=proposal2.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    other = Offer(proposal_id=proposal3.id, runner_id=other_runner.id, status=OfferStatus.WAITING)
    db.add_all([waiting, accepted, other])
    db.commit()

    response = client.get("/v1/offer/own?status=WAITING&status=ACCEPTED&page=0&size=10", headers=factory.headers_for(runner))

    assert response.status_code == 200
    page = response.json()["data"]
    assert page["totalElements"] == 2
    assert [item["id"] for item in page["content"]] == [waiting.id, accepted.id]
    assert all("acceptedAt" in item for item in page["content"])
    assert all("runnerConfirmedAt" in item for item in page["content"])
    assert all("ordererConfirmedAt" in item for item in page["content"])
    assert all("deliveryCompletedAt" not in item for item in page["content"])
    assert all("receiptConfirmedAt" not in item for item in page["content"])


@pytest.mark.scenario("OFFER-TS-013")
def test_get_own_offers_orders_by_badge_then_latest(client, db, factory, sample_user):
    """내 활동 - 수행 기록은 배지 순으로 묶이고, 같은 배지 안에서는 최신순이다."""
    runner = factory.user("01077770020")
    # 생성 순서와 배지 순서를 어긋나게 하고, created_at도 id 순서와 일부러 뒤집는다.
    base = datetime.now(timezone.utc) - timedelta(hours=3)
    rows = [
        (OfferStatus.CANCELLED, 10),
        (OfferStatus.ACCEPTED, 80),
        (OfferStatus.ALL_COMPLETED, 30),
        (OfferStatus.WAITING, 40),
        (OfferStatus.DISPUTED, 50),
        (OfferStatus.RUNNER_COMPLETED, 20),
        (OfferStatus.REJECTED, 70),
    ]
    for status, minutes in rows:
        proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
        db.add(Offer(
            proposal_id=proposal.id,
            runner_id=runner.id,
            status=status,
            created_at=base + timedelta(minutes=minutes),
        ))
    db.commit()

    response = client.get("/v1/offer/own", headers=factory.headers_for(runner))

    assert response.status_code == 200
    ordered_statuses = [item["status"] for item in response.json()["data"]["content"]]
    assert ordered_statuses == [
        "WAITING",
        "ACCEPTED", "RUNNER_COMPLETED",
        "DISPUTED",
        "ALL_COMPLETED",
        "REJECTED", "CANCELLED",
    ]


@pytest.mark.scenario("OFFER-TS-014")
def test_accept_offer_updates_states_and_timestamps(client, db, factory, sample_user):
    runner1 = factory.user("01077770011")
    runner2 = factory.user("01077770012")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    selected = Offer(proposal_id=proposal.id, runner_id=runner1.id)
    other = Offer(proposal_id=proposal.id, runner_id=runner2.id)
    db.add_all([selected, other])
    db.commit()

    response = client.post(
        f"/v1/offer/{selected.id}/accept",
        headers=factory.headers_for(sample_user),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["message"] == "지원이 수락되었습니다."
    assert body["data"]["proposalId"] == proposal.id
    assert body["data"]["offerId"] == selected.id
    assert body["data"]["proposalStatus"] == "MATCHED"
    assert body["data"]["acceptedOfferStatus"] == "ACCEPTED"
    assert body["data"]["rejectedOfferCount"] == 1
    assert "missionStatus" not in body["data"]
    assert "missionId" not in body["data"]
    assert body["data"]["acceptedAt"] is not None
    assert "runFee" not in body["data"]
    assert "itemPrice" not in body["data"]
    assert "totalAmount" not in body["data"]

    db.refresh(proposal)
    db.refresh(selected)
    db.refresh(other)
    assert proposal.status == ProposalStatus.MATCHED
    assert selected.status == OfferStatus.ACCEPTED
    assert other.status == OfferStatus.REJECTED
    assert proposal.matched_at is not None
    assert selected.accepted_at is not None
    assert proposal.matched_at == selected.accepted_at
    assert selected.runner_confirmed_at is None
    assert selected.orderer_confirmed_at is None
    assert selected.disputed_at is None
    assert selected.resolved_at is None
    assert other.accepted_at is None
    assert other.runner_confirmed_at is None
    assert other.orderer_confirmed_at is None
    assert other.disputed_at is None
    assert other.resolved_at is None
    assert proposal.runner_confirmed_at is None
    assert proposal.orderer_confirmed_at is None
    assert proposal.disputed_at is None
    assert proposal.resolved_at is None


@pytest.mark.scenario("OFFER-TS-015")
def test_accept_offer_creates_selected_and_rejected_runner_system_chats(client, db, factory, sample_user):
    sample_user.alarm_enabled = True
    runner1 = factory.user("01077770033")
    runner2 = factory.user("01077770034")
    runner1.alarm_enabled = True
    runner2.alarm_enabled = True
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    selected = Offer(proposal_id=proposal.id, runner_id=runner1.id)
    other = Offer(proposal_id=proposal.id, runner_id=runner2.id)
    db.add_all([selected, other])
    db.commit()

    attach_chat(db, selected, proposal)
    attach_chat(db, other, proposal)

    response = client.post(
        f"/v1/offer/{selected.id}/accept",
        headers=factory.headers_for(sample_user),
    )

    assert response.status_code == 201
    assert system_notice(db, selected.id, "MATCHED", "ORDERER").system_title == "임무가 시작됐어요! 🏃"
    assert system_notice(db, selected.id, "MATCHED", "RUNNER").system_title == "선택받으셨어요! 🙌"
    assert system_notice(db, other.id, "NOT_SELECTED", "RUNNER").system_title == "이번엔 아쉽게 됐어요 😢"


@pytest.mark.scenario("OFFER-TS-016")
def test_accept_offer_stores_runner_system_chats_when_alarm_disabled(client, db, factory, sample_user):
    runner1 = factory.user("01077770038")
    runner2 = factory.user("01077770039")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    selected = Offer(proposal_id=proposal.id, runner_id=runner1.id)
    other = Offer(proposal_id=proposal.id, runner_id=runner2.id)
    db.add_all([selected, other])
    db.commit()

    attach_chat(db, selected, proposal)
    attach_chat(db, other, proposal)

    response = client.post(
        f"/v1/offer/{selected.id}/accept",
        headers=factory.headers_for(sample_user),
    )

    assert response.status_code == 201
    assert system_notice(db, selected.id, "MATCHED", "RUNNER").content == "행님이 회원님을 선택했어요."
    assert system_notice(db, other.id, "NOT_SELECTED", "RUNNER").system_title == "이번엔 아쉽게 됐어요 😢"
    from tests.test_chat_integration import FakePushSender, run_chat_push
    sender = FakePushSender()
    run_chat_push(sender)
    assert sender.sent == []


@pytest.mark.scenario("OFFER-TS-017")
def test_accept_offer_domain_and_validation_errors(client, db, factory, sample_user):
    runner = factory.user("01077770013")
    other_user = factory.user("01077770014")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    posted_proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    accepted_offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    posted_offer = Offer(proposal_id=posted_proposal.id, runner_id=runner.id, status=OfferStatus.WAITING)
    db.add_all([accepted_offer, posted_offer])
    db.commit()

    forbidden = client.post(
        f"/v1/offer/{posted_offer.id}/accept",
        headers=factory.headers_for(other_user),
    )
    runner_forbidden = client.post(
        f"/v1/offer/{posted_offer.id}/accept",
        headers=factory.headers_for(runner),
    )
    not_acceptable = client.post(
        f"/v1/offer/{accepted_offer.id}/accept",
        headers=factory.headers_for(sample_user),
    )
    not_matchable = client.post(
        f"/v1/offer/{posted_offer.id}/accept",
        headers=factory.headers_for(sample_user),
    )

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert runner_forbidden.status_code == 403
    assert runner_forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert not_acceptable.status_code == 409
    assert not_acceptable.json()["error"]["code"] == "OFFER_NOT_ACCEPTABLE"
    assert not_matchable.status_code == 409
    assert not_matchable.json()["error"]["code"] == "PROPOSAL_NOT_MATCHABLE"


@pytest.mark.scenario("OFFER-TS-018")
def test_existing_active_offer_blocks_accept(client, db, factory, sample_user):
    runner = factory.user("01077770015")
    other_runner = factory.user("01077770021")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id)
    active_offer = Offer(proposal_id=proposal.id, runner_id=other_runner.id, status=OfferStatus.ACCEPTED)
    db.add_all([offer, active_offer])
    db.commit()

    response = client.post(
        f"/v1/offer/{offer.id}/accept",
        headers=factory.headers_for(sample_user),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROPOSAL_NOT_MATCHABLE"


@pytest.mark.scenario("OFFER-TS-019")
def test_cancel_offer_author_and_status_rules(client, db, factory, sample_user):
    runner = factory.user("01077770016")
    other_runner = factory.user("01077770017")
    proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    waiting = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.WAITING)
    accepted = Offer(proposal_id=proposal.id, runner_id=other_runner.id, status=OfferStatus.ACCEPTED)
    db.add_all([waiting, accepted])
    db.commit()

    forbidden = client.delete(f"/v1/offer/{waiting.id}", headers=factory.headers_for(other_runner))
    not_cancellable = client.delete(f"/v1/offer/{accepted.id}", headers=factory.headers_for(other_runner))
    cancelled = client.delete(f"/v1/offer/{waiting.id}", headers=factory.headers_for(runner))

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert not_cancellable.status_code == 409
    assert not_cancellable.json()["error"]["code"] == "OFFER_NOT_CANCELLABLE"
    assert cancelled.status_code == 204
    assert cancelled.content == b""

    db.refresh(waiting)
    assert waiting.status == OfferStatus.CANCELLED


@pytest.mark.scenario("OFFER-TS-020")
def test_complete_delivery_marks_offer_completed_without_finishing_proposal(client, db, factory, sample_user):
    runner = factory.user("01077770022")
    proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()

    response = client.post(
        f"/v1/offer/{offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "RUNNER_COMPLETED"
    assert data["runnerConfirmedAt"] is not None
    assert data["ordererConfirmedAt"] is None
    assert "deliveryCompletedAt" not in data
    assert "receiptConfirmedAt" not in data

    db.refresh(offer)
    db.refresh(proposal)
    assert offer.status == OfferStatus.RUNNER_COMPLETED
    assert offer.runner_confirmed_at is not None
    assert proposal.status == ProposalStatus.MATCHED
    assert proposal.runner_confirmed_at is not None
    assert offer.orderer_confirmed_at is None
    assert offer.disputed_at is None
    assert offer.resolved_at is None
    assert proposal.orderer_confirmed_at is None
    assert proposal.disputed_at is None
    assert proposal.resolved_at is None
    assert db.query(DisputeEvidence).filter(DisputeEvidence.offer_id == offer.id).count() == 0


@pytest.mark.scenario("OFFER-TS-021")
def test_complete_delivery_creates_meeting_confirmed_system_chat_for_orderer(client, db, factory, sample_user):
    sample_user.alarm_enabled = True
    runner = factory.user("01077770035")
    proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()

    attach_chat(db, offer, proposal)

    response = client.post(
        f"/v1/offer/{offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    notice = system_notice(db, offer.id, "RUNNER_COMPLETED", "ORDERER")
    assert notice.system_title == "꼬붕이 임무를 완료했어요! 🤝"
    assert notice.content == "꼬붕이 임무를 완료했어요. 회원님도 확인해주시면 수행비가 꼬붕에게 전달돼요."


@pytest.mark.scenario("OFFER-TS-022")
def test_complete_delivery_after_orderer_completion_marks_both_all_completed(client, db, factory, sample_user):
    runner = factory.user("01077770025")
    sample_user.level = 7
    db.commit()
    proposal = factory.proposal(sample_user.id, ProposalStatus.ORDER_COMPLETED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()

    response = client.post(
        f"/v1/offer/{offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ALL_COMPLETED"
    assert response.json()["data"]["runnerConfirmedAt"] is not None
    assert response.json()["data"]["ordererConfirmedAt"] is not None
    assert response.json()["data"]["ordererLevel"] == 7
    assert response.json()["data"]["runnerLevel"] == 1
    assert "deliveryCompletedAt" not in response.json()["data"]
    assert "receiptConfirmedAt" not in response.json()["data"]
    db.refresh(offer)
    db.refresh(proposal)
    db.refresh(runner)
    db.refresh(sample_user)
    assert offer.status == OfferStatus.ALL_COMPLETED
    assert proposal.status == ProposalStatus.ALL_COMPLETED
    assert runner.level == 1
    assert sample_user.level == 7
    assert offer.runner_confirmed_at is not None
    assert proposal.runner_confirmed_at is not None
    assert offer.orderer_confirmed_at is not None
    assert proposal.orderer_confirmed_at is not None
    assert offer.disputed_at is None
    assert proposal.disputed_at is None
    assert offer.resolved_at is None
    assert proposal.resolved_at is None


@pytest.mark.scenario("OFFER-TS-023")
def test_complete_delivery_after_orderer_completion_creates_execution_completed_system_chats(
    client,
    db,
    factory,
    sample_user,
):
    sample_user.alarm_enabled = True
    runner = factory.user("01077770037")
    runner.alarm_enabled = True
    db.commit()
    proposal = factory.proposal(sample_user.id, ProposalStatus.ORDER_COMPLETED)
    offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    offer.orderer_confirmed_at = datetime.now(timezone.utc)
    db.add(offer)
    db.commit()

    attach_chat(db, offer, proposal)

    response = client.post(
        f"/v1/offer/{offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    for role in ("ORDERER", "RUNNER"):
        notice = system_notice(db, offer.id, "ALL_CONFIRMED", role)
        assert notice.system_title == "임무 수행 완료! 수고하셨어요 🎊"
        assert notice.content == "양측 모두 임무 완료를 확인했어요. 성공적으로 임무 수행이 완료됐습니다!"


@pytest.mark.scenario("OFFER-TS-024")
def test_runner_level_counts_each_completed_offer(client, db, factory, sample_user):
    runner = factory.user("01077770028")

    first_proposal = factory.proposal(sample_user.id, ProposalStatus.ORDER_COMPLETED)
    second_proposal = factory.proposal(sample_user.id, ProposalStatus.ORDER_COMPLETED)
    first_offer = Offer(proposal_id=first_proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    second_offer = Offer(proposal_id=second_proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    first_offer.accepted_at = datetime.now(timezone.utc)
    second_offer.accepted_at = datetime.now(timezone.utc)
    db.add_all([first_offer, second_offer])
    db.commit()

    first = client.post(
        f"/v1/offer/{first_offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )
    second = client.post(
        f"/v1/offer/{second_offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert first.status_code == 200
    assert first.json()["data"]["runnerLevel"] == 1
    assert second.status_code == 200
    assert second.json()["data"]["runnerLevel"] == 2
    db.refresh(runner)
    assert runner.level == 2


@pytest.mark.scenario("OFFER-TS-025")
def test_raise_offer_dispute_updates_both_statuses_and_timestamps(client, db, factory, sample_user):
    sample_user.alarm_enabled = True
    runner = factory.user("01077770026")
    proposal, offer = factory.execution(sample_user, runner, ProposalStatus.MATCHED, OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    factory.mission(proposal, offer)
    question = dispute_question(DisputeSurveyTargetType.RUNNER)
    db.add(question)
    db.commit()

    attach_chat(db, offer, proposal)

    response = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": question.id, "detailReason": "배송 중 파손"},
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "DISPUTED"
    assert data["disputedAt"] is not None
    assert data["acceptedAt"] is not None
    assert data["runnerConfirmedAt"] is None
    assert data["ordererConfirmedAt"] is None
    assert "deliveryCompletedAt" not in data
    assert "receiptConfirmedAt" not in data
    db.refresh(offer)
    db.refresh(proposal)
    assert offer.status == OfferStatus.DISPUTED
    assert proposal.status == ProposalStatus.DISPUTED
    assert offer.disputed_at is not None
    assert proposal.disputed_at is not None
    assert offer.resolved_at is None
    assert proposal.resolved_at is None
    evidence = (
        db.query(DisputeEvidence)
        .filter(
            DisputeEvidence.proposal_id == proposal.id,
            DisputeEvidence.offer_id == offer.id,
            DisputeEvidence.actor_id == runner.id,
        )
        .one()
    )
    assert evidence.survey_question_id == question.id
    assert evidence.reason == "배송 중 파손"
    notice = system_notice(db, offer.id, "DISPUTE_RAISED", "ORDERER")
    assert notice.content == "꼬붕이 분쟁을 접수했어요. 앱에서 내용을 확인해주세요."


@pytest.mark.scenario("OFFER-TS-026")
def test_raise_offer_dispute_rejects_invalid_survey_question(client, db, factory, sample_user):
    runner = factory.user("01077770036")
    proposal, offer = factory.execution(sample_user, runner, ProposalStatus.MATCHED, OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    order_question = dispute_question(DisputeSurveyTargetType.ORDER)
    inactive_runner_question = dispute_question(DisputeSurveyTargetType.RUNNER, display_order=2, is_active=False)
    db.add_all([order_question, inactive_runner_question])
    db.commit()

    wrong_target = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": order_question.id, "detailReason": "행님 질문은 불가"},
        headers=factory.headers_for(runner),
    )
    assert wrong_target.status_code == 400
    assert wrong_target.json()["error"]["code"] == "VALIDATION_ERROR"

    inactive = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": inactive_runner_question.id, "detailReason": "비활성 질문은 불가"},
        headers=factory.headers_for(runner),
    )
    assert inactive.status_code == 400
    assert inactive.json()["error"]["code"] == "VALIDATION_ERROR"

    missing_reason = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"detailReason": "질문 없음"},
        headers=factory.headers_for(runner),
    )
    assert missing_reason.status_code == 400
    assert missing_reason.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.scenario("OFFER-TS-027")
def test_raise_offer_dispute_requires_detail_only_for_etc_reason(client, db, factory, sample_user):
    """사유는 필수이고, 기타 사유를 고를 때만 상세 사유가 필수다. 신고·탈퇴와 같은 정책이다."""
    runner = factory.user("01077770037")
    proposal, offer = factory.execution(sample_user, runner, ProposalStatus.MATCHED, OfferStatus.ACCEPTED)
    offer.accepted_at = datetime.now(timezone.utc)
    factory.mission(proposal, offer)
    plain_question = dispute_question(DisputeSurveyTargetType.RUNNER)
    etc_question = dispute_question(
        DisputeSurveyTargetType.RUNNER,
        question_text="기타",
        display_order=2,
        requires_detail=True,
    )
    db.add_all([plain_question, etc_question])
    db.commit()

    missing_detail = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": etc_question.id},
        headers=factory.headers_for(runner),
    )
    assert missing_detail.status_code == 400
    assert missing_detail.json()["error"]["details"] == "detailReason"

    # 기타가 아닌 사유는 상세 사유 없이 접수된다.
    response = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": plain_question.id},
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "DISPUTED"
    evidence = db.query(DisputeEvidence).filter(DisputeEvidence.offer_id == offer.id).one()
    assert evidence.survey_question_id == plain_question.id
    assert evidence.reason is None


@pytest.mark.scenario("OFFER-TS-028")
def test_raise_offer_dispute_rejects_all_completed(client, db, factory, sample_user):
    runner = factory.user("01077770027")
    proposal, offer = factory.execution(sample_user, runner, ProposalStatus.ALL_COMPLETED, OfferStatus.ALL_COMPLETED)
    proposal.disputed_at = None
    offer.disputed_at = None
    question = dispute_question(DisputeSurveyTargetType.RUNNER)
    db.add(question)
    db.commit()

    response = client.post(
        f"/v1/offer/{offer.id}/dispute",
        json={"reasonQuestionId": question.id, "detailReason": "완료 후 분쟁"},
        headers=factory.headers_for(runner),
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "OFFER_NOT_UPDATABLE"
    db.refresh(offer)
    db.refresh(proposal)
    assert offer.status == OfferStatus.ALL_COMPLETED
    assert proposal.status == ProposalStatus.ALL_COMPLETED
    assert offer.disputed_at is None
    assert proposal.disputed_at is None


@pytest.mark.scenario("OFFER-TS-029")
def test_complete_delivery_forbidden_and_wrong_status_errors(client, db, factory, sample_user):
    runner = factory.user("01077770023")
    other_runner = factory.user("01077770024")
    proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)
    accepted_offer = Offer(proposal_id=proposal.id, runner_id=runner.id, status=OfferStatus.ACCEPTED)
    accepted_offer.accepted_at = datetime.now(timezone.utc)
    waiting_proposal = factory.proposal(sample_user.id, ProposalStatus.OFFERED)
    waiting_offer = Offer(proposal_id=waiting_proposal.id, runner_id=runner.id, status=OfferStatus.WAITING)
    db.add_all([accepted_offer, waiting_offer])
    db.commit()

    forbidden = client.post(
        f"/v1/offer/{accepted_offer.id}/complete-delivery",
        headers=factory.headers_for(other_runner),
    )
    not_updatable = client.post(
        f"/v1/offer/{waiting_offer.id}/complete-delivery",
        headers=factory.headers_for(runner),
    )

    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "FORBIDDEN"
    assert not_updatable.status_code == 409
    assert not_updatable.json()["error"]["code"] == "OFFER_NOT_UPDATABLE"


@pytest.mark.scenario("OFFER-TS-030")
def test_offer_validation_and_domain_errors(client, db, factory, sample_user):
    runner = factory.user("01077770018")
    factory.settlement_account(runner)
    proposal = factory.proposal(sample_user.id, ProposalStatus.POSTED)
    closed_proposal = factory.proposal(sample_user.id, ProposalStatus.MATCHED)

    invalid = client.post("/v1/offer", json={"proposalId": 0}, headers=factory.headers_for(runner))
    missing = client.post("/v1/offer", json=offer_payload(999999), headers=factory.headers_for(runner))
    closed = client.post("/v1/offer", json=offer_payload(closed_proposal.id), headers=factory.headers_for(runner))
    first = client.post("/v1/offer", json=offer_payload(proposal.id), headers=factory.headers_for(runner))
    duplicate = client.post("/v1/offer", json=offer_payload(proposal.id), headers=factory.headers_for(runner))
    self_offer = client.post("/v1/offer", json=offer_payload(proposal.id), headers=factory.headers_for(sample_user))

    assert invalid.status_code == 400
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "PROPOSAL_NOT_FOUND"
    assert closed.status_code == 409
    assert closed.json()["error"]["code"] == "PROPOSAL_NOT_OPEN"
    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "DUPLICATE_OFFER"
    assert self_offer.status_code == 400
    assert self_offer.json()["error"]["code"] == "SELF_OFFER_NOT_ALLOWED"


def attach_chat(db, offer, proposal):
    from app.services.chat.chat_lifecycle import ChatLifecycle
    ChatLifecycle.on_offer_created(db, offer, proposal, "테스트 첫 인사")
    db.commit()


def system_notice(db, offer_id, event, role):
    from app.models.chat import ChatRoom, ChatMessage, ChatRole
    from app.services.chat.chat_message_service import to_message_response
    room = db.query(ChatRoom).filter(ChatRoom.offer_id == offer_id).one()
    message = db.query(ChatMessage).filter(ChatMessage.room_id == room.id, ChatMessage.system_event == event).one()
    assert db.query(Notification).count() == 0
    return to_message_response(message, ChatRole(role))
