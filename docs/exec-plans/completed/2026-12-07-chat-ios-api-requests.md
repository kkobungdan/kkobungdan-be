# iOS 채팅 API 요청 반영 (chatRoomId · proposalId 필터 · 채팅방 요약)

> 상태: 완료 (2026-12-07)
> 기준: [CHAT-REQ-031](../../product-specs/chat-requirements.md#chat-req-031--앱-화면에서-채팅방-찾기와-요청-요약), 시나리오 CHAT-TS-115~117 ([`test-scenarios.md`](../../domains/chat/test-scenarios.md))

## 배경

iOS 채팅이 실제 API로 바뀌면서 앱이 우회하던 세 가지를 서버가 직접 내려준다 (2026-12-07 iOS 요청). 모두 기존 응답에 필드·파라미터를 더하는 변경이라 배포된 앱과 DB 스키마에는 영향이 없다(마이그레이션 없음).

| # | 변경 | 대상 |
|---|------|------|
| 1 | `chatRoomId` 추가 | `OfferResponse`, `OfferSummaryResponse`, `OfferDetailResponse` |
| 2 | `proposalId` 쿼리 파라미터 추가 | `GET /v1/chat-room` |
| 3 | `errandFee`, `deadline` 추가 | `ChatRoomDetailResponse` |

## 결정

- `chatRoomId`는 nullable로 둔다. 운영 데이터는 지원 등록과 같은 트랜잭션에서 채팅방을 만들고 기존 지원도 `0037_backfill_chat_rooms`로 채웠으므로 항상 값이 있다. 다만 채팅방이 없는 데이터 이상에서 응답 전체가 500이 되지 않게 null을 허용한다.
- `proposalId` 필터는 기존 목록의 정렬·상태 포함·커서 페이지를 그대로 쓴다. 페이지 없이 전부 주는 별도 동작을 만들지 않아 응답 계약을 하나로 유지한다. 한 요청의 내 채팅방은 보통 `size` 최대값(50)보다 적다.
- `proposalId`가 다른 사람의 요청이거나 없는 요청이면 404가 아니라 빈 목록이다. 참여자 조건으로 거르는 목록이라 요청 존재 여부를 따로 알리지 않는다.

## 단계

- [x] 문서: CHAT-REQ-031, CHAT-TS-115~117, API 스펙·채팅 설계 문서 갱신
- [x] Red: 시나리오 3개 테스트 실패 확인
- [x] Green: 스키마·서비스·라우터·OpenAPI 예시 반영
- [x] 검증: `scripts/verify.sh all` 통과

## 검증 기록

- Red: CHAT-TS-115~117 3건 실패 확인 (`chatRoomId`·`errandFee` 없음, `proposalId` 무시로 전체 목록 반환).
- Green: 3건 통과. 지원 등록 응답 전체 모양을 비교하던 OFFER-TS-001은 `chatRoomId` 추가에 맞춰 기대값을 갱신.
- 회귀: `scripts/verify.sh all` — 시나리오 448/448 연결, 540 passed, 8 skipped, 실패 0 (OFFER-TS-001 갱신 뒤 `test_offer_integration.py`·`test_chat_integration.py` 재실행 152 passed).
- 실제 iOS 연동은 staging 배포 뒤 iOS 계약 테스트로 확인한다.

## 범위 밖

- iOS의 앱 아이콘 배지 합산(채팅 안읽음 + 알림 미읽음) 운영 배포 일정 확인은 코드 변경이 아니다. 배지 합산 코드는 staging에만 있고 `main`에는 아직 없다. `staging` → `main` 릴리스 시점은 별도로 정한다.
