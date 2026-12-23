# 0612 발행기

매일 아침 브리핑 → 승인한 기사 → Claude가 카드뉴스 제작 → 이 저장소 대기열에 등록 → 예약 시각에 자동 게시

## 구조
- `cards/` 카드뉴스 템플릿·렌더러 (1080×1350, 메인 타이틀 / 서브타이틀 / 캡션 / 크레딧)
- `queue/<날짜-주제>/post.json` 게시물 1건 (카드 이미지·캡션·예약 시각·승인 여부)
- `publisher/publish.py` 인스타 캐러셀·스토리, 페이스북(장별 캡션) 게시
- `.github/workflows/publish.yml` 15분마다 자동 실행

## post.json 규칙
- `approved`: true여야 게시됨 (승인 전엔 절대 안 올라감)
- `publish_at`: 예약 시각 (한국 시간, 예: 2026-12-22T12:00:00+09:00)
- `channels`: instagram / facebook / story 중 선택
- `slides[]`: 4~8장. image, title(*강조*), caption, credit (서브타이틀 없음)
- `category`: 카테고리 이름 (ISSUE·FOOD·WEEKEND 등), `category_style`: A(왼쪽 위 표시) 또는 B(제목 위 바 + 하단 표시)
- 게시가 끝나면 같은 폴더에 `result.json`이 생기고 게시물 주소가 기록됨

## 필요한 비밀값 (Settings → Secrets and variables → Actions)
IG_TOKEN, FB_PAGE_TOKEN, IG_USER_ID, FB_PAGE_ID, PUBLIC_BASE

## 시험
`DRY_RUN=1 python publisher/publish.py` — 실제 게시 없이 호출 내용만 출력
