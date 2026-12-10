# 채팅 신고

> 상태: 구현됨 (2026-12-10)
> 관련 문서: [`chat-requirements.md`](./chat-requirements.md), [`proposal-reporting.md`](./proposal-reporting.md), [`user-block.md`](./user-block.md), [`notification-policy.md`](./notification-policy.md#noti-req-002--채팅-신고-알림)

## 목적

채팅에서 욕설, 혐오 표현, 스팸 같은 부적절한 대화를 받은 사용자가 상대방을 신고하고, 관리자가 대화 내용을 보고 판단할 수 있게 한다.

## 사용자 흐름

- 행님과 꼬붕은 채팅방 안에서 상대방을 신고할 수 있다. 신고는 채팅 하나가 아니라 채팅방(상대방) 단위다.
- 신고 사유는 게시글 신고([`proposal-reporting.md`](./proposal-reporting.md))의 사유 목록을 함께 쓴다. 따로 두지 않으므로 게시글 신고 사유를 바꾸면 채팅 신고 사유도 같이 바뀐다.
  1. 광고 또는 스팸이에요
  2. 욕설이나 혐오 표현이 있어요
  3. 거짓 정보 같아요
  4. 부적절한 사진이나 내용이에요
  5. 기타
- 사유 선택은 필수다. 상세 사유 규칙도 게시글 신고와 같다. 상세 사유는 선택이지만 `requiresDetail`이 `true`인 사유(`기타`)를 고르면 필수가 되며, 입력하면 공백일 수 없고 500자 이내여야 한다.
- 같은 사용자는 같은 채팅방에 처리 대기 중(`PENDING`)인 신고가 있으면 다시 신고할 수 없다. 관리자가 처리한 뒤에는 다시 신고할 수 있다.
- 채팅방 참여자만 신고할 수 있다. 자기 자신은 신고할 수 없다.
- 채팅방 상태(`ACTIVE`, `INACTIVE`, `CLOSED`)나 차단 여부와 관계없이 언제든 신고할 수 있다.
- 신고한 사람에게는 접수와 관리자 처리 결과(승인·반려)를 알림으로 알린다([NOTI-REQ-002](./notification-policy.md#noti-req-002--채팅-신고-알림)).
- 신고당한 사람에게는 접수 사실을 알리지 않는다. 관리자가 승인했을 때만 경고 알림을 보낸다. 누가, 어느 채팅방에서 신고했는지는 알리지 않는다.

## 관리자 처리

- 신고는 `PENDING`으로 접수된다.
- 관리자는 관리자 웹에서 신고된 채팅방의 전체 대화를 보고 판단한다 ([`chat-requirements.md`의 CHAT-REQ-002](./chat-requirements.md#chat-req-002--채팅방-접근-권한)).
- 관리자가 승인하면 신고는 `ACCEPTED`, 반려하면 `REJECTED`가 된다.
- 승인·반려는 신고 기록을 바꾸고 알림을 보낸다. 채팅방 상태, 요청·지원·임무 상태, 차단 관계는 바꾸지 않는다.
  - 승인: 신고한 사람에게 처리 완료 알림, 신고당한 사람에게 경고 알림
  - 반려: 신고한 사람에게 검토 완료 알림
- 신고는 시스템 채팅을 만들지 않는다.

## 요구사항

#### CHAT-REQ-034 — 채팅방 신고

2026-12-10 iOS 채팅방 메뉴 요청으로 API를 정했다. 화면 흐름은 분쟁 접수와 같다: 사유 목록에서 하나 고르고, 상세 사유를 적고(기타면 필수), 제출하면 완료 화면.

- **Who:** 행님, 꼬붕 (채팅방 참여자), 관리자
- **When:** 채팅방 메뉴에서 "대화 신고"를 제출했을 때, 관리자가 신고를 처리할 때
- **What:**
  - 신고 사유 목록은 `GET /v1/chat-report-reasons`로 조회한다. 게시글 신고 사유(`GET /v1/proposal-report-reasons`)와 같은 목록·형식(`id`, `questionText`, `displayOrder`, `requiresDetail`)이다.
  - 신고는 `POST /v1/chat-room/{roomId}/reports`에 `{reasonQuestionId, detailReason}`을 보낸다. 신고 대상은 그 채팅방의 상대방이다.
  - 없는 채팅방은 `404 CHAT_ROOM_NOT_FOUND`, 참여자가 아니면 `403 FORBIDDEN`이다.
  - 없거나 비활성인 사유, `requiresDetail` 사유의 상세 사유 누락, 공백뿐이거나 500자를 넘는 상세 사유는 `400 VALIDATION_ERROR`다.
  - 같은 사람이 같은 채팅방에 처리 대기(`PENDING`) 신고가 있는데 다시 신고하면 `409 DUPLICATE_CHAT_REPORT`다. 동시에 두 번 보내도 하나만 접수된다.
  - 신고해도 채팅방 상태, 차단, 채팅 전송 여부는 바뀌지 않는다. 시스템 채팅은 만들지 않고, 신고한 사람에게 접수 알림만 보낸다([NOTI-REQ-002](./notification-policy.md#noti-req-002--채팅-신고-알림)).
  - 관리자는 `GET /v1/admin/chat-reports`로 신고 목록(상태·요청(`proposalId`)·검색어(`keyword`) 필터, 페이지)을 보고, `POST /v1/admin/chat-reports/{reportId}/accept`·`/reject`로 처리한다. 처리하면 NOTI-REQ-002의 결과 알림을 보낸다. 처리 대기가 아닌 신고는 `409 CHAT_REPORT_NOT_REVIEWABLE`, 없는 신고는 `404 CHAT_REPORT_NOT_FOUND`다.
  - 관리자는 신고의 채팅방 ID로 관리자 채팅 조회(`GET /v1/admin/chat-room/{roomId}/messages`)를 열어 대화를 확인한다.

## 범위 밖

- 승인된 신고에 따른 사용자 제재(이용 정지 등)는 별도 작업으로 한다.
- 신고와 차단은 별개다. 신고해도 자동으로 차단되지 않는다.

## 미결정 사항

- 관리자가 신고를 승인했을 때의 알림 외 조치. 2026-12-10 경고 알림만 먼저 정했다(NOTI-REQ-002). 아래는 신고·차단당한 사용자 정책([TD-028](../exec-plans/tech-debt-tracker.md))에서 정한다.
  - 신고된 채팅방을 `CLOSED`로 변경 (진행 중인 임무는 채팅 없이 계속)
  - 일정 기간 채팅·지원 제한 등 이용 정지 (별도 스펙 필요)
