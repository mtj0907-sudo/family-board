# blogpub — 네이버 블로그 자동 발행

클라우드가 구글 드라이브에 만든 글(`blog-posts/YYYY-MM-DD_카테고리/post.json`)을
평일 오전 10시(KST)에 네이버 블로그에 임시저장 또는 발행하고, 무료 AI 이미지를 맨 위에 넣고, 결과를 메일로 알립니다.
설계: `docs/superpowers/specs/2026-11-30-naver-blog-autopublish-design.md`

## 설치 (Windows PC, 한 번만)
1. Python 3.11+ 설치. **Google Drive 데스크톱** 설치 후 `blog-posts` 폴더가 동기화되는지 확인.
2. `config.example.toml` 을 `config.local.toml` 로 복사해 값을 채웁니다. `forbidden_terms` 에 본문에 나오면 안 되는 문자열(회사 도메인 등)을 넣습니다. **이 파일은 커밋하지 않습니다.**
3. 환경변수 설정(PowerShell, 비밀번호는 Gmail 앱 비밀번호 등):
   ```powershell
   setx BLOGPUB_SMTP_PASSWORD "앱비밀번호"
   setx CF_ACCOUNT_ID "..."   # 선택: 이미지 대체 경로(Cloudflare)
   setx CF_API_TOKEN "..."    # 선택
   ```
4. 새 PowerShell 에서 `.\scripts\setup-windows.ps1` 실행(가상환경, 의존성, Chromium, 작업 스케줄러 등록).
5. 네이버 최초 로그인(한 번만, 직접):
   ```powershell
   .\.venv\Scripts\python.exe -m blogpub login --config config.local.toml
   ```
6. 임시저장 모드(`mode = "draft"`)로 수동 1회: `.\.venv\Scripts\python.exe -m blogpub run --config config.local.toml` 후 네이버 임시저장함 확인.

## 운영
- PC는 **로그인된 상태**여야 합니다(화면 잠금은 괜찮고, 로그아웃은 안 됨). 작업은 절전에서 깨워 실행됩니다.
- 로그인이 풀리거나 캡차가 뜨면 멈추고 메일로 알립니다. `login` 을 다시 실행하세요. 우회하지 않습니다.
- 모든 이미지 서비스가 실패한 날은 글만 임시저장하고 알립니다. 사진을 직접 넣어 발행하세요.
- 로그: `out\run.log`.
- **발행 전환**: `config.local.toml` 의 `mode = "publish"`. 전환 전 확인: (1) 임시저장 결과가 10영업일 연속 문제없음 (2) Pollinations/Cloudflare 이미지의 상업적 이용 약관을 직접 확인(설계 문서 9번 참고).
- 네이버 화면이 바뀌어 입력이 깨지면 `src/blogpub/naver.py` 의 `SELECTORS` 를 고칩니다.

## 테스트 (개발)
```powershell
.\.venv\Scripts\pip.exe install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
```

## 검증 기록 (PC에서 채우기)
- [ ] 로그인 1회 후 draft 모드: 제목·카테고리·이미지·소제목 굵기·해시태그가 맞게 임시저장됨
- [ ] 로그아웃 상태 실행 → 멈추고 알림 메일이 옴
- [ ] 작업 스케줄러 "실행" → `run.log` 와 알림 메일 확인
- [ ] 절전 상태에서 평일 10시에 깨어나 실행됨(하루 관찰)
- [ ] 일부러 중간에 끊은 뒤 다시 실행 → '작성 중인 글' 이어쓰기 알림을 거절하고 새 글로 들어가는지, 제목·본문이 겹치지 않는지
- [ ] 에디터의 'AI 활용' 표시 위치 확인 후 필요하면 `SELECTORS["ai_label"]` 수정
