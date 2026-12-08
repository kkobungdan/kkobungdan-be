# staging 더미 계정 고정 인증번호 로그인

## 배경

8/22 릴리스(`3573ff2`)로 staging에서도 일반 번호가 실제 SMS 인증번호를 받게 바뀌었다. 그 결과 staging DB의 QA 더미 계정
`01090000001`~`01090000100`은 문자를 받을 수 없어 로그인할 수 없게 되었다.

## 범위

- `APP_ENV=staging`에서만 더미 번호의 로그인 인증에 `123456`을 쓰고 SMS를 보내지 않는다.
- 계정을 자동으로 만들거나 복구하지 않는다. 회원가입에는 예외를 두지 않는다.
- production에서는 같은 번호를 일반 번호로 취급한다.
- 정책: [`../../product-specs/production-demo-login.md`](../../product-specs/production-demo-login.md) "staging 더미 계정 로그인"

## 변경

- `app/services/user_auth/phone_verification.py`: `STAGING_DUMMY_LOGIN_PHONES`, `is_staging_dummy_login_phone()` 추가,
  `demo_verification_code()`가 staging 더미 로그인에도 고정 코드를 돌려준다.
- 시나리오 AUTH-TS-052, AUTH-TS-053 추가.

## 검증

- `pytest tests/test_phone_verification.py tests/test_user_auth_integration.py`: 76 passed.
- `scripts/verify.sh`: 550 passed, 8 skipped.
- 배포 후 staging에서 `01090000097`로 `/v1/auth/login/send` → `/v1/auth/login/confirm`(`123456`) 확인 필요.
