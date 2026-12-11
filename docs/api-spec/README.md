# OrderRun API 명세서

이 문서는 OrderRun 외부 API의 요청/응답 계약을 한 곳에서 확인하기 위한 진입점이자 통합 명세서다.

- Base URL: `/v1`
- Content-Type: `application/json`
- 인증: `Authorization: Bearer {access_token}`
- 에러 코드 정본: [`error-codes.md`](./error-codes.md)
- 구현 갭 점검: [`implementation-gaps.md`](./implementation-gaps.md)
- FCM 알림 payload: [`notification-fcm-payload.md`](./notification-fcm-payload.md)
- 도메인 정책 정본: [`../domain.md`](../domain.md)

## 공통 규칙

### 성공 응답

모든 성공 응답은 `ApiResponse<T>`를 기본 래퍼로 사용한다. 단, `DELETE /v1/offer/{offerId}`는 `204 No Content`로 본문을 반환하지 않는다.

```json
{
  "success": true,
  "data": {},
  "message": null
}
```

| 필드 | 타입 | 설명 |
|------|------|------|
| success | boolean | 성공 여부. 성공 응답은 `true` |
| data | object, array, null | API별 응답 데이터 |
| message | string, null | 처리 결과 메시지. 별도 메시지가 없으면 `null` |

`success`, `data`, `message`는 모든 JSON 성공 응답에 항상 포함한다. 값이 없는 필드와 응답 DTO의 nullable 필드는 생략하지 않고 `null`로 반환한다. 필드 누락은 계약에 해당 필드가 없다는 의미이고, `null`은 계약에 존재하지만 현재 값이 없다는 의미이므로 서로 구분한다.

`/docs`의 응답 예시도 같은 규칙을 따른다. 예시에 `null`로 적힌 필드는 계약에 존재하는 필드이므로 클라이언트 모델에 포함해야 한다. 예시에 아예 없는 키만 계약에 없는 필드다.

### 페이징 응답

페이징 목록은 `data`에 `PageResponse<T>`를 담아 반환한다.

| 필드 | 타입 | 설명 |
|------|------|------|
| content | array | 현재 페이지 데이터 목록 |
| totalElements | number | 전체 요소 수 |
| totalPages | number | 전체 페이지 수 |
| pageNumber | number | 현재 페이지 번호. 0부터 시작 |
| pageSize | number | 페이지 크기 |
| first | boolean | 첫 페이지 여부 |
| last | boolean | 마지막 페이지 여부 |

### 에러 응답

```json
{
  "success": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "에러 메시지",
    "details": "상세 정보"
  },
  "timestamp": "2026-05-30T12:00:00Z"
}
```

| 필드 | 타입 | 설명 |
|------|------|------|
| success | boolean | 실패 응답은 `false` |
| error.code | string | 클라이언트가 분기하는 유일한 기준. 전체 목록은 [`error-codes.md`](./error-codes.md) |
| error.message | string | 사용자에게 그대로 노출 가능한 한국어 문구. 분기 조건으로 쓰지 않는다 |
| error.details | string, null | 상세 정보. 대부분 `null`이며 검증 실패 시 `"필드명: 사유"` |
| timestamp | string | 에러 발생 시각 |

라우트 404·405와 서버 내부 미처리 예외를 포함해 **모든** 실패 응답이 이 봉투를 탄다.
코드별 의미와 인증 실패 시 강제 로그아웃 판정 규칙은 [`error-codes.md`](./error-codes.md)를 정본으로 한다.

### Swagger 문서화 규칙

Swagger UI는 `/docs`, OpenAPI JSON은 `/openapi.json`에서 확인한다.

- API 제목과 전체 설명은 `app/main.py`의 `FastAPI(...)` 설정을 사용한다.
- API별 요약과 설명은 `app/api/v1/*` 라우터 데코레이터의 `summary`, `description`을 사용한다.
- 요청/응답 필드 설명은 `app/schemas/*`의 Pydantic `Field(description=...)`을 사용한다.
- 각 API 요청/응답은 endpoint별 독립 DTO를 기준으로 문서화하며, API DTO가 다른 API DTO를 상속해 계약을 공유하지 않는다.
- 모든 2xx JSON 성공 응답은 예시가 필수다.
- 성공 응답이 상태, 분기, 메시지, `data` shape별로 여러 케이스를 가지면 `app/core/openapi.py`의 `success_response_examples()`로 케이스별 예시를 모두 문서화한다.
- 단일 성공 응답 예시는 실제 통합 테스트의 응답 구조를 기준으로 `app/core/openapi.py`의 `success_response()`와 고정 예시 상수를 사용한다.
- 모든 4xx/5xx 실패 응답은 해당 endpoint에서 발생 가능하다고 선언한 실패 케이스별 예시가 필수다.
- 실패 응답 예시는 `app/core/openapi.py`의 `error_responses()`로 생성하며, 에러 코드와 메시지는 `app/core/errors.py`의 `AppError` 카탈로그를 기준으로 한다.
- 같은 HTTP status 안에 여러 실패 원인이 있으면 `examples` key를 에러 케이스 단위로 분리한다.
- Swagger 실패 응답 예시는 실제 예외 핸들러 응답과 같은 `success/error/timestamp` 형태를 유지한다.
- 요청 검증 실패는 실제 예외 핸들러와 동일하게 400 실패 응답으로 문서화하며, FastAPI 기본 422 문서는 노출하지 않는다.

### 인증 예외

아래 API는 인증 없이 호출할 수 있다.

- `GET /v1/health`
- `POST /v1/auth/signup/send`
- `POST /v1/auth/signup/confirm`
- `POST /v1/auth/login/send`
- `POST /v1/auth/login/confirm`
- `POST /v1/auth/refresh`

그 외 API는 Bearer access token이 필요하다.

### 공통 쿼리 파라미터

| 파라미터 | 타입 | 필수 | 기본값 | 설명 |
|----------|------|------|--------|------|
| page | integer | X | 0 | 페이지 번호 |
| size | integer | X | 컨트롤러 기본값 | 페이지 크기 |
| sort | string | X | API별 기본값 | Spring Pageable 정렬. 예: `createdAt,desc` |

## 공통 스키마

### AuthVerificationSendResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| phone | string | 정규화된 전화번호 |
| expiresAt | string | 인증 코드 만료 시각. ISO-8601 Instant |

### AuthTokenResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| accessToken | string | API 인증에 사용할 access token |
| refreshToken | string | access token 갱신에 사용할 refresh token |
| tokenType | string | 토큰 타입. 현재 `Bearer` |
| expiresIn | number | access token 만료까지 남은 시간. 밀리초 |
| userId | string | 로그인 사용자 ID |

### TokenRefreshResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| accessToken | string | 새 access token |
| expiresIn | number | access token 만료까지 남은 시간. 밀리초 |

### UserDetailResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | string | 사용자 ID |
| name | string | 사용자 이름 |
| phone | string | 정규화된 전화번호 |
| phoneVerifiedAt | string, null | 전화번호 인증 완료 시각 |
| createdAt | string | 가입 시각 |
| lastLoginAt | string, null | 마지막 로그인 시각 |
| alarmEnabled | boolean | 알람 수신 동의 여부 |
| level | number | 성공 완료한 꼬붕 Offer 수 기반 레벨 |

### UserWithdrawalReasonQuestionResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 탈퇴 사유 ID |
| questionText | string | 탈퇴 사유 문구 |
| displayOrder | number | 클라이언트 표시 순서 |
| requiresDetail | boolean | 상세 사유 필수 여부 |

### UserWithdrawalRequest

`DELETE /v1/user`에 반드시 전달한다. 사유 선택은 필수라 body 없이 호출하면 `VALIDATION_ERROR`다.

| 필드 | 타입 | 필수 | 설명 |
|------|------|------|------|
| reasonQuestionId | number | O | 활성 탈퇴 사유 ID |
| detailReason | string | X | 선택 상세 사유. 최대 500자. 해당 사유의 `requiresDetail`이 `true`이면 필수 |

### UserWithdrawalResponse

`DELETE /v1/user`의 응답이다. 신고(`ProposalReportResponse`)·분쟁(`DisputeEvidenceResponse`)과 사유 3종 필드명을 공유한다.
탈퇴 사유는 필수 입력이라 사유 3종 중 `detailReason`만 `null`일 수 있다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 탈퇴 이력 ID |
| userId | string | 탈퇴한 사용자 ID |
| reasonQuestionId | number | 선택한 탈퇴 사유 ID |
| reasonQuestionText | string | 선택한 탈퇴 사유 문구 |
| detailReason | string \| null | 입력한 상세 사유 |
| withdrawnAt | string | 탈퇴 처리 시각 |

### ProposalResponse

앱 Proposal API가 사용하는 응답이다. 관리자 API는 필드 구성이 같더라도 이 타입을 공유하지 않는다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Proposal ID |
| title | string | 공고 제목 |
| content | string | 요청 상세 내용 |
| deadline | string | 수행 마감 시각. ISO-8601 Instant |
| errandFee | number | 꼬붕에게 지급할 심부름비 |
| status | string | Proposal 상태. `ProposalStatus` 참조 |

### AdminProposalResponse

관리자 API 전용 요청 응답이다. 현재 wire 필드는 `ProposalResponse`와 같지만 독립된 계약으로
관리하므로 이후 관리자 웹 요구사항만 별도로 변경할 수 있다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Proposal ID |
| title | string | 공고 제목 |
| content | string | 요청 상세 내용 |
| deadline | string | 수행 마감 시각. ISO-8601 Instant |
| errandFee | number | 꼬붕에게 지급할 심부름비 |
| status | string | Proposal 상태. `ProposalStatus` 참조 |

### ProposalOwnResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Proposal ID |
| ordererId | string | 작성자 사용자 ID |
| ordererName | string, null | 행님 사용자 이름 |
| ordererLevel | number | 행님 사용자 레벨 |
| title | string | 공고 제목 |
| content | string | 요청 상세 내용 |
| deadline | string | 수행 마감 시각 |
| errandFee | number | 심부름비 |
| status | string | Proposal 상태 |
| offerCount | number | 연결된 Offer 개수 |
| offers | array | `ProposalOwnOfferResponse[]` |
| createdAt | string | 생성 시각 |
| updatedAt | string | 수정 시각 |

### ProposalOwnOfferResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Offer ID |
| proposalId | number | 대상 Proposal ID |
| runnerId | string | Offer 제출 꼬붕 ID |
| runnerName | string, null | Offer 제출 꼬붕 이름 |
| runnerLevel | number | Offer 제출 꼬붕 레벨 |
| status | string | Offer 상태 |
| createdAt | string | Offer 생성 시각 |

### ProposalDetailResponse

`ProposalResponse`와 동일한 필드에 다음 필드를 추가로 반환한다.

| 필드 | 타입 | 설명 |
|------|------|------|
| ordererId | string | 행님 사용자 ID |
| ordererName | string, null | 행님 사용자 이름 |
| ordererLevel | number | 행님 사용자 레벨 |
| matchedAt | string, null | Offer 수락으로 매칭된 시각 |
| runnerConfirmedAt | string, null | 꼬붕이 임무를 완료한 시각 |
| ordererConfirmedAt | string, null | 행님이 임무 완료를 확인한 시각 |
| disputedAt | string, null | 분쟁 접수 시각 |
| resolvedAt | string, null | 분쟁 해결 시각 |
| openChatUrl | string, null | 매칭 당사자에게만 반환되는 카카오톡 오픈채팅방 링크 |
| offers | array | `ProposalOwnOfferResponse[]` |

### OfferResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Offer ID |
| proposalId | number | 대상 Proposal ID |
| ordererId | string | 대상 Proposal 행님 ID |
| ordererName | string, null | 대상 Proposal 행님 이름 |
| ordererLevel | number | 대상 Proposal 행님 레벨 |
| runnerId | string | Offer 제출 꼬붕 ID |
| runnerName | string, null | Offer 제출 꼬붕 이름 |
| runnerLevel | number | Offer 제출 꼬붕 레벨 |
| status | string | Offer 상태. `OfferStatus` 참조 |
| acceptedAt | string, null | 오더가 Offer를 수락한 시각 |
| runnerConfirmedAt | string, null | 꼬붕이 임무를 완료한 시각 |
| ordererConfirmedAt | string, null | 행님이 임무 완료를 확인한 시각 |
| disputedAt | string, null | 분쟁 접수 시각 |
| resolvedAt | string, null | 분쟁 해결 시각 |
| chatRoomId | number, null | 이 지원의 채팅방 ID. 지원할 때 만들어지므로 항상 값이 있다. 채팅방이 없는 데이터 이상이면 null |
| createdAt | string | Offer 생성 시각 |

### OfferSummaryResponse

Offer 조회 API에서 사용하는 응답이다. `OfferResponse`와 동일한 timestamp 계약을 사용하며, 오픈채팅방 링크는 반환하지 않는다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | Offer ID |
| proposalId | number | 대상 Proposal ID |
| ordererId | string | 대상 Proposal 행님 ID |
| ordererName | string, null | 대상 Proposal 행님 이름 |
| ordererLevel | number | 대상 Proposal 행님 레벨 |
| runnerId | string | Offer 제출 꼬붕 ID |
| runnerName | string, null | Offer 제출 꼬붕 이름 |
| runnerLevel | number | Offer 제출 꼬붕 레벨 |
| status | string | Offer 상태. `OfferStatus` 참조 |
| acceptedAt | string, null | 행님이 Offer를 수락한 시각 |
| runnerConfirmedAt | string, null | 꼬붕이 임무를 완료한 시각 |
| ordererConfirmedAt | string, null | 행님이 임무 완료를 확인한 시각 |
| disputedAt | string, null | 분쟁 접수 시각 |
| resolvedAt | string, null | 분쟁 해결 시각 |
| chatRoomId | number, null | 이 지원의 채팅방 ID. 지원할 때 만들어지므로 항상 값이 있다. 채팅방이 없는 데이터 이상이면 null |
| createdAt | string | Offer 생성 시각 |

### OfferDetailResponse

상세 조회에서는 `OfferSummaryResponse`와 동일한 필드(`chatRoomId` 포함)에 다음 필드를 추가로 반환한다.

| 필드 | 타입 | 설명 |
|------|------|------|
| openChatUrl | string, null | 매칭 당사자에게만 반환되는 카카오톡 오픈채팅방 링크 |

### OfferAcceptResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| proposalId | number | 연결된 Proposal ID |
| offerId | number | 수락된 Offer ID |
| proposalStatus | string | 수락 후 Proposal 상태 |
| acceptedOfferStatus | string | 수락된 Offer 상태 |
| rejectedOfferCount | number | 자동 거절된 다른 Offer 개수 |
| ordererId | string | 행님 사용자 ID 스냅샷 |
| ordererName | string, null | 행님 사용자 이름 |
| ordererLevel | number | 행님 사용자 레벨 |
| runnerId | string | 꼬붕 사용자 ID 스냅샷 |
| runnerName | string, null | 꼬붕 사용자 이름 |
| runnerLevel | number | 꼬붕 사용자 레벨 |
| acceptedAt | string | Offer 수락 시각 |

### ChatRoomDetailResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 채팅방 ID |
| proposalId | number | 요청 ID |
| offerId | number | 지원 ID |
| proposalTitle | string | 요청 제목 |
| errandFee | number | 요청 심부름비. `ProposalDetailResponse.errandFee`와 같다 |
| deadline | string | 요청 마감 시각. `ProposalDetailResponse.deadline`과 같다 |
| myRole | string | 이 채팅방에서 나의 역할 (`ORDERER`, `RUNNER`) |
| partnerId | string | 상대 사용자 ID |
| partnerName | string | 상대 이름. 탈퇴했으면 `"탈퇴한 사용자"` |
| status | string | 채팅방 상태 (`ACTIVE`, `INACTIVE`, `CLOSED`) |
| statusReason | string, null | 상태 이유 ([`chat-requirements.md`](../product-specs/chat-requirements.md#상태-이유-statusreason)) |
| proposalStatus | string | 요청 상태 |
| offerStatus | string | 지원 상태 |
| lastSeq | number | 마지막 채팅 순번 |
| myLastReadSeq | number | 내가 마지막으로 읽은 채팅 순번 |
| partnerLastReadSeq | number | 상대가 마지막으로 읽은 채팅 순번 |
| isPinned | boolean | 내가 이 채팅방을 상단 고정했는지 (CHAT-REQ-032) |
| isMuted | boolean | 내가 이 채팅방의 알림을 껐는지 (CHAT-REQ-033) |
| blockStatus | string | `NONE`, `BLOCKED_BY_ME`, `BLOCKED_BY_PARTNER`. 둘 다 차단했으면 `BLOCKED_BY_ME` |
| createdAt | string | 생성 시각 |

### ChatRoomListResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| content | ChatRoomListItemResponse[] | 채팅방 목록 |
| nextCursor | string, null | 다음 페이지 커서. 마지막 페이지면 null |

### ChatRoomListItemResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 채팅방 ID |
| proposalId | number | 요청 ID |
| offerId | number | 지원 ID |
| proposalTitle | string | 요청 제목 |
| myRole | string | `ORDERER`, `RUNNER` |
| partnerId | string | 상대 사용자 ID |
| partnerName | string | 상대 이름. 탈퇴했으면 `"탈퇴한 사용자"` |
| lastMessage | ChatLastMessageResponse, null | 마지막 채팅. 채팅이 없으면 null |
| lastMessageAt | string, null | 마지막 채팅 시각 |
| unreadCount | number | 내 안읽음 수 |
| status | string | 채팅방 상태 |
| statusReason | string, null | 상태 이유 |
| proposalStatus | string | 요청 상태 |
| offerStatus | string | 지원 상태 |
| blockStatus | string | `NONE`, `BLOCKED_BY_ME`, `BLOCKED_BY_PARTNER`. 둘 다 차단했으면 `BLOCKED_BY_ME` |
| isPinned | boolean | 내가 이 채팅방을 상단 고정했는지 |
| isMuted | boolean | 내가 이 채팅방의 알림을 껐는지 |
| createdAt | string | 채팅방 생성 시각 |

### ChatLastMessageResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 채팅 ID |
| seq | number | 순번 |
| type | string | `USER`, `SYSTEM` |
| senderId | string, null | 보낸 사람. 시스템 채팅은 null |
| content | string | 내용. 시스템 채팅은 보는 사람에 맞는 문구 |
| createdAt | string | 전송 시각 |

### ChatMessageListResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| content | ChatMessageResponse[] | 채팅. 저장 순서(`seq` 오름차순) |
| hasPrevious | boolean | 첫 채팅보다 앞선 채팅이 있는지 |

### ChatMessageResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 채팅 ID. 앱의 중복 제거 기준 |
| roomId | number | 채팅방 ID |
| seq | number | 채팅방 안의 저장 순서 |
| type | string | `USER`(일반 채팅), `SYSTEM`(시스템 채팅) |
| senderId | string, null | 보낸 사람. 시스템 채팅은 null |
| content | string | 내용. 시스템 채팅은 보는 사람(행님/꼬붕)에 맞는 문구 |
| systemEvent | string, null | 시스템 채팅 사건 코드 (예: `OFFER_CREATED`) |
| createdAt | string | 전송 시각 |

### ChatRoomPreferenceResponse

채팅방 고정·알림 끄기 API의 응답이다. 내 설정만 담는다.

| 필드 | 타입 | 설명 |
|------|------|------|
| roomId | number | 채팅방 ID |
| isPinned | boolean | 내 상단 고정 여부 |
| isMuted | boolean | 내 알림 끄기 여부 |

### ChatReportResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 신고 ID |
| roomId | number | 신고한 채팅방 ID |
| reasonQuestionId | number | 선택한 신고 사유 ID |
| reasonQuestionText | string | 선택한 신고 사유 문구 |
| detailReason | string, null | 상세 사유 |
| status | string | `PENDING`, `ACCEPTED`, `REJECTED` |
| createdAt | string | 신고 접수 시각 |

### AdminChatReportResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 신고 ID |
| roomId | number | 신고한 채팅방 ID. 관리자 채팅 조회에 쓴다 |
| proposalId | number | 채팅방의 요청 ID |
| reporterId | string | 신고한 사용자 ID |
| reporterName | string | 신고한 사용자 이름. 이름이 없으면 `"탈퇴한 사용자"` |
| reportedUserId | string | 신고당한 사용자(채팅방 상대) ID |
| reportedUserName | string | 신고당한 사용자 이름. 이름이 없으면 `"탈퇴한 사용자"` |
| reasonQuestionId | number | 선택한 신고 사유 ID |
| reasonQuestionText | string | 선택한 신고 사유 문구 |
| detailReason | string, null | 상세 사유 |
| status | string | `PENDING`, `ACCEPTED`, `REJECTED` |
| createdAt | string | 신고 접수 시각 |
| reviewedAt | string, null | 관리자 처리 시각 |

### BlockedUserResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| userId | string | 차단한 사용자 ID |
| name | string | 이름. 탈퇴했으면 `"탈퇴한 사용자"` |
| blockedAt | string | 처음 차단한 시각 |

### OutboxDeliveryResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 전달 기록 ID |
| eventId | string | 이벤트 ID (UUID) |
| eventType | string | 이벤트 유형 (예: `chat.message.created`) |
| aggregateType | string | 대상 종류 (예: `chat_room`) |
| aggregateId | string | 대상 ID (순서 키) |
| consumer | string | 전달 대상 (예: `chat.push`) |
| status | string | `PENDING`, `PROCESSING`, `SUCCEEDED`, `FAILED`, `SKIPPED`, `DEAD` |
| attempts | number | 이번 회차의 시도 횟수. 수동 재처리 때 0 |
| lastError | string, null | 마지막 오류 |
| skipReason | string, null | `SKIPPED` 이유 (예: `expired`) |
| manualRetryCount | number | 수동 재처리 횟수 |
| occurredAt | string | 이벤트 발생 시각 |
| nextAttemptAt | string, null | 다음 시도 시각 (`FAILED`일 때) |
| finishedAt | string, null | 끝난 시각 (`SUCCEEDED`·`SKIPPED`·`DEAD`) |

### OutboxBulkRetryResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| consumer | string | 전달 대상 |
| retriedCount | number | 다시 처리하도록 바꾼 DEAD 전달 수 |

### DisputeEvidenceResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 분쟁 증빙 ID |
| proposalId | number | 연결된 Proposal ID |
| offerId | number | 연결된 Offer ID |
| actorId | string | 분쟁을 접수한 사용자 ID |
| reasonQuestionId | number | 선택한 분쟁 사유 질문 ID |
| reasonQuestionText | string | 선택한 분쟁 사유 질문 내용 |
| detailReason | string, null | 입력한 상세 사유 |
| createdAt | string | 분쟁 증빙 생성 시각 |

신고(`ProposalReportResponse`)·탈퇴(`UserWithdrawalResponse`)와 사유 3종(`reasonQuestionId`, `reasonQuestionText`, `detailReason`) 필드명과 입력 정책을 공유한다. 사유 선택은 필수이고 상세 사유는 `requiresDetail`이 `true`인 사유(기타)에서만 필수라, `detailReason`만 `null`일 수 있다.

### SettlementAccountResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| bankName | string | 은행명 |
| accountHolder | string | 계좌주명 |
| maskedAccountNumber | string | 마스킹된 계좌번호 |
| updatedAt | string | 수정 시각 |

### SettlementBankNamesResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| bankNames | string[] | 정산 계좌 등록에 사용할 수 있는 은행명 목록 |

### TermsAgreementResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| userId | string | 사용자 ID |
| termsOfService | boolean | 이용약관 동의 여부 |
| privacyPolicy | boolean | 개인정보처리방침 동의 여부 |
| paymentRefundPolicy | boolean | 결제/환불지급정책 동의 여부 |
| agreedAt | string | 약관 동의 시각 |

### DisputeSurveyQuestionResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 질문 ID |
| targetType | string | 질문 대상. `ORDER` 또는 `RUNNER` |
| questionText | string | 질문 내용 |
| displayOrder | number | 클라이언트 표시 순서 |
| requiresDetail | boolean | 상세 사유 필수 여부. `기타` 문항만 `true` |

### ProposalReportReasonQuestionResponse

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 신고 사유 ID |
| questionText | string | 신고 사유 문구 |
| displayOrder | number | 클라이언트 표시 순서 |
| requiresDetail | boolean | 상세 사유 필수 여부. `기타` 문항만 `true` |

### ProposalReportResponse

앱의 신고 생성 API가 사용하는 응답이다. 관리자 API는 필드 구성이 같더라도 이 타입을 공유하지 않는다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 신고 ID |
| proposalId | number | 신고 대상 Proposal ID |
| reporterId | string | 신고 사용자 ID |
| reporterName | string, null | 신고 사용자 이름. 관리자 조회에서만 채워진다 |
| reasonQuestionId | number | 선택한 신고 사유 ID |
| reasonQuestionText | string | 선택한 신고 사유 문구 |
| detailReason | string, null | 선택 상세 사유 |
| status | string | `PENDING`, `ACCEPTED`, `REJECTED` |
| createdAt | string | 신고 접수 시각 |
| reviewedAt | string, null | 관리자 검토 시각 |
| proposalStatus | string, null | 신고 대상 Proposal 상태. 관리자 목록 조회에서만 채워진다 |

### AdminProposalReportResponse

관리자 API 전용 신고 응답이다. 현재 wire 필드는 `ProposalReportResponse`와 같지만 독립된 계약이다.
관리자 응답의 `reporterName`은 필수 문자열이며, 저장된 이름이 없을 때 `"탈퇴한 사용자"`를 반환한다.

| 필드 | 타입 | 설명 |
|------|------|------|
| id | number | 신고 ID |
| proposalId | number | 신고 대상 Proposal ID |
| reporterId | string | 신고 사용자 ID |
| reporterName | string | 신고 사용자 이름. 이름이 없으면 `"탈퇴한 사용자"` |
| reasonQuestionId | number | 선택한 신고 사유 ID |
| reasonQuestionText | string | 선택한 신고 사유 문구 |
| detailReason | string, null | 선택 상세 사유 |
| status | string | `PENDING`, `ACCEPTED`, `REJECTED` |
| createdAt | string | 신고 접수 시각 |
| reviewedAt | string, null | 관리자 검토 시각 |
| proposalStatus | string, null | 신고 대상 Proposal 상태 |

## API 목록

### Health API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 헬스체크 | `GET` | `/v1/health` | 불필요 | `200 OK` | `{ "status": "UP" }` |

### Auth API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 회원가입 인증코드 발송 | `POST` | `/v1/auth/signup/send` | 불필요 | `200 OK` | `AuthVerificationSendResponse` |
| 회원가입 인증코드 확인 | `POST` | `/v1/auth/signup/confirm` | 불필요 | `200 OK` | `AuthTokenResponse` |
| 로그인 인증코드 발송 | `POST` | `/v1/auth/login/send` | 불필요 | `200 OK` | `AuthVerificationSendResponse` |
| 로그인 인증코드 확인 | `POST` | `/v1/auth/login/confirm` | 불필요 | `200 OK` | `AuthTokenResponse` |
| 토큰 갱신 | `POST` | `/v1/auth/refresh` | 불필요 | `200 OK` | `TokenRefreshResponse` |
| 로그아웃 | `POST` | `/v1/auth/logout` | 필요 | `200 OK` | `null` |

### User API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 알림 설정 변경 | `PATCH` | `/v1/user/alarm` | 필요 | `200 OK` | `null` |
| 사용자 닉네임 수정 | `PATCH` | `/v1/user/name` | 필요 | `200 OK` | `null` |
| FCM 토큰 갱신 | `PATCH` | `/v1/user/fcm-token` | 필요 | `200 OK` | `null` |
| 사용자 프로필 조회 | `GET` | `/v1/user/detail` | 필요 | `200 OK` | `UserDetailResponse` |
| 회원 탈퇴 사유 조회 | `GET` | `/v1/user/withdrawal-reasons` | 필요 | `200 OK` | `UserWithdrawalReasonQuestionResponse[]` |
| 회원 탈퇴 | `DELETE` | `/v1/user` | 필요 | `200 OK` | `UserWithdrawalResponse` |
| 사용자 차단 | `POST` | `/v1/user/{userId}/block` | 필요 | `200 OK` | `BlockedUserResponse` |
| 사용자 차단 해제 | `DELETE` | `/v1/user/{userId}/block` | 필요 | `204 No Content` | 없음 |
| 차단 목록 조회 | `GET` | `/v1/user/blocks` | 필요 | `200 OK` | `BlockedUserResponse[]` (최근 차단 순) |

차단은 사용자 단위다 ([`user-block.md`](../product-specs/user-block.md)). 이미 차단했어도 `200`이고 처음 차단 시각을 유지한다. 해제는 차단이 없거나 없는 사용자여도 `204`다. 자기 자신은 `400 SELF_BLOCK_NOT_ALLOWED`, 없거나 탈퇴한 사용자 차단은 `404 BLOCK_TARGET_NOT_FOUND`다. 한쪽이라도 차단하면 두 사람 사이의 채팅 전송(`409 CHAT_ROOM_NOT_SENDABLE`), 새 지원(`403 OFFER_BLOCKED`), 대기 지원 매칭(`403 OFFER_MATCH_BLOCKED`)이 거부된다. 채팅방·요청·지원 목록에서는 숨기지 않는다.

회원 탈퇴는 `UserWithdrawalRequest`로 사유를 필수로 받아 탈퇴 사유 이력을 저장하고, 개인정보를 즉시 삭제하며, 거래 활동은 작성자를 `탈퇴한 사용자`로 익명화해 유지한다. 탈퇴 시 자동 취소하는 대상은 대기 중인 지원(Offer `WAITING`)뿐이며, 요청(Proposal)은 자동 취소하지 않는다. 입금 확인 대기(`HOLDING`) 요청을 포함해 종결되지 않은 요청·지원, 미처리 환불 또는 수행비 지급이 있으면 사유별 `409 USER_WITHDRAWAL_BLOCKED_*` 코드를 반환한다. 요청이 취소(`CANCELLED`)되었더라도 입금 대조 대기(Refund `REVIEW`)나 환불 대기(`PENDING`)가 남아 있으면 탈퇴할 수 없다. 자세한 규칙은 [`../domains/user-auth/withdrawal-policy.md`](../domains/user-auth/withdrawal-policy.md)를 따른다.

### Terms API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 약관 동의 | `POST` | `/v1/terms` | 필요 | `201 Created` | `TermsAgreementResponse` |

### Dispute Survey API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 분쟁 설문 질문 조회 | `GET` | `/v1/dispute-survey/questions?targetType={targetType}` | 필요 | `200 OK` | `DisputeSurveyQuestionResponse[]` |
| 분쟁 증빙 상세 조회 | `GET` | `/v1/dispute-evidence?proposalId={id}` 또는 `/v1/dispute-evidence?offerId={id}` | 필요. 거래 당사자만 가능 | `200 OK` | `DisputeEvidenceResponse` |

### Proposal API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 요청 게시글 목록 조회 | `GET` | `/v1/proposal` | 필요 | `200 OK` | `PageResponse<ProposalResponse>` |
| 요청 게시글 상세 조회 | `GET` | `/v1/proposal/{id}` | 필요 | `200 OK` | `ProposalDetailResponse` |
| 내 요청 게시글 목록 조회 | `GET` | `/v1/proposal/own` | 필요 | `200 OK` | `PageResponse<ProposalOwnResponse>` |
| 요청 게시글 등록 | `POST` | `/v1/proposal` | 필요. 정산·환불 계좌 등록 필수 | `201 Created` | `ProposalResponse` |
| 요청 게시글 수정 | `PUT` | `/v1/proposal/{id}` | 필요. 작성자만 가능 | `200 OK` | `ProposalResponse` |
| 요청 게시글 취소 | `POST` | `/v1/proposal/{id}/cancel` | 필요. 작성자만 가능 | `200 OK` | `ProposalResponse` |
| 행님 수령 확인 | `POST` | `/v1/proposal/{id}/confirm-received` | 필요. 작성자만 가능 | `200 OK` | `ProposalDetailResponse` |
| 행님 분쟁 접수 | `POST` | `/v1/proposal/{id}/dispute` | 필요. 작성자만 가능 | `200 OK` | `ProposalDetailResponse` |
| 게시글 신고 | `POST` | `/v1/proposal/{id}/reports` | 필요. 작성자 외 사용자만 가능 | `201 Created` | `ProposalReportResponse` |

### Proposal Report API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 게시글 신고 사유 조회 | `GET` | `/v1/proposal-report-reasons` | 필요 | `200 OK` | `ProposalReportReasonQuestionResponse[]` |

### Offer API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 지원 제출 | `POST` | `/v1/offer` | 필요. 꼬붕 정산 계좌 등록 필수 | `201 Created` | `OfferResponse` |
| 지원 수락 | `POST` | `/v1/offer/{offerId}/accept` | 필요. 연결된 Proposal 작성자만 가능 | `201 Created` | `OfferAcceptResponse` |
| 지원 상세 조회 | `GET` | `/v1/offer/{id}` | 필요 | `200 OK` | `OfferDetailResponse` |
| Proposal별 지원 목록 조회 | `GET` | `/v1/offer?proposalId={id}` | 필요 | `200 OK` | `OfferSummaryResponse[]` |
| 내 지원 목록 조회 | `GET` | `/v1/offer/own` | 필요 | `200 OK` | `PageResponse<OfferSummaryResponse>` |
| 꼬붕 전달 완료 | `POST` | `/v1/offer/{offerId}/complete-delivery` | 필요. Offer 제출 꼬붕만 가능 | `200 OK` | `OfferResponse` |
| 꼬붕 분쟁 접수 | `POST` | `/v1/offer/{offerId}/dispute` | 필요. Offer 제출 꼬붕만 가능 | `200 OK` | `OfferResponse` |
| 지원 취소 | `DELETE` | `/v1/offer/{offerId}` | 필요. Offer 제출 꼬붕만 가능 | `204 No Content` | 없음 |

### Chat API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 채팅 목록 조회 | `GET` | `/v1/chat-room?proposalId=&cursor=&size=` | 필요 | `200 OK` | `ChatRoomListResponse`. `proposalId`를 주면 그 요청의 내 채팅방만 (정렬·페이지는 같다) |
| 채팅방 상세 조회 | `GET` | `/v1/chat-room/{roomId}` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatRoomDetailResponse` |
| 채팅 조회 | `GET` | `/v1/chat-room/{roomId}/messages?beforeSeq=&afterSeq=` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatMessageListResponse` |
| 채팅 전송 | `POST` | `/v1/chat-room/{roomId}/messages` | 필요. 채팅방 참여자만 가능 | `201 Created` | `ChatMessageResponse` |
| 읽음 처리 | `POST` | `/v1/chat-room/{roomId}/read` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatReadResponse` (`roomId`, `lastReadSeq`, `unreadCount`) |
| 안읽음 수 조회 | `GET` | `/v1/chat-room/unread-count` | 필요 | `200 OK` | `ChatUnreadSummaryResponse` (`totalUnreadCount`, `rooms[{roomId, unreadCount}]`) |
| 전체 읽음 | `POST` | `/v1/chat-room/read-all` | 필요 | `200 OK` | `ChatReadAllResponse` (`totalUnreadCount`) |
| 채팅방 상단 고정 | `PUT` | `/v1/chat-room/{roomId}/pin` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatRoomPreferenceResponse` |
| 채팅방 고정 해제 | `DELETE` | `/v1/chat-room/{roomId}/pin` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatRoomPreferenceResponse` |
| 채팅방 알림 끄기 | `PUT` | `/v1/chat-room/{roomId}/mute` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatRoomPreferenceResponse` |
| 채팅방 알림 켜기 | `DELETE` | `/v1/chat-room/{roomId}/mute` | 필요. 채팅방 참여자만 가능 | `200 OK` | `ChatRoomPreferenceResponse` |
| 채팅 신고 사유 조회 | `GET` | `/v1/chat-report-reasons` | 필요 | `200 OK` | `ProposalReportReasonQuestionResponse[]` (게시글 신고 사유와 같은 목록) |
| 채팅방 신고 | `POST` | `/v1/chat-room/{roomId}/reports` | 필요. 채팅방 참여자만 가능 | `201 Created` | `ChatReportResponse` |

- 채팅방은 지원 제출(`POST /v1/offer`) 때 함께 생성된다.
- 채팅 목록: 행님·꼬붕 역할과 관계없이 참여한 모든 채팅방. 내가 고정한 채팅방이 먼저이고, 그 안과 나머지는 각각 마지막 채팅이 최신인 순서(채팅이 없으면 생성 시각). 다음 페이지는 `nextCursor`를 `cursor`로 넘긴다. 목록 조회는 읽음 처리하지 않는다.
- 채팅 조회: 기본은 최근 30개, `beforeSeq`는 그보다 앞선 30개, `afterSeq`는 그 뒤의 채팅(최대 100개, 재연결 후 복구). 둘은 함께 쓸 수 없다.
- 읽음: 읽음 위치는 뒤로만 움직인다. 이미 읽은 위치와 같거나 앞선 `seq`도 성공으로 응답하고 위치를 유지한다. 채팅방에 없는 `seq`는 `400 CHAT_READ_SEQ_INVALID`. 채팅방 상태·차단과 관계없이 읽을 수 있다.
- 안읽음 수: 내 읽음 위치 뒤의 상대 일반 채팅 + 나에게 보이는 시스템 채팅(행님 기준 매칭 미선정 안내 제외). 안읽음이 있는 채팅방만 담고, 종료·차단 채팅방도 합계에 포함한다.
- 전체 읽음: 역할과 관계없이 내 모든 채팅방을 요청 시점의 마지막 채팅까지 읽는다. 그 사이 더 읽은 채팅방은 그대로 두고 상대방 읽음 위치는 바꾸지 않는다.
- 고정·알림 끄기: 나에게만 적용되고 같은 요청을 반복해도 성공이다. 채팅방 상태·차단과 관계없이 바꿀 수 있고 채팅방 `version`은 오르지 않는다. 실시간 이벤트는 없다. 알림을 끄면 상대의 일반 채팅 푸시만 보내지 않고, 시스템 채팅 푸시·안읽음 수·배지·실시간 이벤트는 그대로다 (CHAT-REQ-032·033).
- 신고: 본문 `{reasonQuestionId, detailReason}`. 사유 규칙은 게시글 신고와 같다(`requiresDetail` 사유는 상세 사유 필수, 상세 사유는 공백 불가·500자 이하, 어기면 `400 VALIDATION_ERROR`). 같은 채팅방에 내 처리 대기 신고가 있으면 `409 DUPLICATE_CHAT_REPORT`. 신고해도 채팅방은 그대로다 (CHAT-REQ-034).
- 차단 여부 `blockStatus`는 목록·상세·`chat.room.updated`에 담는다. 차단·해제하면 두 사람 사이의 모든 채팅방에 `chat.room.updated`가 양쪽으로 간다.
- 채팅방 상세의 `partnerLastReadSeq`로 내 채팅의 안읽음 표시(`1`)를 그린다. `version`은 채팅방 상태·읽음 위치가 바뀔 때마다 1 오른다.
- 실시간: `GET /v1/chat/ws`(WebSocket, 받기 전용). `Authorization: Bearer <access token>`으로 인증한다. 토큰이 없거나 만료·잘못되면 연결을 받지 않으며, 앱에는 핸드셰이크 실패(HTTP 403)로 보인다. 연결 중 토큰 만료 시각이 되면 서버가 close code `4401`로 닫는다. 앱은 HTTP 403과 `4401` 모두 토큰을 갱신해 다시 연결하고 놓친 것을 REST(`afterSeq` 조회, 목록, 상세)로 복구한다. 이벤트는 JSON이고 `type`으로 구분한다: `chat.message.created`, `chat.room.updated`, `chat.read.updated`, `chat.unread.updated`, `ping`(30초마다). 이벤트 스키마와 연결 규칙(close code `4401`·`1012`, 기기마다 연결 1개)은 OpenAPI의 `GET /v1/chat/ws`와 `ChatRealtimeEvent`에 있다. 형식은 [`chat-architecture.md` 실시간](../design-docs/chat-architecture.md#실시간-chat-req-015017028)을 따른다.

### Admin Chat API

관리자 웹 채팅 조회다 (CHAT-REQ-002). 관리자만 가능하고 조회 전용이다. 관리자는 채팅을 보낼 수 없고(`POST /v1/chat-room/{roomId}/messages`는 참여자가 아니라 `403 FORBIDDEN`), 조회는 참여자의 읽음 위치를 바꾸지 않는다.

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 요청의 채팅방 조회 | `GET` | `/v1/admin/chat-room?proposalId=` | 관리자 | `200 OK` | `AdminChatRoomResponse[]` (참여자 이름, 상태, 지원 상태, 양쪽 읽음 위치) |
| 채팅 조회 | `GET` | `/v1/admin/chat-room/{roomId}/messages?beforeSeq=&afterSeq=` | 관리자 | `200 OK` | `AdminChatMessageListResponse` |

- 채팅 조회 페이지 규칙은 참여자 조회와 같다. 일반 채팅은 `senderRole`(`ORDERER`·`RUNNER`), 시스템 채팅은 행님 문구(`content`)와 꼬붕 문구(`runnerContent`)를 함께 담는다.

### Admin Chat Report API

채팅 신고 처리다 (CHAT-REQ-034). 승인·반려는 신고 기록만 바꾸고 채팅방·요청·지원·차단은 바꾸지 않는다.

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 채팅 신고 목록 조회 | `GET` | `/v1/admin/chat-reports?status=&proposalId=&keyword=&page=&size=` | 관리자 | `200 OK` | `PageResponse<AdminChatReportResponse>` (오래된 접수 순). `proposalId`를 주면 그 요청의 채팅방에서 들어온 신고만. `keyword`는 게시글 신고 목록과 같은 기준(신고 ID·요청 ID 일치, 신고자 ID·사유·상세 사유 부분 일치) |
| 채팅 신고 승인 | `POST` | `/v1/admin/chat-reports/{reportId}/accept` | 관리자 | `200 OK` | `AdminChatReportResponse` |
| 채팅 신고 반려 | `POST` | `/v1/admin/chat-reports/{reportId}/reject` | 관리자 | `200 OK` | `AdminChatReportResponse` |

- 없는 신고는 `404 CHAT_REPORT_NOT_FOUND`, 이미 처리한 신고는 `409 CHAT_REPORT_NOT_REVIEWABLE`.

### Admin Outbox API

공통 Transactional Outbox의 전달 기록 조회와 DEAD 수동 재처리다 ([`outbox.md`](../design-docs/outbox.md), OUTBOX-REQ-006). 관리자만 가능하다.

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 전달 목록 조회 | `GET` | `/v1/admin/outbox/deliveries?status=DEAD&consumer=&from=&to=&page=&size=` | 관리자 | `200 OK` | `PageResponse<OutboxDeliveryResponse>` |
| DEAD 전달 재처리 | `POST` | `/v1/admin/outbox/deliveries/{deliveryId}/retry` | 관리자 | `200 OK` | `OutboxDeliveryResponse` |
| 전달 대상의 DEAD 일괄 재처리 | `POST` | `/v1/admin/outbox/deliveries/retry?consumer=` | 관리자 | `200 OK` | `OutboxBulkRetryResponse` |

- `status` 기본값은 `DEAD`. `from`(포함)·`to`(미포함)는 끝난 시각(`finishedAt`) 기준이다.
- 재처리는 `DEAD`인 전달만 가능하다. 아니면 `409 OUTBOX_DELIVERY_NOT_RETRYABLE`. 동시에 여러 번 요청해도 한 번만 바뀐다.

### Admin Execution API

관리자 분쟁 해결과 수행비 정산은 미션 ID 기준으로 처리한다. 환불은 매칭 전 취소도 포함하므로
별도 Refund ID 기준으로 처리한다.
미션은 관리자 웹 전용이며 앱 API에는 노출하지 않는다. 상태 정의는
[`../product-specs/mission.md`](../product-specs/mission.md)를 따른다.
`MissionResponse.openChatUrl`은 입금 확인 때 요청에 저장한 링크를 반환한다.
저장된 링크가 없으면 `null`이다.
`MissionResponse.settlementStatus`는 수행비 지급 처리 상태(`PENDING`, `COMPLETED`, `REJECTED`)다.
관리자 응답에서 당사자가 반드시 존재하는 사용자 이름 필드는 non-null 문자열이다. 저장된 이름이나
사용자 row가 없으면 `"탈퇴한 사용자"`를 반환한다. `acceptedRunnerName`처럼 연관 대상 자체가 아직
없을 수 있는 필드만 nullable이다.

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 임무 목록 조회 | `GET` | `/v1/admin/missions?status={status}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<MissionResponse>` |
| 임무 상세 조회 | `GET` | `/v1/admin/missions/{missionId}` | 관리자 필요 | `200 OK` | `MissionResponse` |
| 임무 분쟁 판정 | `POST` | `/v1/admin/missions/{missionId}/resolve` | 관리자 필요 | `200 OK` | `MissionResponse` |
| 수행비 지급 기록 | `POST` | `/v1/admin/missions/{missionId}/settlement` | 관리자 필요 | `200 OK` | `MissionResponse` |
| 입금 확인 | `POST` | `/v1/admin/proposal/{proposalId}/confirm-payment` | 관리자 필요 | `200 OK` | `AdminProposalResponse` |
| 게시글 신고 목록 조회 | `GET` | `/v1/admin/proposal-reports?status={status}&proposalId={id}&keyword={keyword}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminProposalReportResponse>` |
| 게시글 신고 승인 | `POST` | `/v1/admin/proposal-reports/{reportId}/accept` | 관리자 필요 | `200 OK` | `AdminProposalReportResponse` |
| 게시글 신고 반려 | `POST` | `/v1/admin/proposal-reports/{reportId}/reject` | 관리자 필요 | `200 OK` | `AdminProposalReportResponse` |
| 대시보드 집계 조회 | `GET` | `/v1/admin/summary` | 관리자 필요 | `200 OK` | `AdminSummaryResponse` |
| 요청 목록 조회 | `GET` | `/v1/admin/proposal?status={status}&keyword={keyword}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminProposalSummaryResponse>` |
| 요청 상세 조회 | `GET` | `/v1/admin/proposal/{proposalId}` | 관리자 필요 | `200 OK` | `AdminProposalDetailResponse` |
| 요청 취소 | `POST` | `/v1/admin/proposal/{proposalId}/cancel` | 관리자 필요 | `200 OK` | `AdminProposalDetailResponse` |
| 입금 대기 요청 목록 조회 (deprecated) | `GET` | `/v1/admin/proposal/pending-payment?page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminProposalSummaryResponse>` |
| 지원 목록 조회 | `GET` | `/v1/admin/offer?proposalId={id}&status={status}&accepted={bool}&hasDispute={bool}&keyword={keyword}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminOfferSummaryResponse>` |
| 분쟁 목록 조회 | `GET` | `/v1/admin/dispute?status={status}&proposalId={id}&keyword={keyword}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminDisputeSummaryResponse>` |
| 분쟁 상세 조회 | `GET` | `/v1/admin/dispute/{disputeId}` | 관리자 필요 | `200 OK` | `AdminDisputeDetailResponse` |
| 분쟁 판정 | `POST` | `/v1/admin/dispute/{disputeId}/resolve` | 관리자 필요 | `200 OK` | `AdminDisputeDetailResponse` |
| 수행비 지급 목록 조회 | `GET` | `/v1/admin/payout?status={status}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<MissionResponse>` |
| 수행비 지급 상세 조회 | `GET` | `/v1/admin/payout/{payoutId}` | 관리자 필요 | `200 OK` | `AdminPayoutDetailResponse` |
| 수행비 지급 완료 | `POST` | `/v1/admin/payout/{payoutId}/complete` | 관리자 필요 | `200 OK` | `AdminPayoutDetailResponse` |
| 수행비 지급 반려 | `POST` | `/v1/admin/payout/{payoutId}/reject` | 관리자 필요 | `200 OK` | `AdminPayoutDetailResponse` |
| 환불 목록 조회 | `GET` | `/v1/admin/refund?status={status}&requestedFrom={date}&keyword={keyword}&proposalId={id}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminRefundSummaryResponse>` |
| 환불 상세 조회 | `GET` | `/v1/admin/refund/{refundId}` | 관리자 필요 | `200 OK` | `AdminRefundDetailResponse` |
| 입금 확인 | `POST` | `/v1/admin/refund/{refundId}/confirm-deposit` | 관리자 필요 | `200 OK` | `AdminRefundDetailResponse` |
| 입금 없음 종결 | `POST` | `/v1/admin/refund/{refundId}/void` | 관리자 필요 | `200 OK` | `AdminRefundDetailResponse` |
| 환불 완료 | `POST` | `/v1/admin/refund/{refundId}/complete` | 관리자 필요 | `200 OK` | `AdminRefundDetailResponse` |
| 사용자 목록 조회 | `GET` | `/v1/admin/user?keyword={keyword}&page={page}&size={size}` | 관리자 필요 | `200 OK` | `PageResponse<AdminUserSummaryResponse>` |

`payoutId`는 미션 ID, `refundId`는 Refund ID다. 확정된 환불(`PENDING` 이후)은 의무라 반려
엔드포인트가 없다.

입금 확인 전 취소된 요청은 `REVIEW` 환불로 남는다. 관리자가 계좌 내역을 대조해 입금이
있으면 `confirm-deposit`으로 `PENDING`을 확정하고(요청은 `REFUND_PENDING`이 된다) 이후 기존
`complete`로 이체를 기록한다. 입금이 없으면 `void`로 종결하며, 이는 환불 반려가 아니라 받은
돈이 없다는 뜻이라 `adminNote`가 필수다.

사용자 목록은 앱 사용자만 반환한다(관리자 콘솔 계정 제외). `AdminUserSummaryResponse`는
`id`, `name`, `createdAt`(회원 가입일), `missionCount`(임무 수행 횟수)로 이뤄지며 `missionCount`는
성공 완료한 꼬붕 지원 수(`users.level`)다. 탈퇴한 사용자는 목록에 남고 `name`이 `"탈퇴한 사용자"`가 된다.
`keyword`는 이름 부분 일치 또는 사용자 ID 완전 일치로 찾는다.

분쟁 판정(`outcome`)은 `COMPLETED` 또는 `FAILED`다. `COMPLETED`면 요청·지원이
`ALL_COMPLETED`, 미션이 `COMPLETED`가 되고, `FAILED`면 요청이 `REFUND_PENDING`, 지원이
`CANCELLED`, 미션이 `FAILED`가 되며 환불이 생성된다. 분쟁 반려 엔드포인트는 없다. 판단을
보류할 때는 판정하지 않고 `PENDING`으로 둔다.

요청 취소는 입금 확인 전(`HOLDING`)이면 `CANCELLED`로 종결하되 `REVIEW` 환불을 남기고, 입금 확인 후면
`REFUND_PENDING`으로 전이하며 환불을 생성한다. 수행 중이던 지원은 `CANCELLED`, 미션은
`FAILED`가 된다. 미션이 이미 `COMPLETED`, `PAID`, `FAILED`면 취소를 거절한다.

환불 응답의 `reason`은 `USER_CANCELLED`, `ADMIN_CANCELLED`, `DISPUTE_FAILED`, `PAYMENT_EXPIRED`, `PROPOSAL_REPORTED` 중 하나다.
게시글 신고 승인은 요청을 `REFUND_PENDING`으로 바꾸고 `PROPOSAL_REPORTED` 환불을 만든다.
관리자 취소 메모나 분쟁 입력 사유는 `reasonDetail`로 별도 반환한다.

### Settlement API

| 기능 | Method | Path | 인증 | 성공 상태 | 응답 data |
|------|--------|------|------|-----------|-----------|
| 정산 계좌 조회 | `GET` | `/v1/settlement/account` | 필요 | `200 OK` | `SettlementAccountResponse` 또는 `null` |
| 정산 계좌 저장 | `PUT` | `/v1/settlement/account` | 필요 | `200 OK` | `SettlementAccountResponse` |
| 정산 은행명 목록 조회 | `GET` | `/v1/settlement/banks` | 필요 | `200 OK` | `SettlementBankNamesResponse` |

## 요청 명세

### Auth

#### `POST /v1/auth/signup/send`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| name | string | O | 공백 불가, 최대 100자 |
| phone | string | O | 공백 불가, 최대 20자, `^[0-9+\-\s]{8,20}$` |
| carrier | string | O | 공백 불가, 최대 50자 |

#### `POST /v1/auth/signup/confirm`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| phone | string | O | 공백 불가, 최대 20자, `^[0-9+\-\s]{8,20}$` |
| code | string | O | 6자리 숫자 |
| fcmToken | string | X | 최대 4096자 |

#### `POST /v1/auth/login/send`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| phone | string | O | 공백 불가, 최대 20자, `^[0-9+\-\s]{8,20}$` |

#### `POST /v1/auth/login/confirm`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| phone | string | O | 공백 불가, 최대 20자, `^[0-9+\-\s]{8,20}$` |
| code | string | O | 6자리 숫자 |
| fcmToken | string | X | 최대 4096자 |

#### `POST /v1/auth/refresh`, `POST /v1/auth/logout`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| refreshToken | string | O | 공백 불가 |

### Terms

#### `POST /v1/terms`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| termsOfService | boolean | O | 반드시 `true` |
| privacyPolicy | boolean | O | 반드시 `true` |
| paymentRefundPolicy | boolean | O | 반드시 `true` |

### Dispute Survey

#### `GET /v1/dispute-survey/questions`

| 파라미터 | 타입 | 필수 | 설명 |
|----------|------|------|------|
| targetType | string | O | 질문 대상. 행님 분쟁 접수 전에는 `ORDER`, 꼬붕 분쟁 접수 전에는 `RUNNER` |

### Proposal

#### `GET /v1/proposal`

| 파라미터 | 타입 | 필수 | 기본값 | 설명 |
|----------|------|------|--------|------|
| status | array[string] | X | 없음 | Proposal 상태 필터. 반복 입력 가능: `status=A&status=B`. 공개 상태(`POSTED`, `OFFERED`)만 반환 |
| page | integer | X | 0 | 페이지 번호 |
| size | integer | X | 20 | 페이지 크기 |

정렬은 고정이다: `createdAt DESC, id DESC` (최신 게시글이 최상단).

#### `GET /v1/proposal/own`

| 파라미터 | 타입 | 필수 | 기본값 | 설명 |
|----------|------|------|--------|------|
| status | array[string] | X | 없음 | Proposal 상태 필터. 반복 입력 가능: `status=A&status=B`. 없으면 전체 상태 |
| page | integer | X | 0 | 페이지 번호 |
| size | integer | X | 20 | 페이지 크기 |

정렬은 고정이다: 배지 순 → `createdAt DESC, id DESC`.
배지 순서는 미입금(`HOLDING`) → 대기중(`POSTED`, `OFFERED`) → 진행중(`MATCHED`, `ORDER_COMPLETED`) → 분쟁중(`DISPUTED`) → 완료(`ALL_COMPLETED`) → 취소(`CANCELLED`, `REFUND_PENDING`, `REFUNDED`, `REPORTED`)다.

#### `POST /v1/proposal`, `PUT /v1/proposal/{id}`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| title | string | O | 공백 불가, 최대 50자 |
| content | string | O | 공백 불가, 최대 500자 |
| deadline | string | O | 오프셋 포함 ISO-8601 문자열, 현재보다 미래 |
| errandFee | integer | O | 1000원 이상 |

#### `POST /v1/proposal/{id}/reports`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| reasonQuestionId | integer | O | 활성 신고 사유 ID |
| detailReason | string | X | 입력 시 공백 불가, 최대 500자. 해당 사유의 `requiresDetail`이 `true`이면 필수 |

### Offer

#### `POST /v1/offer`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| proposalId | number | O | 1 이상 |
| greeting | string | O | 꼬붕의 첫 인사. 공백·줄바꿈만 있으면 안 되고 화면 글자(grapheme) 기준 500자 이하. 지원과 같은 트랜잭션에서 채팅방에 꼬붕의 일반 채팅으로 저장된다 |

#### `POST /v1/offer/{offerId}/accept`

요청 본문 없음.

#### `POST /v1/offer/{offerId}/complete-delivery`

요청 본문 없음.

#### `POST /v1/offer/{offerId}/dispute`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| reasonQuestionId | number | O | active `RUNNER` 분쟁 설문 질문 ID |
| detailReason | string | X | 입력 시 공백 불가. 해당 사유의 `requiresDetail`이 `true`이면 필수 |

#### `GET /v1/offer`

| 파라미터 | 타입 | 필수 | 설명 |
|----------|------|------|------|
| proposalId | number | O | Proposal ID |
| status | array[string] | X | Offer 상태 필터. 반복 입력 가능: `status=A&status=B`. 없으면 전체 상태 |

#### `GET /v1/offer/own`

| 파라미터 | 타입 | 필수 | 기본값 | 설명 |
|----------|------|------|--------|------|
| status | array[string] | X | 없음 | Offer 상태 필터. 반복 입력 가능: `status=A&status=B`. 없으면 전체 상태 |
| page | integer | X | 0 | 페이지 번호 |
| size | integer | X | 20 | 페이지 크기 |

정렬은 고정이다: 배지 순 → `createdAt DESC, id DESC`.
배지 순서는 대기중(`WAITING`) → 진행중(`ACCEPTED`, `RUNNER_COMPLETED`) → 분쟁중(`DISPUTED`) → 완료(`ALL_COMPLETED`) → 취소(`REJECTED`, `CANCELLED`)다.

#### `POST /v1/proposal/{proposalId}/confirm-received`

요청 본문 없음.

#### `POST /v1/proposal/{proposalId}/dispute`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| reasonQuestionId | number | O | active `ORDER` 분쟁 설문 질문 ID |
| detailReason | string | X | 입력 시 공백 불가. 해당 사유의 `requiresDetail`이 `true`이면 필수 |

#### `GET /v1/dispute-evidence`

| 쿼리 | 타입 | 필수 | 제약 |
|------|------|------|------|
| proposalId | number | 조건부 | `proposalId`, `offerId` 중 정확히 하나만 입력 |
| offerId | number | 조건부 | `proposalId`, `offerId` 중 정확히 하나만 입력 |

### Chat

#### `POST /v1/chat-room/{roomId}/messages`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| clientMessageId | string | O | 1~64자. 앱이 채팅마다 만드는 전송 ID. 재시도할 때 같은 값을 보낸다 |
| content | string | O | 공백·줄바꿈만 있으면 안 되고 화면 글자 기준 500자 이하 |

그 밖의 필드(예: 채팅 유형)는 받지 않는다(`400 VALIDATION_ERROR`). 시스템 채팅은 서버만 만든다.

#### `POST /v1/chat-room/{roomId}/read`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| seq | integer | O | 1 이상. 읽은 마지막 채팅의 순번. 채팅방의 마지막 순번보다 크면 `400 CHAT_READ_SEQ_INVALID` |

### Settlement

#### `PUT /v1/settlement/account`

| 필드 | 타입 | 필수 | 제약 |
|------|------|------|------|
| bankName | string | O | 지원 은행명 목록에 포함된 값 |
| accountNumber | string | O | 숫자 6~30자리 |
| accountHolder | string | O | 공백 불가, 최대 100자 |

#### `GET /v1/settlement/banks`

요청 본문 없음.

## 상태 Enum

### ProposalStatus

| 값 | 설명 |
|----|------|
| HOLDING | 입금 확인 대기 |
| POSTED | 모집 중 |
| OFFERED | 지원 도착 |
| MATCHED | 매칭 완료 |
| ORDER_COMPLETED | 행님 완료 확인 |
| ALL_COMPLETED | 꼬붕과 행님 모두 완료 |
| DISPUTED | 분쟁 접수 |
| REFUND_PENDING | 환불 대기 |
| REFUNDED | 환불 완료 |
| REPORTED | (사용 안 함) 과거 신고 승인 상태. 신고 승인은 이제 `REFUND_PENDING`이 된다 |
| CANCELLED | 취소됨 |

### OfferStatus

| 값 | 설명 |
|----|------|
| WAITING | 수락 대기 |
| ACCEPTED | 수락됨 |
| RUNNER_COMPLETED | 꼬붕 완료 |
| ALL_COMPLETED | 꼬붕과 행님 모두 완료 |
| DISPUTED | 분쟁 접수 |
| REJECTED | 거절됨 |
| CANCELLED | 취소됨 (꼬붕 취소, 분쟁 실패 판정, 관리자 취소) |

### MissionStatus

관리자 웹 전용이며 앱 API에는 노출하지 않는다.

| 값 | 설명 |
|----|------|
| STARTED | 수행 진행 중 |
| DISPUTED | 분쟁 접수 |
| COMPLETED | 수행 완료, 수행비 지급 대기 |
| PAID | 수행비 지급 완료 |
| FAILED | 수행 실패로 확정 |

### PayoutStatus / RefundStatus

`MissionResponse.settlementStatus`와 관리자 지급 목록 필터에 쓰는 값은 `PENDING`,
`COMPLETED`, `REJECTED`다. 환불 처리 상태(`AdminRefund*Response.status`)는 `PENDING`,
`COMPLETED` 두 개이며 반려가 없다.

### DisputeProcessStatus

| 값 | 설명 |
|----|------|
| PENDING | 관리자 처리 대기 |
| RESOLVED | 관리자가 판정을 마침 |
| REJECTED | 관리자가 접수를 반려함 |

요청·지원의 진행 상태와는 다른 축이다. 요청·지원은 `RESOLVED` 상태를 갖지 않는다.


## 에러 코드

| HTTP | ErrorCode | 설명 |
|------|-----------|------|
| 400 | `VALIDATION_ERROR` | 요청 값 검증 실패 |
| 400 | `INVALID_REQUEST_PARAMETER` | 요청 파라미터 오류 |
| 400 | `INVALID_DATE_TIME_FORMAT` | 시간 입력 형식 오류 |
| 400 | `PROPOSAL_DEADLINE_INVALID` | Proposal 마감 시각이 미래가 아님 |
| 400 | `PROPOSAL_MEETING_AT_INVALID` | 만남일이 미래가 아님 |
| 400 | `PROPOSAL_ERRAND_FEE_INVALID` | 심부름비가 1000원 미만 |
| 400 | `PROPOSAL_ITEM_PRICE_INVALID` | 제품 가격이 0원 미만 |
| 400 | `PROPOSAL_DEPOSIT_INVALID` | 보증금이 0원 미만 |
| 400 | `PHONE_VERIFICATION_EXPIRED` | 전화번호 인증 코드 만료 |
| 400 | `PHONE_VERIFICATION_CODE_MISMATCH` | 전화번호 인증 코드 불일치 |
| 400 | `CHAT_READ_SEQ_INVALID` | 채팅방에 없는 채팅으로 읽음 요청 |
| 401 | `INVALID_TOKEN` | 유효하지 않은 토큰 |
| 401 | `EXPIRED_TOKEN` | 만료된 토큰 |
| 403 | `FORBIDDEN` | 권한 없음 |
| 404 | `USER_NOT_FOUND` | 사용자를 찾을 수 없음 |
| 409 | `USER_WITHDRAWAL_BLOCKED` | 탈퇴할 수 없는 진행 중 활동이 있음 |
| 404 | `PHONE_VERIFICATION_NOT_FOUND` | 전화번호 인증 요청 없음 |
| 404 | `PROPOSAL_NOT_FOUND` | Proposal을 찾을 수 없음 |
| 404 | `OFFER_NOT_FOUND` | Offer를 찾을 수 없음 |
| 404 | `CHAT_ROOM_NOT_FOUND` | 채팅방을 찾을 수 없음 |
| 409 | `CHAT_MESSAGE_ID_CONFLICT` | 같은 전송 ID로 내용이나 채팅방이 다른 채팅 |
| 409 | `CHAT_ROOM_NOT_SENDABLE` | `INACTIVE`·`CLOSED` 채팅방이거나 차단 중 |
| 404 | `OUTBOX_DELIVERY_NOT_FOUND` | 전달 기록을 찾을 수 없음 (관리자) |
| 409 | `OUTBOX_DELIVERY_NOT_RETRYABLE` | DEAD가 아닌 전달을 재처리하려 함 (관리자) |
| 409 | `PHONE_ALREADY_EXISTS` | 이미 사용 중인 전화번호 |
| 409 | `DUPLICATE_OFFER` | 동일 Proposal에 중복 Offer 제출 |
| 409 | `PROPOSAL_NOT_OPEN` | Offer를 받을 수 없는 Proposal 상태 |
| 409 | `PROPOSAL_NOT_MATCHABLE` | 매칭할 수 없는 Proposal 상태 |
| 409 | `PROPOSAL_NOT_EDITABLE` | 수정할 수 없는 Proposal 상태 |
| 409 | `PROPOSAL_NOT_CANCELLABLE` | 취소할 수 없는 Proposal 상태 |
| 409 | `PROPOSAL_NOT_UPDATABLE` | 변경할 수 없는 Proposal 상태 |
| 409 | `OFFER_NOT_ACCEPTABLE` | 수락할 수 없는 Offer 상태 |
| 409 | `OFFER_NOT_CANCELLABLE` | 취소할 수 없는 Offer 상태 |
| 409 | `OFFER_NOT_UPDATABLE` | 변경할 수 없는 Offer 상태 |
| 429 | `PHONE_VERIFICATION_SEND_RATE_LIMITED` | 인증번호 발송 횟수 초과 (5분당 3회) |
| 500 | `INTERNAL_SERVER_ERROR` | 알 수 없는 서버 오류 |

## 문서 정본 규칙

- 이 파일은 전체 API 요청/응답 스펙의 통합 명세로 유지한다.
- 구현과 정본 사이의 차이는 [`implementation-gaps.md`](./implementation-gaps.md)에서 추적한다.
- 상태 전이와 정책 해석은 [`../domain.md`](../domain.md)를 우선하고, 도메인별 해설과 테스트 보장 범위는 [`../domains/README.md`](../domains/README.md)를 참고한다.
