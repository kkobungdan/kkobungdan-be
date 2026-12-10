# 푸시 알림 규격 (iOS)

서버가 보내는 FCM 푸시의 형태와, 푸시·알림 목록을 눌렀을 때 이동할 화면을 정리한다.

## 푸시 종류 구분

푸시는 두 종류다. data의 키로 구분한다.

| 종류 | 구분 방법 | 알림 목록(`GET /v1/notifications`)에 남는지 |
|---|---|---|
| 알림 | `notification_type`이 있다 | 남는다 |
| 채팅 | `type`이 `"CHAT"`이다 | 남지 않는다. 채팅방에만 남는다 |

- data의 모든 값은 문자열이다(ID도 `"10"`처럼 문자열).
- 푸시 제목·본문은 서버가 정한 문구가 그대로 온다. 앱에서 다시 만들지 않는다.
- 배지 숫자는 서버가 정해서 보낸다: **알림 미읽음 수 + 채팅 안읽음 수**. 푸시 종류와 관계없이 같은 값이다.

## 1. 알림

```json
{"notification_type": "refund_completed", "proposal_id": "10"}
```

| 사건 | 받는 사람 | `notification_type` | data | 누르면 |
|---|---|---|---|---|
| 입금 확인·게시물 등록 완료 | 행님 | `payment_completed` | `proposal_id` | 해당 요청 상세 |
| 입금 독촉 | 행님 | `payment_reminder` | `proposal_id` | 홈 |
| 24시간 미입금 취소 | 행님 | `proposal_cancelled` | `proposal_id` | 홈 |
| 지원 전 행님 요청 취소 | 행님 | `proposal_cancelled_by_user` | `proposal_id` | 해당 요청 상세 |
| 지원 전 관리자 요청 취소 | 행님 | `proposal_cancelled_by_admin` | `proposal_id` | 해당 요청 상세 |
| 지원 전 환불 완료 | 행님 | `refund_completed` | `proposal_id` | 해당 요청 상세 |
| 지원 전 게시글 신고 승인(요청이 내려감) | 행님 | `proposal_reported` | `proposal_id` | 해당 요청 상세 |
| 채팅 신고 접수 | 신고한 사람 | `chat_report_received` | — | 이동 없음 |
| 채팅 신고 승인 | 신고한 사람 | `chat_report_accepted` | — | 이동 없음 |
| 채팅 신고 반려 | 신고한 사람 | `chat_report_rejected` | — | 이동 없음 |
| 채팅 신고 승인 | 신고당한 사람 | `chat_report_warning` | — | 이동 없음 |

- "이동 없음"은 알림 목록에 머문다는 뜻이다.
- **표에 없는 `notification_type`을 받으면 이동 없음으로 처리한다.** 타입은 앞으로 늘어날 수 있다.
- 지원 등록 이후의 사건(지원, 매칭, 미선정, 임무 완료, 분쟁 등)은 알림으로 오지 않는다. 아래 채팅 푸시로 온다. `offer_new`, `offer_accepted`, `proposal_matched` 같은 예전 타입은 과거 알림 목록에만 남아 있고 새로 오지 않는다.

### 채팅 신고 알림

- 신고당한 사람에게는 **누가, 어느 채팅방에서 신고했는지 보여주지 않는다.** 그래서 서버도 data에 채팅방·요청·지원 ID를 담지 않는다. 경고 알림을 눌러도 채팅방으로 이동하지 않는다.
- 신고당한 사람은 신고가 접수될 때는 알림을 받지 않는다. 관리자가 승인했을 때만 `chat_report_warning`을 받는다. 반려되면 아무 알림도 받지 않는다.

```json
{"notification_type": "chat_report_warning"}
```

### 알림 목록에서 눌렀을 때

알림 목록(`GET /v1/notifications`)의 항목도 위 표대로 이동한다.

- 항목의 `notification_type`으로 이동할 화면을 고른다.
- 요청 ID는 `data`에 JSON 문자열로 들어 있다. 예: `"data": "{\"proposal_id\":\"10\"}"`. 채팅 신고 알림은 `data`가 `null`이다.

### 테스트 발송 알림

테스트 알림 발송(`POST /v1/notifications/send`, 나에게 보내기)으로 받은 푸시는 data 형태가 다르다. 개발·확인용이다.

```json
{
  "notification_id": "123",
  "notification_type": "custom",
  "related_entity_type": "proposal",
  "related_entity_id": "10",
  "data_key": "value"
}
```

- `related_entity_type`, `related_entity_id`는 보낼 때 지정했을 때만 있다.
- 보낼 때 함께 넣은 값은 `data_` 접두사가 붙어서 온다.
- `notification_type`이 위 표에 없으면 이동 없음으로 처리한다.

## 2. 채팅

일반 채팅과 시스템 채팅(지원·매칭·임무 완료·분쟁 등의 안내)이 같은 형태로 온다.

```json
{"type": "CHAT", "roomId": "25", "messageId": "301", "seq": "7"}
```

| 키 | 설명 |
|---|---|
| `roomId` | 채팅방 ID. 누르면 이 채팅방으로 이동한다. 종료된 채팅방도 열어서 기록을 볼 수 있다 |
| `messageId` | 채팅 ID. 같은 푸시를 두 번 받았을 때 중복을 거르는 데 쓴다 |
| `seq` | 채팅방 안에서의 채팅 순번. 해당 채팅 위치를 찾는 데 쓸 수 있다 |

- 푸시 제목
  - 일반 채팅: 상대 이름
  - 시스템 채팅: 안내 제목이 있으면 그 제목(채팅 조회·실시간 응답의 `systemTitle`과 같다), 없으면 상대 이름
- 푸시 본문은 채팅 내용(`content`)이다.
- 같은 채팅방의 푸시는 하나로 묶인다(`apns-collapse-id`가 `chat-room-{roomId}`). 새 푸시가 이전 푸시를 대체한다.
- 채팅방 안의 안내 말풍선을 눌러 다른 화면으로 이동할 필요는 없다.
- 서버는 앱이 연결돼 있어도 푸시를 보낸다. 앱이 켜져 있을 때의 표시는 앱이 정한다.
  - 해당 채팅방을 보고 있으면 표시하지 않는다.
  - 앱의 다른 화면에 있으면 앱 안 배너로 보여준다.
  - 앱이 꺼져 있거나 백그라운드면 시스템 푸시로 보여준다.
- 사용자가 채팅방 알림을 끄면(`PUT /v1/chat-room/{roomId}/mute`) 그 채팅방의 상대 채팅 푸시는 오지 않는다. 시스템 채팅 푸시는 계속 온다.

## 3. 푸시가 오지 않는 경우

- 사용자가 앱 알림 설정을 끈 경우. 알림은 알림 목록에는 남고 푸시만 오지 않는다.
- 내가 보낸 채팅
- 매칭 미선정 안내를 받는 행님. 채팅방에 기록만 남는다.
- 서버에 FCM 토큰이 없는 경우. 로그인 후 `PATCH /v1/user/fcm-token`으로 토큰을 등록해야 한다.
