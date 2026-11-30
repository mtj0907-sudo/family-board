# 네이버 블로그 자동 발행 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 클라우드가 만든 글을 평일 오전 10시(KST)에 운영자 Windows PC가 네이버 블로그에 임시저장/발행하고, 무료 AI 이미지를 맨 위에 넣고, 결과를 메일로 알린다.

**Architecture:** 클라우드 스케줄 작업이 구글 드라이브 폴더에 `post.json`을 쓰고, PC의 Python 프로그램이 동기화된 폴더를 읽어 이미지 생성 → Playwright로 에디터 입력 → 알림 메일 순으로 처리한다. 각 단계는 독립 모듈이고 `run.py`가 의존성을 주입받아 엮는다(테스트는 가짜 주입).

**Tech Stack:** Python 3.11+ (Windows), pytest, Playwright(Chromium, 저장된 브라우저 프로필), requests, smtplib, Windows 작업 스케줄러, Google Drive 데스크톱.

**Spec:** `docs/superpowers/specs/2026-11-30-naver-blog-autopublish-design.md`

## Global Constraints

- 발행 일정: 평일(월~금) 오전 10시 KST. 주말 실행 안 함. 공휴일은 평일과 동일하게 실행.
- 기본 모드 `draft`(임시저장). `publish`는 운영자가 설정값을 직접 바꿀 때만.
- 이미지: 일러스트 풍, 글자 없음, 사람 얼굴 없음, 실제 장소 사진 같지 않게. 비용 0원(Pollinations 기본, Cloudflare Workers AI 대체).
- 이미지 전부 실패 시: 이미지 없이 발행 금지. 글만 임시저장 + 알림 메일.
- 로그인 풀림/캡차/추가 인증: 즉시 중단 + 알림. 우회 시도 금지.
- 비밀번호·API 키·금지 문자열(회사 도메인 등)은 저장소에 커밋 금지. 환경변수 또는 gitignore된 `config.local.toml`에만 둔다.
- 같은 날 폴더는 한 번만 처리(중복 발행 금지).
- 파일명·이미지 메타데이터·알림 메일 제목에 신상정보 금지.
- 코드는 `blog-publisher/`에만 둔다(가족 보드 앱 코드와 섞지 않는다).
- 카테고리는 정확히 4개: `아이랑 나들이` / `아이랑 맛집` / `가족 여행과 숙소` / `주말기사 일기`.

## Review Focus

1. 오늘 폴더가 없음(클라우드 작업 실패): 크래시 대신 알림 메일, 아무것도 발행하지 않음 → Task 6.
2. 같은 날 두 번 실행(PC 재부팅 등): 두 번째는 아무것도 하지 않음 → Task 2, 6.
3. 발행 도중 실패(에디터 일부만 입력됨): 완료 표시를 하지 않고 알림. 재실행 시 중복이 아니라 재시도 → Task 6.
4. 이미지 서비스 전부 실패/비정상 응답(빈 파일, HTML 오류 페이지): 이미지 없음으로 취급해 글만 임시저장 → Task 3, 6.
5. 본문에 `PLACEHOLDER`/`TODO`/`[사진]`/금지 문자열 포함, 또는 카테고리·제목 누락: 발행하지 않고 임시저장 + 알림 → Task 1, 6.

---

## File Structure

```
blog-publisher/
  pyproject.toml            # 의존성, pytest 설정
  config.example.toml       # 설정 예시(비밀 없음)
  .gitignore                # config.local.toml, state/, profile/, out/
  README.md                 # PC 설치·운영 안내 (Task 7)
  scripts/setup-windows.ps1 # 작업 스케줄러 등록 (Task 7)
  src/blogpub/
    config.py   post.py   state.py   images.py   notify.py   naver.py   run.py
  tests/
    test_config.py test_post.py test_state.py test_images.py
    test_notify.py test_naver_blocks.py test_run.py
docs/superpowers/cloud-task-changes.md   # 클라우드 작업 지침서 변경안 (Task 8)
```

## post.json 형식 (Task 1이 정의, Task 8이 클라우드에서 생성)

폴더: `<드라이브>/blog-posts/YYYY-MM-DD_<카테고리>/post.json`

```json
{"date":"2026-12-01","category":"아이랑 나들이","title":"...","body":"...","hashtags":["#...","#주말엔아빠가운전"],"image_prompt":"..."}
```

`body` 규칙: 문단은 빈 줄로 구분, 소제목 줄은 `## `로 시작(마크다운 기호는 에디터 입력 시 제거하고 굵게 처리).

---

### Task 1: 설정과 글 읽기/검증

**Files:**
- Create: `blog-publisher/pyproject.toml`, `blog-publisher/.gitignore`, `blog-publisher/config.example.toml`
- Create: `blog-publisher/src/blogpub/__init__.py`, `config.py`, `post.py`
- Test: `blog-publisher/tests/test_config.py`, `tests/test_post.py`

**Interfaces:**
- Produces:
  - `config.py`: `@dataclass(frozen=True) Config(mode: str, drive_dir: Path, state_dir: Path, profile_dir: Path, out_dir: Path, blog_id: str, forbidden_terms: list[str], mail_to: str, mail_from: str, smtp_host: str, smtp_port: int)`; `load_config(path: Path) -> Config` (mode가 `draft|publish`가 아니면 `ValueError`; SMTP 비밀번호는 환경변수 `BLOGPUB_SMTP_PASSWORD`).
  - `post.py`: `CATEGORIES: tuple[str, ...]`; `@dataclass(frozen=True) Post(date: str, category: str, title: str, body: str, hashtags: list[str], image_prompt: str, folder: Path)`; `class PostError(Exception)`; `load_post(folder: Path) -> Post`; `validate_post(post: Post, forbidden_terms: list[str]) -> list[str]`(문제 목록, 빈 목록이면 통과); `find_today_folder(drive_dir: Path, today: date) -> Path | None`.

- [ ] **Step 1: 실패하는 테스트 작성** — `test_config.py::test_mode_must_be_draft_or_publish`(mode="auto" → ValueError), `test_config.py::test_default_example_loads`(config.example.toml 로드 시 mode == "draft"). `test_post.py`: `test_load_post_reads_all_fields`, `test_load_post_missing_field_raises_post_error`, `test_validate_flags_unknown_category`, `test_validate_flags_placeholder_markers`(`PLACEHOLDER`, `TODO`, `[사진]`, `[확인 필요]` 각각), `test_validate_flags_forbidden_term`(인자로 준 문자열 포함 시 문제 반환), `test_validate_flags_empty_title_or_body`, `test_validate_passes_clean_post`(빈 목록), `test_find_today_folder_matches_date_prefix`, `test_find_today_folder_returns_none_when_absent`.
- [ ] **Step 2: 실행해서 실패 확인** — `cd blog-publisher && pytest -v` → import 오류로 FAIL.
- [ ] **Step 3: 위 시그니처대로 구현.** `load_config`는 `tomllib` 사용, 경로는 `~` 확장. 검증 문제 문구는 한국어로 짧게(알림 메일에 그대로 쓰임).
- [ ] **Step 4: 통과 확인** — `pytest -v` → PASS.
- [ ] **Step 5: 커밋** — `git add blog-publisher && git commit -m "블로그 발행기: 설정과 글 읽기·검증"`

### Task 2: 실행 일정과 중복 방지 상태

**Files:**
- Create: `blog-publisher/src/blogpub/state.py`
- Test: `blog-publisher/tests/test_state.py`

**Interfaces:**
- Produces: `is_publish_day(today: date) -> bool`(월~금 True); `is_done(state_dir: Path, folder_name: str) -> bool`; `mark_done(state_dir: Path, folder_name: str, result: str) -> None`(`result`는 `"draft"` 또는 `"published"`; 상태 디렉터리 없으면 생성).

- [ ] **Step 1: 테스트 작성** — `test_is_publish_day_weekdays_true`(2026-12-01 화), `test_is_publish_day_weekend_false`(2026-12-05 토, 12-06 일), `test_done_roundtrip`(mark 후 is_done True, 다른 폴더명은 False), `test_mark_done_creates_state_dir`.
- [ ] **Step 2: 실패 확인** — `pytest tests/test_state.py -v`
- [ ] **Step 3: 구현.** 폴더명당 `<state_dir>/<folder_name>.done` 파일에 result 기록.
- [ ] **Step 4: 통과 확인** — 같은 명령 PASS.
- [ ] **Step 5: 커밋** — `git commit -m "블로그 발행기: 평일 판정과 처리 완료 기록"`

### Task 3: 무료 AI 이미지 생성 (대체 경로 포함)

**Files:**
- Create: `blog-publisher/src/blogpub/images.py`
- Test: `blog-publisher/tests/test_images.py`
- Modify: `docs/superpowers/specs/2026-11-30-naver-blog-autopublish-design.md` (약관 확인 결과를 8번 항목에 기록)

**Interfaces:**
- Produces: `class ImageError(Exception)`; `Provider = Callable[[str, Path], None]`(프롬프트, 저장 경로; 실패 시 `ImageError`); `build_prompt(image_prompt: str) -> str`(스타일 접미어 추가: 일러스트, no text, no faces, not photorealistic); `pollinations(prompt: str, out: Path) -> None`; `cloudflare(prompt: str, out: Path) -> None`(환경변수 `CF_ACCOUNT_ID`, `CF_API_TOKEN`); `generate_image(image_prompt: str, out_path: Path, providers: list[Provider]) -> Path | None`(모두 실패 시 None).

- [ ] **Step 1: 약관 확인(수동).** Pollinations와 Cloudflare 해당 모델의 생성 이미지 상업적 이용·표시 조건, Cloudflare 무료 플랜에서 쓸 수 있는 FLUX 모델명, 네이버 AI 생성물 표시 정책을 공식 문서에서 확인해 설계 문서 8번에 결과를 적는다. 상업적 이용이 불가하면 해당 서비스를 목록에서 빼고 운영자에게 보고한다.
- [ ] **Step 2: 실패하는 테스트 작성** — `test_build_prompt_adds_no_text_no_faces_suffix`, `test_generate_uses_first_provider_when_ok`(가짜 provider가 파일 작성 → 경로 반환), `test_generate_falls_back_to_second_on_image_error`, `test_generate_returns_none_when_all_fail`, `test_generate_rejects_empty_file`(provider가 0바이트 파일 작성 → 실패 취급, 다음으로), `test_generate_rejects_html_error_page`(PNG/JPEG 매직바이트가 아니면 실패 취급, 다음으로), `test_pollinations_http_error_raises_image_error`(requests를 monkeypatch해 500 반환).
- [ ] **Step 3: 실패 확인** — `pytest tests/test_images.py -v`
- [ ] **Step 4: 구현.** 두 provider 모두 `requests`, 타임아웃 60초. 응답이 이미지가 아니거나 비어 있으면 `ImageError`. 실패한 provider가 남긴 파일은 지운다.
- [ ] **Step 5: 통과 확인** — PASS.
- [ ] **Step 6: 커밋** — `git commit -m "블로그 발행기: 무료 이미지 생성과 대체 경로"`

### Task 4: 알림 메일

**Files:**
- Create: `blog-publisher/src/blogpub/notify.py`
- Test: `blog-publisher/tests/test_notify.py`

**Interfaces:**
- Consumes: `Config` (Task 1).
- Produces: `send_notification(subject: str, body: str, cfg: Config) -> None`(SMTP SSL, 비밀번호는 `BLOGPUB_SMTP_PASSWORD`; 실패해도 예외를 밖으로 던지지 않고 로그만 남김 — 알림 실패가 발행 결과를 가리면 안 됨).

- [ ] **Step 1: 테스트 작성** — `test_send_builds_message_with_subject_and_body`(smtplib.SMTP_SSL을 가짜로 교체, 수신자는 `cfg.mail_to`), `test_send_swallows_smtp_errors`(가짜가 예외 → 함수는 정상 반환), `test_send_missing_password_does_not_raise`.
- [ ] **Step 2: 실패 확인** — `pytest tests/test_notify.py -v`
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 통과 확인** — PASS.
- [ ] **Step 5: 커밋** — `git commit -m "블로그 발행기: 알림 메일"`

### Task 5: 네이버 에디터 발행 (Playwright)

**Files:**
- Create: `blog-publisher/src/blogpub/naver.py`
- Test: `blog-publisher/tests/test_naver_blocks.py`

**Interfaces:**
- Consumes: `Post` (Task 1).
- Produces: `class LoginRequired(Exception)`; `@dataclass(frozen=True) Block(kind: str, text: str)`(kind는 `"heading"` 또는 `"paragraph"`); `body_to_blocks(body: str) -> list[Block]`; `publish(post: Post, image: Path | None, mode: str, profile_dir: Path, blog_id: str) -> str`(`"draft"` 또는 `"published"` 반환; 로그인 필요/캡차 감지 시 `LoginRequired`; 그 외 실패는 일반 예외); `login_interactive(profile_dir: Path, blog_id: str) -> None`(브라우저 창을 띄워 운영자가 직접 로그인할 때까지 대기).

- [ ] **Step 1: 순수 함수 테스트 작성** — `test_body_to_blocks_splits_paragraphs_on_blank_lines`, `test_body_to_blocks_marks_double_hash_lines_as_heading_and_strips_marker`, `test_body_to_blocks_ignores_extra_blank_lines`.
- [ ] **Step 2: 실패 확인** — `pytest tests/test_naver_blocks.py -v`
- [ ] **Step 3: `body_to_blocks` 구현 후 통과 확인.**
- [ ] **Step 4: `publish` / `login_interactive` 구현.** 영구 프로필(`launch_persistent_context`)을 쓰고, 사람처럼 보이도록 키 입력 사이에 짧은 지연을 둔다(우회 목적이 아니라 에디터가 입력을 놓치지 않게). 순서: 글쓰기 화면 열기 → 로그인 화면/캡차 감지 시 `LoginRequired` → 카테고리 선택(`post.category`) → 제목 → 이미지가 있으면 본문 맨 위에 업로드 → 블록별 입력(소제목은 굵게) → 해시태그 → `mode == "draft"`이면 임시저장, `"publish"`이면 발행 → 완료 신호(임시저장 토스트 또는 발행 완료 URL)를 확인한 뒤에만 결과 문자열 반환. 셀렉터는 네이버 에디터 현재 구조에 맞춰 이 파일 한 곳에만 둔다.
- [ ] **Step 5: PC에서 수동 검증(이 클라우드 환경은 네이버 접속 불가).** (a) `python -m blogpub login` 으로 1회 로그인 (b) 샘플 `post.json`으로 `draft` 모드 실행 → 네이버 임시저장함에 제목·카테고리·이미지·소제목 굵기·해시태그가 맞게 들어갔는지 눈으로 확인 (c) 로그아웃 상태에서 실행 → `LoginRequired`로 멈추는지 확인. 결과를 README의 "검증 기록"에 적는다.
- [ ] **Step 6: 커밋** — `git commit -m "블로그 발행기: 네이버 에디터 입력과 로그인"`

### Task 6: 실행 흐름 연결과 실패 처리

**Files:**
- Create: `blog-publisher/src/blogpub/run.py`, `blog-publisher/src/blogpub/__main__.py`
- Test: `blog-publisher/tests/test_run.py`

**Interfaces:**
- Consumes: Task 1~5의 모든 함수.
- Produces: `@dataclass(frozen=True) Deps(publish: Callable[..., str], make_image: Callable[..., Path | None], notify: Callable[[str, str, Config], None])`; `run(cfg: Config, today: date, deps: Deps) -> str`(`"skipped_weekend"`, `"skipped_done"`, `"no_folder"`, `"draft"`, `"published"`, `"failed"` 중 하나). CLI: `python -m blogpub run --config <path>` 와 `python -m blogpub login --config <path>`.

규칙: 주말이면 알림 없이 종료. 폴더 없음 → 알림 후 종료. 이미 처리됨 → 조용히 종료. 검증 문제 있음 → 모드와 무관하게 `draft`로 강제 + 문제 목록을 알림에 포함. 이미지 None → `draft`로 강제 + "이미지 생성 실패" 알림. `LoginRequired` → 알림, 완료 표시 없음. 그 외 예외 → 알림, 완료 표시 없음. 성공 시 `mark_done` 후 알림(모드, 제목). 알림 제목에는 글 제목이 아닌 `[블로그 자동 발행] 결과` 형식만 쓴다.

- [ ] **Step 1: 실패하는 테스트 작성(가짜 Deps 사용)** — `test_weekend_returns_skipped_and_sends_nothing`, `test_missing_folder_notifies_and_returns_no_folder`, `test_already_done_does_nothing`, `test_second_run_same_day_does_not_publish_twice`, `test_validation_problem_forces_draft_even_in_publish_mode`, `test_image_failure_forces_draft_and_notifies`, `test_login_required_notifies_and_does_not_mark_done`, `test_publish_exception_does_not_mark_done_so_rerun_retries`, `test_success_marks_done_and_notifies_with_mode`, `test_notification_subject_never_contains_post_title`.
- [ ] **Step 2: 실패 확인** — `pytest tests/test_run.py -v`
- [ ] **Step 3: 구현.**
- [ ] **Step 4: 전체 통과 확인** — `pytest -v` → 전부 PASS.
- [ ] **Step 5: 커밋** — `git commit -m "블로그 발행기: 실행 흐름과 실패 처리"`

### Task 7: Windows 설치와 작업 스케줄러

**Files:**
- Create: `blog-publisher/scripts/setup-windows.ps1`, `blog-publisher/README.md`

- [ ] **Step 1: `setup-windows.ps1` 작성.** 가상환경 생성, `pip install -e .`, `playwright install chromium`, 작업 스케줄러에 `BlogPublisher` 등록: 월~금 10:00, `-WakeToRun`, `-StartWhenAvailable`(PC가 꺼져 있던 경우 켜지면 실행), 로그는 `out\run.log`.
- [ ] **Step 2: `README.md` 작성.** 순서: Google Drive 데스크톱 설치와 `blog-posts` 폴더 동기화 확인 → `config.local.toml` 작성(금지 문자열, 메일 설정) → `BLOGPUB_SMTP_PASSWORD` 환경변수 → `python -m blogpub login` → 임시저장 모드로 수동 1회 → 작업 스케줄러 등록 → `draft`에서 `publish`로 바꾸는 방법과 전환 기준(임시저장 결과가 10영업일 연속 이상 없을 때).
- [ ] **Step 3: PC에서 검증(수동).** 작업 스케줄러에서 "실행"을 눌러 로그와 알림 메일이 오는지, PC 절전 상태에서 10시에 깨어나는지 하루 확인.
- [ ] **Step 4: 커밋** — `git commit -m "블로그 발행기: Windows 설치 스크립트와 안내"`

### Task 8: 클라우드 스케줄 작업 지침서 변경안

**Files:**
- Create: `docs/superpowers/cloud-task-changes.md`

- [ ] **Step 1: 변경안 문서 작성.** 운영자가 기존 스케줄 작업의 지침서에 그대로 반영할 수 있게 다음을 정리한다. (a) 실행 일정을 평일 08:xx KST로 변경 (b) [1]의 Gmail 검색(보낸 메일 제목)을 드라이브 `blog-posts` 폴더 이름 검색으로 대체(최근 60일, 카테고리 순서·중복 판단은 동일 규칙, 같은 날 폴더가 있으면 종료) (c) [5] 메일 발송을 `YYYY-MM-DD_<카테고리>_<제목 앞 20자>` 폴더에 위 `post.json` 형식으로 저장하는 것으로 대체(`image_prompt`는 글 주제를 일러스트로 묘사한 영어 한 문장, 사람 얼굴·글자 제외) (d) [4] 대표 사진 추천 항목 삭제 (e) 신상정보 점검·사실 확인 규칙은 그대로 유지 (f) 스케줄 작업에 구글 드라이브 연결이 켜져 있어야 함.
- [ ] **Step 2: 호환성 확인.** 변경안의 `post.json` 예시가 Task 1의 `load_post`로 읽히고 `validate_post`를 통과하는지 확인하는 테스트 `tests/test_post.py::test_cloud_task_example_passes_validation`을 추가한다(예시 JSON을 문서에서 복사해 `tests/fixtures/`에 둔다).
- [ ] **Step 3: 커밋** — `git commit -m "클라우드 작업 지침서 변경안 추가"`

### Task 9: 임시저장 시범 운영과 전환

- [ ] **Step 1:** 운영자가 변경안을 클라우드 작업에 적용하고, 이틀 정도 두 작업을 동시에 켜 둔다(기존 메일 발송은 유지해 비교).
- [ ] **Step 2:** 1~2주 `draft` 모드로 운영. 매일 임시저장함에서 글·이미지·카테고리를 확인하고 문제를 기록한다.
- [ ] **Step 3:** 문제가 없으면 `config.local.toml`의 `mode`를 `publish`로 바꾼다. 이후에도 알림 메일에서 실패와 `draft 강제` 건을 확인한다.

---

## Self-Review 결과

- 스펙 커버리지: 흐름 1~8(Task 6~8), 이미지 정책·실패 처리(Task 3, 6), 로그인·보안(Task 5, 6), 발행 전 안전장치(Task 1, 6), 모드 전환(Task 1, 9), 평일 10시와 클라우드 변경(Task 7, 8). 빠진 것 없음.
- 타입 일관성: `Config`, `Post`, `Block`, `Deps`, `ImageError`, `LoginRequired`는 정의한 Task의 이름과 모든 사용처가 같다.
- 외부 의존: 네이버 에디터 셀렉터, 이미지 서비스 약관과 무료 모델명, 네이버 AI 표시 정책은 구현 중 PC/공식 문서에서 확인해야 하는 항목(Task 3 Step 1, Task 5 Step 5).
