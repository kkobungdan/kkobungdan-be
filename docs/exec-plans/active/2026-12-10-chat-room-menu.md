# 채팅방 메뉴 API (상단 고정 · 알림 끄기 · 대화 신고 · 차단)

> 상태: 진행 중 (2026-12-10)
> 기준: [CHAT-REQ-032·033](../../product-specs/chat-requirements.md#chat-req-032--채팅방-상단-고정), [CHAT-REQ-034](../../product-specs/chat-reporting.md#chat-req-034--채팅방-신고), [CHAT-REQ-035·036](../../product-specs/user-block.md#chat-req-035--차단과-해제), 시나리오 CHAT-TS-118~ ([`test-scenarios.md`](../../domains/chat/test-scenarios.md)), [`chat-architecture.md`](../../design-docs/chat-architecture.md)

## 배경

iOS 채팅방 메뉴에 상단 고정, 알림 끄기, 대화 신고, 차단을 넣는다(2026-12-10 iOS 요청). OpenAPI에 해당 API가 없어 서버에 추가한다. 대화 보관하기는 범위에서 뺐다.

차단과 채팅 신고는 정책 초안([`user-block.md`](../../product-specs/user-block.md), [`chat-reporting.md`](../../product-specs/chat-reporting.md))이 이미 있고 채팅 쪽은 `blocking.block_status` 자리와 skip된 테스트로 차단을 기다리고 있었다. 이번에 API와 저장소를 만들고 skip을 푼다.

## 결정 (2026-12-10)

| iOS 질문 | 결정 |
|----------|------|
| Q1 고정 방끼리 순서 | 마지막 채팅순. 목록은 `고정 여부 → 마지막 채팅 시각(없으면 생성 시각) → ID` 내림차순 |
| Q2 고정·알림 상태의 다른 기기 반영 | 실시간 이벤트 없음. 다른 기기는 목록·상세를 다시 불러올 때 반영한다 |
| Q3 신고 사유 | 게시글 신고 사유를 함께 쓴다(기존 초안). `GET /v1/chat-report-reasons`는 게시글 신고와 같은 목록을 돌려준다 |
| Q4 차단 범위 | 사용자 단위 (기존 초안) |
| Q5 차단 후 상대의 채팅 | 양쪽 모두 전송 불가(`409 CHAT_ROOM_NOT_SENDABLE`). 앱은 `blockStatus`로 입력창을 막는다 |
| Q6 차단당한 쪽 | 채팅방 응답 `blockStatus`가 `BLOCKED_BY_PARTNER`로 보인다. 지원 거부 문구는 누가 차단했는지 드러내지 않는다 |
| Q7 차단과 요청·지원 | 목록에서 숨기지 않는다. 한쪽이라도 차단했으면 새 지원과 매칭이 거부된다 |
| 알림 끄기 범위 | 상대가 보낸 일반 채팅 푸시만 끈다. 시스템 채팅(임무 안내) 푸시는 계속 보낸다 |

- iOS가 제안한 `isBlocked: boolean` 대신 이미 목록에 있는 `blockStatus`(`NONE`·`BLOCKED_BY_ME`·`BLOCKED_BY_PARTNER`)를 쓰고 상세에도 담는다. 내가 차단했는지는 `blockStatus == BLOCKED_BY_ME`다.
- 신고 요청 본문은 게시글 신고와 같은 이름(`reasonQuestionId`, `detailReason`)을 쓴다. iOS 예시의 `questionId`·`detail`과 다르다.
- 고정·알림 상태는 참여자별 컬럼(`orderer_pinned`·`runner_pinned`·`orderer_muted`·`runner_muted`)으로 `chat_rooms`에 둔다. 읽음 위치와 같은 방식이다. 바꿔도 채팅방 `version`은 올리지 않는다(상태·읽음 이벤트의 순서 값이라서).
- 차단·해제는 두 사람 사이의 채팅방마다 `chat.room.updated`를 기록한다. 이벤트에 받는 사람 기준 `blockStatus`를 더해 순서 값(`version`)으로 늦게 온 이벤트를 거를 수 있게 한다(CHAT-REQ-028).
- 관리자 채팅 신고 목록·승인·반려를 함께 만든다. 승인·반려는 신고 기록만 바꾼다(`chat-reporting.md`).

## 단계

- [x] 문서: 요구사항(CHAT-REQ-032~036), 시나리오(CHAT-TS-118~), API 스펙·에러 코드·에러 문구·채팅 설계·DB 스키마
- [x] Red: 새 시나리오 테스트와 차단 skip 해제, 실패 확인
- [x] Green: 마이그레이션 0038, 모델, 서비스, 라우터, OpenAPI 예시
- [x] 검증: `scripts/verify.sh all`, `scripts/verify.sh migration`

## 검증 기록

- Red: 새 시나리오와 차단 skip 해제 테스트 29개 실패 확인 (구현 전).
- Green: `scripts/verify.sh all` 580 passed. 시나리오 문서와 테스트 1:1 검사 통과.
- `scripts/verify.sh migration`: 빈 DB에서 `0037 → 0038_chat_room_menu` 적용 확인.
- 신고 알림 Red: NOTI-TS-033·034 3개 실패 확인. Green: `scripts/verify.sh all` 583 passed.
- 게시글 신고 승인 안내 Red: CHAT-TS-022·NOTI-TS-035 3개 실패 확인. Green: `scripts/verify.sh all` 585 passed, `scripts/verify.sh migration`에서 `0038 → 0039_proposal_reported_event` 적용 확인.
- 남은 일: iOS 연동 확인 뒤 `completed/`로 옮긴다.

## 추가: 채팅 신고 알림 (2026-12-10)

PR #17 리뷰 중 사용자 결정. 신고 승인 뒤 조치는 알림만 먼저 넣고, 채팅방 닫기·이용 정지는 정책을 세운 뒤 정한다.

- 신고한 사람: 접수·승인·반려 알림. 신고당한 사람: 승인 때만 경고 알림 ([NOTI-REQ-002](../../product-specs/notification-policy.md#noti-req-002--채팅-신고-알림))
- 기존 알림(`notifications`)으로 저장한다. 신고자와 채팅방이 드러나지 않게 채팅방·요청 ID를 담지 않는다.
- `notification_type`은 `VARCHAR(50)`이고 CHECK 제약이 없어 마이그레이션이 필요 없다.
- 알림을 눌러도 이동하지 않는다. 신고·차단당한 사용자 제재와 신고한 사람의 이동은 TD-028로 미룬다.

- [x] 문서: NOTI-REQ-002, NOTI-TS-033·034, `chat-reporting.md`, FCM payload
- [x] Red: NOTI-TS-033·034 실패 확인
- [x] Green: 알림 타입 4종, 신고·처리 시 알림 저장, 라우터 커밋 후 발송
- [x] 검증: `scripts/verify.sh all`

## 추가: 게시글 신고 승인 안내 (2026-12-10, TD-027 해결)

게시글 신고가 승인돼 요청이 내려가면 채팅방이 닫히는데 이유 안내가 없었다(TD-027). 사용자 결정:

- 열린 채팅방(대기 지원)마다 행님·꼬붕에게 시스템 채팅 `운영 정책에 따라 요청이 내려가 채팅이 종료됐어요.` (새 사건 `PROPOSAL_REPORTED`, 안읽음·푸시 포함, 푸시 제목은 상대 이름)
- 지원 이력이 없으면 행님에게 기존 알림 `proposal_reported`(제목 `요청이 내려갔어요.`, 본문 `운영 정책에 따라 요청이 내려갔어요.`, 요청 상세로 이동)
- `chat_messages.system_event`는 CHECK 제약이 있어 마이그레이션 `0039_proposal_reported_event`로 허용값을 넓힌다.

- [x] 문서: CHAT-REQ-021 표, NOTI-REQ-001, CHAT-TS-022 변경, NOTI-TS-035, FCM payload, TD-027 삭제
- [x] Red: CHAT-TS-022·NOTI-TS-035 실패 확인
- [x] Green: 사건·문구, 알림 타입, 신고 승인 시 저장, 라우터 커밋 후 발송, 마이그레이션 0039
- [x] 검증: `scripts/verify.sh all`, `scripts/verify.sh migration`

## 추가: 관리자 채팅 신고 목록 요청 필터 (2026-12-10)

관리자 웹 요청 상세 "신고 정보" 탭에서 그 요청의 게시글 신고와 채팅 신고를 함께 보여주려 한다(관리자 웹 요청). 게시글 신고 목록은 `proposalId`·`keyword`를 받지만 채팅 신고 목록은 `status`·`page`·`size`만 받았다.

- `GET /v1/admin/chat-reports`에 `proposalId`(선택)를 더한다. 채팅 신고에는 요청 ID가 없어 채팅방(`chat_rooms.proposal_id`)으로 거른다.
- `keyword`(선택)도 게시글 신고 목록과 같은 기준으로 더한다: 숫자면 신고 ID·요청 ID 일치, 그리고 신고자 ID·사유 문구·상세 사유 부분 일치.
- 응답 형태와 정렬(오래된 접수 순)은 그대로다. 마이그레이션은 없다.

- [x] 문서: API 스펙(게시글 신고 목록 쿼리 누락도 함께 채움), CHAT-REQ-034, 채팅 설계, CHAT-TS-134
- [x] Red: CHAT-TS-134 실패 확인
- [x] Green: 서비스·라우터
- [x] 검증: `scripts/verify.sh all` 586 passed

## 범위 밖

- 대화 보관하기
- 승인된 채팅 신고에 따른 제재(채팅방 닫기·이용 정지). 경고 알림만 넣었다 ([`chat-reporting.md` 미결정 사항](../../product-specs/chat-reporting.md#미결정-사항))
- 고정·알림 상태의 다른 기기 실시간 반영
