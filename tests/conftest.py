"""Pytest configuration and fixtures for user/auth flows."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Generator
from urllib.parse import urlsplit

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import create_engine
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker
from starlette.routing import Match

os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret")
os.environ.setdefault("AWS_SNS_ACCESS_KEY_ID", "test-access-key")
os.environ.setdefault("AWS_SNS_SECRET_ACCESS_KEY", "test-secret-key")
os.environ.setdefault("AWS_SNS_SMS_SENDER_ID", "OrderRun")
# Outbox 주기 작업이 테스트 도중 이벤트를 집어 가지 않게 끈다. 테스트는 함수를 직접 부른다.
os.environ.setdefault("OUTBOX_WORKER_ENABLED", "false")

from app.core.config import settings
from app.core.database import Base, get_db
from app.core.security import create_access_token
from app.main import app
from app.models.user import User
from app.services.sms_service import get_sms_sender
from tests.factories import TestDataFactory


@dataclass
class RecordingSmsSender:
    sent_messages: list[dict] = field(default_factory=list)

    def send(self, phone: str, message: str) -> None:
        self.sent_messages.append({"phone": phone, "message": message})


@dataclass
class RecordingAdminAlertSender:
    """관리자 Slack 알림을 발송하는 대신 기록만 한다."""

    sent: list = field(default_factory=list)

    def send(self, alert) -> None:
        self.sent.append(alert)

    @property
    def texts(self) -> list[str]:
        return [alert.to_text() for alert in self.sent]


class NoopNotificationWorker:
    def flush_pending(self, db_factory, notification_ids=None):
        _ = db_factory
        _ = notification_ids

    def retry_failed(self, db_factory):
        _ = db_factory


class OpenApiAssertingClient:
    def __init__(self, client: TestClient):
        self._client = client

    def __getattr__(self, name: str):
        return getattr(self._client, name)

    def get(self, url: str, **kwargs) -> Response:
        return self._request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> Response:
        return self._request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> Response:
        return self._request("PUT", url, **kwargs)

    def patch(self, url: str, **kwargs) -> Response:
        return self._request("PATCH", url, **kwargs)

    def delete(self, url: str, **kwargs) -> Response:
        return self._request("DELETE", url, **kwargs)

    def _request(self, method: str, url: str, **kwargs) -> Response:
        response = self._client.request(method, url, **kwargs)
        _assert_response_matches_openapi(method, url, response)
        return response


def _assert_response_matches_openapi(method: str, url: str, response: Response) -> None:
    path_template = _find_openapi_path(method, url)
    if path_template is None:
        return

    schema = app.openapi()
    operation = schema["paths"][path_template][method.lower()]
    status_code = str(response.status_code)
    assert status_code in operation["responses"], f"{method} {path_template} missing OpenAPI response {status_code}"

    documented_response = operation["responses"][status_code]
    if response.status_code == 204:
        assert response.content == b""
        assert "content" not in documented_response
        return

    if "application/json" not in response.headers.get("content-type", ""):
        return

    actual = response.json()
    content = documented_response.get("content", {}).get("application/json")
    assert content is not None, f"{method} {path_template} {status_code} missing JSON OpenAPI content"

    if 200 <= response.status_code < 300:
        examples = _success_examples(content)
        assert examples, f"{method} {path_template} {status_code} has no success examples"
        matching_examples = [
            example
            for example in examples
            if _compatible_shape(actual, example)
            and (
                not isinstance(actual, dict)
                or "message" not in actual
                or "message" not in example
                or actual["message"] == example["message"]
            )
        ]
        assert matching_examples, f"{method} {path_template} {status_code} has no matching success example"
        _assert_success_example_contract(actual, matching_examples[0], method, path_template, status_code)
        return

    examples = content.get("examples", {})
    error_code = actual.get("error", {}).get("code")
    assert error_code, f"{method} {path_template} {status_code} error response has no error.code"

    matching_examples = [example["value"] for example in examples.values() if example["value"]["error"]["code"] == error_code]
    message_matches = [
        example for example in matching_examples if example["error"]["message"] == actual["error"]["message"]
    ]
    if message_matches:
        matching_examples = message_matches
    assert matching_examples, f"{method} {path_template} {status_code} has no OpenAPI example for {error_code}"
    _assert_error_example_contract(actual, matching_examples[0], method, path_template, status_code)


def _success_examples(content: dict) -> list:
    if "example" in content:
        return [content["example"]]
    return [example["value"] for example in content.get("examples", {}).values()]


def _assert_success_example_contract(actual, example, method: str, path: str, status_code: str) -> None:
    assert _compatible_shape(actual, example), f"{method} {path} {status_code} success example shape mismatch"

    if isinstance(actual, dict) and "success" in actual:
        assert actual["success"] == example["success"]
    if isinstance(actual, dict) and "message" in actual and "message" in example:
        assert actual["message"] == example["message"]


def _assert_error_example_contract(actual, example, method: str, path: str, status_code: str) -> None:
    assert set(actual) == set(example), f"{method} {path} {status_code} error example shape mismatch"
    assert set(actual["error"]) == set(example["error"])
    assert actual["success"] is False
    assert actual["error"]["code"] == example["error"]["code"]
    assert actual["error"]["message"] == example["error"]["message"]
    assert "details" in actual["error"]
    assert "timestamp" in actual


def _shape(value):
    if isinstance(value, dict):
        return {key: _shape(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_shape(value[0])] if value else []
    if value is None:
        return None
    if isinstance(value, bool):
        return bool
    if isinstance(value, int):
        return int
    if isinstance(value, float):
        return float
    if isinstance(value, str):
        return str
    if isinstance(value, datetime):
        return str
    if isinstance(value, Enum):
        return str
    return type(value)


def _compatible_shape(actual, example) -> bool:
    if isinstance(actual, dict) and isinstance(example, dict):
        for key, value in actual.items():
            if key not in example:
                if value is None:
                    continue
                return False
            if not _compatible_shape(value, example[key]):
                return False
        for key, value in example.items():
            if key not in actual:
                if value is None:
                    continue
                return False
        return True
    if isinstance(actual, list) and isinstance(example, list):
        if not actual or not example:
            return True
        return _compatible_shape(actual[0], example[0])
    if actual is None or example is None:
        if isinstance(actual, (dict, list)) or isinstance(example, (dict, list)):
            return False
        return actual is None or example is None
    return _shape(actual) == _shape(example)


def _find_openapi_path(method: str, url: str) -> str | None:
    path = urlsplit(url).path
    scope = {"type": "http", "path": path, "method": method}
    for route in app.routes:
        route_methods = getattr(route, "methods", None)
        if route_methods and method not in route_methods:
            continue
        match, _ = route.matches(scope)
        if match == Match.FULL:
            return getattr(route, "path", None)
    return None


_test_db_url = (
    f"mysql+pymysql://{settings.db_username}:{settings.db_password}"
    f"@{settings.db_host}:{settings.db_port}/{settings.db_name}_test"
    f"?charset=utf8mb4"
)

TEST_ENGINE = create_engine(_test_db_url)
assert TEST_ENGINE.dialect.name == "mysql", "Tests must use MySQL"

TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=TEST_ENGINE)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    """MySQL을 쓰는 테스트(`db` fixture에 직접 또는 `client`·`factory` 등으로 의존)에 `integration`을 붙인다.

    `scripts/verify.sh unit`은 `-m "not integration"`으로 DB 없이 돌릴 수 있는 테스트만 고른다.
    파일 이름이 아니라 실제 fixture 의존으로 나누므로 단위 파일 안의 DB 테스트도 빠지지 않는다.
    """
    for item in items:
        if "db" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.integration)


@pytest.fixture(scope="session", autouse=True)
def register_event_listeners() -> None:
    """App startup wires notification listeners; mirror it so tests that call
    services directly (without the `client` fixture) also receive events."""
    from app.listeners import admin_alert_listener, notification_listener

    notification_listener.register_all()
    admin_alert_listener.register_all()


@pytest.fixture(scope="function")
def db() -> Generator[Session, None, None]:
    Base.metadata.create_all(bind=TEST_ENGINE)
    session = TestSessionLocal()
    try:
        yield session
    finally:
        session.close()
        with TEST_ENGINE.begin() as connection:
            connection.execute(text("SET FOREIGN_KEY_CHECKS=0"))
            Base.metadata.drop_all(bind=connection)
            connection.execute(text("SET FOREIGN_KEY_CHECKS=1"))


@pytest.fixture(scope="function")
def sms_sender() -> RecordingSmsSender:
    return RecordingSmsSender()


@pytest.fixture(scope="function")
def admin_alerts(monkeypatch: pytest.MonkeyPatch) -> RecordingAdminAlertSender:
    """관리자 Slack 알림을 가로채 기록한다. 테스트에서 네트워크를 타지 않게 한다."""
    sender = RecordingAdminAlertSender()
    monkeypatch.setattr(
        "app.services.admin_alert_service.get_admin_alert_sender",
        lambda: sender,
    )
    return sender


@pytest.fixture
def factory(db: Session) -> TestDataFactory:
    return TestDataFactory(db)


@pytest.fixture(scope="function")
def client(
    db: Session,
    sms_sender: RecordingSmsSender,
    admin_alerts: RecordingAdminAlertSender,
    monkeypatch: pytest.MonkeyPatch,
) -> OpenApiAssertingClient:
    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_sms_sender] = lambda: sms_sender
    monkeypatch.setattr("app.main.get_notification_worker", lambda: NoopNotificationWorker())
    monkeypatch.setattr(
        "app.api.v1.offer.offer_router.get_notification_worker",
        lambda: NoopNotificationWorker(),
    )
    monkeypatch.setattr(
        "app.api.v1.proposal.proposal_router.get_notification_worker",
        lambda: NoopNotificationWorker(),
    )
    monkeypatch.setattr(
        "app.api.v1.admin.admin_router.get_notification_worker",
        lambda: NoopNotificationWorker(),
    )
    for module in ("chat.chat_router", "admin.admin_chat_router"):
        monkeypatch.setattr(
            f"app.api.v1.{module}.get_notification_worker",
            lambda: NoopNotificationWorker(),
            raising=False,
        )

    with TestClient(app) as test_client:
        yield OpenApiAssertingClient(test_client)

    app.dependency_overrides.clear()


@pytest.fixture
def sample_user(db: Session) -> User:
    user = User(
        name="Test User",
        phone="01012345678",
        phone_verified_at=None,
        last_login_at=None,
        alarm_enabled=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def admin_user(db: Session) -> User:
    from app.core.password import hash_password

    admin = User(
        name="관리자",
        admin_username="admin",
        password_hash=hash_password("admin-password"),
        is_admin=True,
        alarm_enabled=False,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


@pytest.fixture
def admin_headers(admin_user: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token({'sub': admin_user.id})}"}


@pytest.fixture
def auth_headers(sample_user: User) -> dict:
    access_token = create_access_token({"sub": str(sample_user.id)})
    return {"Authorization": f"Bearer {access_token}"}
