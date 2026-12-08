# 채팅 WebSocket 계약을 OpenAPI에 넣기

> 상태: 완료 (2026-12-08)
> 브랜치: `feat/chat-ws-openapi`
> 관련: [`chat-architecture.md` 실시간](../../design-docs/chat-architecture.md#실시간-chat-req-015017028), [`2026-11-17-chat-implementation.md`](../active/2026-11-17-chat-implementation.md)

## 문제

- iOS는 채팅 WebSocket(`/v1/chat/ws`)을 붙였지만 OpenAPI(Swagger)에 WebSocket 내용이 없다. 앱은 안내 문서를 손으로 옮겨 적어 디코딩을 검증하고 있어, 서버가 필드를 바꿔도 앱 계약 테스트가 알아채지 못한다.
- 서버 쪽도 실시간 이벤트를 dict로 직접 만들어서, 문서와 실제 이벤트가 어긋나도 테스트가 잡지 못한다.

## 목표

- 이벤트 5종을 `components/schemas`에 넣는다: `ChatMessageCreatedEvent`, `ChatRoomUpdatedEvent`, `ChatReadUpdatedEvent`, `ChatUnreadUpdatedEvent`, `ChatPingEvent`. 그리고 5종을 `type`으로 구분하는 `ChatRealtimeEvent`(oneOf + discriminator).
  - 필드마다 required·nullable을 정확히 표시한다. `type`은 이벤트마다 고정값(`const`와 값 1개짜리 `enum`)이다.
  - `message`는 `ChatMessageResponse`, 상태 값은 REST의 enum 스키마(`ChatRoomStatus`, `ChatRoomStatusReason`, `ProposalStatus`, `OfferStatus`)를 참조한다.
- `GET /v1/chat/ws` 경로를 넣는다: Bearer 보안, `101` 연결 성공, `403` 토큰 없음·만료·잘못됨. 설명에 close code, ping 주기, `version` 규칙, 재연결 후 REST 복구 규칙을 적는다.
- 서버는 같은 Pydantic 모델로 실시간 이벤트를 만든다. 스키마와 실제 이벤트가 하나의 정의를 쓴다.

## 설계

- `app/schemas/chat_realtime.py`: 이벤트 모델 5종. `type`은 `Literal`.
- `app/services/chat/chat_realtime.py`: dict 대신 위 모델로 이벤트를 만들고 `model_dump(by_alias=True, mode="json")`으로 보낸다.
- `app/core/openapi.py` `add_chat_websocket_contract()`: 모델의 JSON 스키마를 `components/schemas`에 더하고(이미 있는 이름은 덮어쓰지 않는다) `/v1/chat/ws` 경로를 추가한다. 경로에는 `x-websocket: true`를 붙인다. 전역 에러 응답(500 봉투)은 붙이지 않는다. 핸드셰이크 실패는 응답 봉투가 아니라 서버(uvicorn)의 HTTP 403이기 때문이다.
- 모든 REST 오퍼레이션에 성공 예시·에러 봉투·500을 요구하는 OpenAPI 테스트(API-TS-005·023)는 `x-websocket` 오퍼레이션을 건너뛴다.

## iOS 확인 질문 답

| 질문 | 답 |
|------|----|
| Q1 같은 계정 기기 2대 | 서버는 연결을 끊지 않는다. hub는 사용자별로 연결 여러 개를 두고 모든 연결에 같은 이벤트를 보낸다. "사용자당 연결 1개"는 "채팅방마다가 아니라 기기(앱)마다 연결 1개"라는 뜻이었다. 문서를 고친다 |
| Q2 close code | 서버가 보내는 코드는 `4401`(연결 중 토큰 만료)과 `1012`(서버 재시작·배포, uvicorn 종료 시)뿐이다. 다시 연결하면 안 되는 코드는 없다. 탈퇴한 사용자는 핸드셰이크에서 403으로 거부되고 토큰 갱신이 실패하므로 앱 흐름(로그아웃)으로 끝난다. 이용 정지 기능은 없다 |
| Q3 `message.roomId` | 있다. `ChatMessageResponse`와 같고 `roomId`는 필수다 |
| Q4 `statusReason` enum | 같다. `ChatRoomStatusReason`을 참조한다 |

## 검증

- `tests/test_openapi.py`: API-TS-038(경로), API-TS-039(이벤트 스키마), API-TS-040(`ChatRealtimeEvent` discriminator).
- 기존 실시간 통합 테스트(`tests/test_chat_integration.py`)가 그대로 통과한다(이벤트 모양이 바뀌지 않았다).
- `pytest` 전체 통과.
