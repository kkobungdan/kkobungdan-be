# Proposal 게시글 신고

## 사용자 흐름

사용자는 공개 모집 중인 다른 사용자의 Proposal을 신고할 수 있다. 신고 화면은 활성 신고 사유를 조회하여 다음 다섯 항목을 표시한다.

1. 광고 또는 스팸이에요
2. 욕설이나 혐오 표현이 있어요
3. 거짓 정보 같아요
4. 부적절한 사진이나 내용이에요
5. 기타

사유 선택은 필수다. 상세 사유는 선택이지만, `기타`처럼 사유 마스터의 `requiresDetail`이 `true`인
항목을 고르면 필수가 된다. 상세 사유는 입력하면 공백일 수 없고 500자 이내여야 한다.
분쟁·탈퇴도 같은 정책을 쓴다
([`../domains/user-auth/withdrawal-policy.md`](../domains/user-auth/withdrawal-policy.md)).

동일 사용자는 같은 게시글을 한 번만 신고할 수 있고 작성자는 자신의 게시글을 신고할 수 없다.

## 관리자 처리

신고는 `PENDING`으로 접수된다. 관리자가 승인하면 신고는 `ACCEPTED`가 되고 Proposal은 `REFUND_PENDING`으로 전환된다. 이 게시글은 공개 목록과 신규 Offer 대상에서 제외되며, 기존 대기 Offer는 거절된다.

신고는 입금 확인 후(`POSTED`/`OFFERED`)에만 할 수 있으므로 승인하면 행님에게 수행비를 돌려준다(2026-12-11). 승인과 함께 `PENDING` 환불(사유 `PROPOSAL_REPORTED`)이 생겨 관리자 웹 환불 처리 목록에 나오고, 관리자가 환불 완료를 기록하면 Proposal은 `REFUNDED`가 된다. 같은 요청의 다른 신고를 나중에 승인하면 신고 기록만 `ACCEPTED`로 바뀐다. 반려하면 신고만 `REJECTED`로 바뀌고 Proposal은 유지된다.

승인으로 요청이 내려가면 행님에게 알린다(2026-12-10). 지원 이력이 없으면 기존 알림(`proposal_reported`), 있으면 대기 지원의 채팅방마다 행님·꼬붕에게 시스템 채팅(`운영 정책에 따라 요청이 내려가 채팅이 종료됐어요.`)으로 남긴다. 신고한 사람에게는 알리지 않는다 ([`notification-policy.md` NOTI-REQ-001](./notification-policy.md#noti-req-001--지원-전후-전달-정책)).

상세 API 계약은 [`../api-spec/README.md`](../api-spec/README.md), 상태 정책은 [`../domain.md`](../domain.md)를 따른다.
