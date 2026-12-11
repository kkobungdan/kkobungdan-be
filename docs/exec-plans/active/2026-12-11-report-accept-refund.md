# 게시글 신고 승인 시 환불 생성

> 상태: 구현 완료, staging 배포·확인 대기 (2026-12-11)
> 관련 문서: [`../../design-docs/refund-lifecycle.md`](../../design-docs/refund-lifecycle.md), [`../../product-specs/proposal-reporting.md`](../../product-specs/proposal-reporting.md), [`../../domain.md`](../../domain.md)

## 문제

기술 부채 TD-025를 해결한다. 해결과 함께 [트래커](../tech-debt-tracker.md)에서 지웠다.

게시글 신고는 공개 모집 중(`POSTED`/`OFFERED`)인 요청에만 할 수 있다. 두 상태 모두 입금이 확인된 뒤다.
그런데 신고 승인(`POST /v1/admin/proposal-reports/{id}/accept`)은 요청을 `REPORTED`로 내리기만 하고
환불을 만들지 않는다. 받은 돈을 돌려줄 대상이 남지 않아 관리자 웹의 환불 처리 목록에 나오지 않는다.

`REPORTED` 요청에 환불만 만들어서는 끝나지 않는다. 환불 완료 API는 요청이 `REFUND_PENDING`일 때만
처리하므로, 요청이 `REPORTED`로 남으면 완료할 수 없다.

## 결정

신고 승인도 입금 확인 후 취소와 같은 흐름을 탄다. 완료 처리 경로를 두 벌 만들지 않기 위해서다.

- 요청: `POSTED/OFFERED -> REFUND_PENDING`. 환불 완료 시 `REFUNDED`.
- 환불: `PENDING`, 사유 `PROPOSAL_REPORTED`, 금액은 수행비. 미션은 없다(매칭 전).
- 대기 지원 거절, 채팅방 종료 안내, 지원 이력이 없을 때의 행님 알림은 그대로 둔다.
- 신고로 내려간 요청인지는 요청 상태가 아니라 환불 사유(`PROPOSAL_REPORTED`)와 `ACCEPTED` 신고 기록으로 구분한다.
- 이미 신고 승인으로 내려간 요청의 다른 신고를 승인하면 신고 기록만 바꾼다. 판단 기준은 같은 요청에
  `ACCEPTED` 신고가 이미 있는지다(요청 상태는 이제 `REFUND_PENDING`/`REFUNDED`라 상태로 구분할 수 없다).
- `ProposalStatus.REPORTED` 값은 API 계약 호환을 위해 남겨 두되 새로 만들지 않는다. 제거는 [TD-029](../tech-debt-tracker.md)로 남긴다.
- 요청이 `REFUND_PENDING`이 되므로 환불이 끝날 때까지 행님은 탈퇴할 수 없다. TD-025가 짚은 "`REPORTED`는 탈퇴 종결이라 환불 계좌를 지우고 탈퇴할 수 있다"는 구멍도 함께 막힌다.

### 고려한 대안

- `REPORTED`를 유지하고 환불 완료 API가 `REPORTED`도 받게 한다: 환불 완료 전이가 두 갈래가 되고
  `REFUNDED`로 끝나면 결국 `REPORTED`도 사라진다. 상태 하나를 지키려고 완료 경로를 늘릴 이유가 없어 제외했다.

## 기존 데이터

마이그레이션 `0040_report_accept_refund`:

1. `refunds.reason` CHECK 허용값에 `PROPOSAL_REPORTED`를 더한다.
2. 환불이 없는 `REPORTED` 요청마다 `PENDING` 환불(`PROPOSAL_REPORTED`)을 만들고 요청을 `REFUND_PENDING`으로 바꾼다.
   `requested_at`은 그 요청의 마지막 신고 승인 시각, 없으면 마이그레이션 시각이다.
   여러 번 실행해도 결과가 같다(환불이 이미 있으면 건너뛴다).
3. 되돌리기는 `PROPOSAL_REPORTED` 환불이 모두 `PENDING`일 때만 한다. 이미 완료된 환불이 있으면 이체 기록을 지우게 되므로 중단한다.

## 앱·관리자 웹 영향

- 앱: 응답 형식 변경 없음. 앱은 `REPORTED`, `REFUND_PENDING`, `REFUNDED`를 모두 취소 배지로 보여준다.
  환불 완료 시 행님은 기존 환불 완료 알림·시스템 채팅을 받는다(새로 생기는 동작).
  `REFUND_PENDING` 동안 행님은 탈퇴할 수 없다(기존 환불 대기 정책과 같다).
- 관리자 웹: 환불 사유 `PROPOSAL_REPORTED` 라벨 추가. 신고 목록의 `proposalStatus`가 승인 후
  `REPORTED` 대신 `REFUND_PENDING`/`REFUNDED`로 온다. 이 값으로 "내려간 글"을 판단하던 화면이 있으면 신고 상태(`ACCEPTED`)로 바꿔야 한다.

## 작업

- [x] 원인 확인과 계획 작성
- [x] 문서: `refund-lifecycle.md`, `domain.md`, `proposal-reporting.md`, `api-spec/README.md`, `db-schema.md`, 시나리오(`PROPOSAL-TS-027` 변경, `PROPOSAL-TS-031~033` 추가)
- [x] Red: 시나리오 테스트 작성 후 실패 확인 (4건 실패)
- [x] Green: `RefundReason.PROPOSAL_REPORTED`, 신고 승인 로직, OpenAPI 설명·예시, 마이그레이션
- [x] 검증: `scripts/verify.sh all` (2026-12-11)
  - 정적 검사·시나리오 연결 477/477 통과
  - 전체 테스트 588 통과, 1 실패: `test_outbox_integration.py::test_concurrent_relays_publish_each_event_exactly_once`. 이번 변경과 무관한 동시성 테스트이며 단독 재실행에서 통과했다.
  - 마이그레이션: 로컬 검사 DB에서 `0039 → 0040` 업그레이드, 다운그레이드, 재업그레이드 확인
- [ ] staging 배포 후 기존 `REPORTED` 요청이 관리자 웹 환불 처리 목록에 나오는지 확인
- [ ] 관리자 웹: `PROPOSAL_REPORTED` 환불 사유 라벨 추가

## 검증

- `PROPOSAL-TS-027`: 승인하면 요청이 `REFUND_PENDING`, 대기 지원이 `REJECTED`, `PENDING` 환불(`PROPOSAL_REPORTED`, 수행비)이 생긴다.
- `PROPOSAL-TS-031`: 신고 승인으로 생긴 환불은 관리자 환불 목록에 나오고 완료하면 요청이 `REFUNDED`가 된다.
- `PROPOSAL-TS-032`: 이미 신고 승인으로 내려간 요청의 다른 신고를 승인하면 신고만 `ACCEPTED`가 되고 환불은 하나다.
- `PROPOSAL-TS-033`: 마이그레이션 백필이 환불 없는 `REPORTED` 요청에 환불을 만들고 `REFUND_PENDING`으로 바꾸며, 두 번 실행해도 같다.
