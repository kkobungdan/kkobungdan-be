"""Phone verification policy values and helpers."""

from __future__ import annotations

import hashlib
import secrets
from datetime import timedelta

from app.core.config import settings
from app.models.user import PhoneVerificationPurpose


DEMO_VERIFICATION_CODE = "123456"
DEMO_LOGIN_PHONE = "01000000000"
# staging DB에 미리 넣어 둔 QA 더미 계정(01090000001~01090000100). 문자를 받을 수 없어
# staging에서만 로그인 데모처럼 고정 코드로 로그인한다. production에서는 일반 번호다.
STAGING_DUMMY_LOGIN_PHONES = frozenset(f"0109{n:07d}" for n in range(1, 101))
STAGING_DUMMY_LOGIN_ENV = "staging"
VERIFICATION_CODE_TTL_MINUTES = 5
VERIFICATION_CODE_TTL = timedelta(minutes=VERIFICATION_CODE_TTL_MINUTES)
VERIFICATION_CODE_MAX_ATTEMPTS = 5
VERIFICATION_SEND_MAX_COUNT = 3
VERIFICATION_SEND_WINDOW = VERIFICATION_CODE_TTL


def generate_verification_code() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_verification_code(code: str) -> str:
    return hashlib.sha256(f"{settings.secret_key}:{code}".encode("utf-8")).hexdigest()


def build_verification_message(code: str) -> str:
    return (
        f"[OrderRun] 인증번호는 {code} 입니다. "
        f"{VERIFICATION_CODE_TTL_MINUTES}분 내 입력해 주세요."
    )


def demo_verification_code(
    purpose: PhoneVerificationPurpose,
    phone: str,
) -> str | None:
    if purpose != PhoneVerificationPurpose.LOGIN:
        return None
    if phone == DEMO_LOGIN_PHONE or is_staging_dummy_login_phone(phone):
        return DEMO_VERIFICATION_CODE
    return None


def is_demo_login_phone(phone: str) -> bool:
    return phone == DEMO_LOGIN_PHONE


def is_staging_dummy_login_phone(phone: str) -> bool:
    return (
        settings.app_env.lower() == STAGING_DUMMY_LOGIN_ENV
        and phone in STAGING_DUMMY_LOGIN_PHONES
    )
