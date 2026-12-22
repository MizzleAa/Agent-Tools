# 진행 중인 개발 작업 (세션이 끊겨도 이어서 하기 — CLAUDE.md 가 이 파일을 가리킨다)

마지막 갱신: 2026-12-22 17:00 — '분석 → 생성 → 요약 영상 · 모델 비교' (맨 아래 절) 끝. 남은 것은 사용자 몫: PR 합치기 · 전체 기간 데이터셋을 만들지 결정.

## 요청 (2026-11-12 사용자)
1. 하네스를 기업·프로젝트 단위로 여러 개 + 옆에 '＋ 새 용도' — 하네스 + 용도 기준으로 워크플로를 만든다
2. '용도별' → '용도' (끝남)
3. CLI 에 Claude 말고 Gemini · OpenAI(Codex) 추가
4. 세션이 끊겨도 이어서 하게: CLAUDE.md + .claude/ (이 파일)

## 1. 하네스 여러 개 — 코드 끝, 화면 확인 남음
- [x] agent/harness.py — scope(harnesses/<id>), active(), list/create/update/delete_scope, find_role, 자료 경로 '@id/경로'
- [x] config.Settings.harness, loop.py, tools/knowledge.py, profiles.py(scopes), workflow.py(node.harness + lint)
- [x] server/api/harness.py (?scope=, /harness/scopes), catalog.py (GET /harnesses), runs.py (RunCreate.harness), settings bundle.harnesses
- [x] CLI: instructions.build(harness_id), manager(add_dirs, sdk_agents scopes), store 칸 harness, API harness 필드
- [x] 화면: 설정 › 하네스 [📁 공통][🏢 회사][📂 프로젝트][＋ 새 하네스] · 하네스 안 '용도 ＋ 새 용도' · 워크플로 노드 하네스 선택
- [x] 화면: 입력창 순서 모델 · 추론 · 하네스 · 용도 · 위치 · 승인 (로컬·API·CLI 같게)
- [x] tests/test_harness_scopes.py

## 3. CLI 엔진 Codex · Gemini — 백엔드 끝, 화면 남음
- [x] 조사: .claude/work/codex_appserver.md · .claude/work/gemini_acp.md
- [x] agent/claude_code/engines.py (JsonRpcProcess · locate · Installer · LoginFlows · CodexDriver · GeminiDriver), gemini_login_url.mjs
- [x] manager.py: Runner.engine/driver · _start_engine · _EngineSink · _engine_ask(acceptEdits·plan) · _engine_result · history_page
- [x] store.py: sessions.engine 칸 · engine_messages 표 / service.py engine 인자 / settings codex_path · gemini_path
- [x] server/api/claude_code.py: engine 필드 · /status engines[] · POST /engines/{engine}/login · /install
- [x] 개발용 CLAUDE.md 가 CLI 대화에 새지 않게 claudeMdExcludes (실제 CLI 로 확인함 — 없으면 부모 CLAUDE.md 를 읽는다)
- [x] tests/test_cli_engines.py (가짜 CLI tests/fake_engine_cli.py), conftest 가 진짜 CLI 를 찾지 않게
- [x] 계약 export(scripts/export_openapi.py) + web `npm run gen:api`
- [x] 화면 lib.ts: 모델 선택 값 'cc:<모델>'(Claude) · 'cx:<모델>'(Codex) · 'gm:<모델>'(Gemini) 풀이 함수, isCc 가 셋 다
- [x] 화면 Composer ModelSelect: CLI 묶음 이름 'CLI (외부 · 온라인)' + ⌘ Claude Code · ⌘ Codex · ⌘ Gemini (모델은 status.engines[].models), 엔진별 문제 표시
- [x] 화면 AppState ccReady 엔진별 · CcChatView: engine 넘기기(startAuto), 대화 중 다른 엔진 고르면 새 대화, 엔진 이름 표시, Gemini 는 추론 선택 숨김, 권한 모드 설명
- [x] 화면 ToolCard: 'Patch'(Codex diff — changes[{path,kind,diff}]) 그리기
- [x] 화면 CcConnection(관리 › 외부 AI 모델 › CLI): Codex · Gemini 칸 — 설치 상태·경로·버전·로그인(버튼 → 받은 url 을 새 창으로)·설치 버튼·상태 새로고침
- [x] 사용자에게 알릴 것: Codex 는 '로그인됨'으로 보이지만 토큰 만료 → CLI 탭에서 다시 로그인 필요. Gemini 도 첫 로그인 필요

## 마무리
- [x] 전체 pytest(661 통과) · web vitest · npm run build
- [x] 임시 서버(8766)로 화면 확인 (스크래치 agent_test_server.py 방식 — 끝나면 프로세스 정리)
- [x] 진행 중 실행·CLI 세션이 없는지 확인 후 관리 서버 재시작 (19:28) (메모리 server-restart-detached)
- [x] README · docs/CLI_ClaudeCode_완료보고.md · 메모리 갱신, 사용자에게 바꾼 파일 보고
- [x] 다 끝나면 주기 점검 cron 지우기 (CronList → CronDelete)

---

# 사용자 설명서 (2026-11-13 요청: "사용자 설명서 캡쳐 다 찍어서 마크다운으로")

결과: `docs/사용자설명서.md` + 캡처 `docs/images/manual/NN_이름.png`. 캡처는 임시 데이터 시험 서버(8766, 로그인 모드, 관리자 admin)로 —
실제 서버 · 계정 · 기록은 쓰지 않는다. 시험 서버 스크립트: 세션 scratchpad 의 agent_test_server.py (MANUAL_LOGIN=1, 데이터 폴더 인자).

- [x] 시험 서버 준비 (새 임시 데이터 폴더, 하네스 예시 파일, 로그인 모드)
- [x] 캡처: 첫 관리자 만들기 · 로그인
- [x] 캡처: 대화 화면(새 작업 · 입력창) · 로컬 모델 작업 진행/승인/결과 · 지침 보기
- [x] 캡처: CLI 대화(승인 패널 · 결과)
- [x] 캡처: 작업 폴더 · 코드 / 파일 탐색기 / 상태 · 연결
- [x] 캡처: 설정 · 프롬프트 (하네스 공통 · 프로젝트 하네스 · 용도 · 워크플로 · 공통 탭 몇 개)
- [x] 캡처: 관리 (사용자 · 회사 / 외부 AI 모델 API · CLI / 기록 · 사용량 / 접속 설정) · 내 계정
- [x] (고친 것: 입력창 줄바꿈, 대화 칸 가로 넘침 .thread/.assistant/.tool-body/.wf-body minmax — app.css)
- [x] docs/사용자설명서.md 쓰기 (화면별 설명 + 캡처), README 에 링크
- [x] 시험 서버 · 남은 프로세스 정리

---

# 설명서 8장(하네스 · 설정 · 프롬프트) 자세히 (2026-11-13 요청: "하네스 쓰는거랑 설정 프롬프트 쪽을 자세하게")

- [x] 조사: 설정 화면 · 지침 조립 순서 · 하네스 세부 (Explore 에이전트)
- [x] 추가 캡처 (시험 서버 8766, 같은 manual 데이터): 새 하네스 창 · 대상 회사 창 · 자료 만들기 창 · 폴더 지침 편집 · 새 용도 창 ·
      용도 아래쪽(프롬프트 구성 · 도구 · 파라미터) · 용도 미리보기 · 공통 블록 · 변수 · 실행 파라미터 · 변경 기록 · 지침 보기(CLI) · 새 워크플로 창
- [x] docs/사용자설명서.md 8장 다시 쓰기 (원리 · 파일 작성법 · 화면별 절차 · 처음 세팅 순서) — 개인정보 가리기 확인
- [x] 시험 서버 정리 · 진행표 마무리 · cron 지우기

---

# 이사: C:\workspace\Agent → C:\workspace\Agent-Tools (2026-11-14 요청: "옮기고 정상동작 확인, git 에 올릴 준비, 불필요한 것 지우기")

Agent-Tools = github.com/MizzleAa/Agent-Tools 빈 clone (main, 커밋 없음). 같은 C: 드라이브라 폴더째 옮기기(이름 바꾸기)는 즉시.
**이 파일도 옮긴 뒤에는 C:\workspace\Agent-Tools\.claude\work\progress.md 에서 이어서 한다.**

- [x] 조사: .gitignore · requirements · 절대 경로(C:\workspace\Agent) 쓰인 곳 · DB 안 경로 · learn/eval 내용
- [x] 진행 중 작업 확인 후 관리 서버 · 모델 서버 끄기
- [x] 옮기기 (models · workspace · runtime · data · 코드 전부 → Agent-Tools, .git 은 그대로)
- [x] .venv 다시 만들기 (pip freeze 79개 그대로) (또는 옮겨서 고치기) · web node_modules
- [x] 절대 경로 고치기 (DB workdir · CLAUDE.md · 문서 · 설정) + Claude 메모리 새 프로젝트 폴더로 복사
- [x] 정상 동작 확인: pytest 664 통과 · vitest 26 · tsc · build · 서버 켜기(작업 스케줄러, 03:13) · 화면(8766) · 모델 서버(health ok) · CLI 3종 감지
- [x] 불필요한 것 지우기 (코드 폴더 __pycache__ · .pytest_cache — workspace/ 는 사용자 작업 결과라 그대로)
- [x] git: .gitignore 정리(connections.yaml · .claude 잠금/로컬 설정 · *.log · .env) · 사내 IP/시스템 이름 가림 · 첫 커밋 e6c572a (312개, 12MB)
- [x] push (11-14 사용자 확인 · collaborator 초대 뒤, main = b2e2d23) — 앞으로는 브랜치 → PR
- [x] 새로 clone 해서 pytest 전체 — 1개 실패(개발 규격 사본 비교가 줄 끝 CRLF 에 걸림) → 브랜치 fix/standards-test-line-endings
      PR 대기 (clone 에서 667 통과). 합친 뒤 이 PC 에서 git pull
- [ ] 옛 폴더 C:\workspace\Agent 정리 (사용자 확인 뒤) · 보고

---

# '/' 명령어 (2026-11-14 요청: "웹에서도 클로드처럼 / 치면 명령어 나왔으면" → "진행 바랍니다" = CLI + 로컬·API 둘 다)

입력창 맨 앞 '/' → 위로 목록, 글자로 좁히기, ↑↓ · Enter/Tab 고르기 · Esc 닫기.
CLI 명령(그대로 CLI 로 보냄) + 웹 명령(입력창 선택 칸 바꾸기: 새대화·모델·추론·하네스·용도·워크플로·승인·스텝·지침).

- [x] 조사: SDK get_server_info()['commands'] 모양 (스크래치 폴더에서 실제 CLI 초기화만) · Gemini available_commands_update 모양
- [x] 백엔드: Claude 명령 목록(연결 직후 get_server_info) · Gemini available_commands_update → runner.commands, init 에 싣기, 엔진별 마지막 목록 캐시
- [x] API: 새 대화용 명령 목록 (GET /claude-code/commands?engine=) · 계약 export + gen:api · 테스트
- [x] 화면: slash.ts (목록 거르기 · 순수 함수 + vitest) · SlashMenu 부품 · 로컬·API Composer 에 웹 명령 · CcChatView 에 CLI 명령 + 웹 명령
- [x] (도중 요청 "클로드 말고 로컬 이런 것도?") 로컬·API·Codex 에도 실제 동작 명령: 하네스 commands/*.md (모든 모델 — GET /commands,
      설정 › 하네스 '명령' 칸) · 기본 요청 /init · /review · 로컬 /usage · /context · /retry · /stop
- [x] 확인: pytest 667 통과 · vitest 33 · tsc · build · 시험 서버(8766) 화면 (로컬 · Claude 실제 CLI 목록 · Codex · 하네스 명령 펼쳐 보내기 · /stop · /usage · /context)
      · 관리 서버 재시작 12:51 (실행·CLI 세션 없음 확인, auth/me 200 · llama ok)
- [x] 보고 · 설명서/README · cron 지우기 — 끝 (2026-11-14 12:55)

---

# CI/CD + 로드맵 7·9·10 (2026-11-14 요청: "마저 이어서 진행하고 ci/cd 기능도 — 모델 업로드보단 tdd 로")

작업 방식: 작업마다 브랜치 → 테스트 먼저(TDD) → push → GitHub Actions 초록 → PR 링크 (사용자가 합침). main 에 바로 올리지 않는다.
(README 로드맵 8 '프로필 편집 화면'은 이미 됨 — 설정 · 프롬프트 › 용도. 10 의 MoE 모델(qwen3.6-35b-a3b)도 됨 → eval 15개만 남음)

- [x] CI/CD (ci/github-actions) — Actions 초록 (테스트 격리 고침: 사용자 폴더 · 셸 5.1 고정 · node 시간 제한): .github/workflows/ci.yml (windows · pytest + web tsc/vitest/build/계약), release.yml (태그 v* → 모델 없는 코드 zip + Release), README 'CI/CD · TDD' — Actions 초록 확인 → PR
- [x] 7 문서 Q&A (feat/doc-qa, CI 초록 — 진짜 Qwen3-Embedding 으로 거리 재서 컷오프 · 조사 떼기): 임베딩(Qwen3-Embedding-0.6B, llama-server --embedding, CPU) + sqlite-vec + FTS5 하이브리드, 문서 색인 도구 · 검색 도구 · 용도, 임베딩 없으면 낱말 검색으로 — 테스트 먼저
- [x] 9 예약 실행 (feat/schedules, 화면 확인 · CI 초록): apscheduler, 예약 저장 · API · 대화 화면에서 예약 (/schedule · 사이드바 목록) — 테스트 먼저
- [x] 10 eval 15개 (feat/eval-15, CI 초록 — qwen3.5-9b 13/15, fix_bug · write_script 는 coder 규격 과잉): 과제 10개 더 + 과제 파일 검사 테스트, README 로드맵 갱신 (8 · 10 완료 표시)
- [x] 보고 (11-14 17:55). 작업 폴더는 main 으로 되돌리고 web 다시 빌드
- [ ] 사용자 몫: PR 순서대로 합치기 ci/github-actions → feat/doc-qa → feat/schedules → feat/eval-15 (+ fix/standards-test-line-endings)
      → 합친 뒤: git pull · web build · 실서버 재시작(CLI 대화 없을 때) · 옛 폴더 정리(확인 뒤)

---

# MCP 바깥쪽(클라이언트) + 사내 API 요청 수행 + Gemini 로그인 오류 (2026-12-22 요청)

요청: "로컬 에이전트를 MCP 의 바깥쪽으로 — 등록해 둔 사내 데이터 관리 API(connections.yaml) 기준으로 사용자 요청을 수행.
예) '<프로젝트> 2026-12-17~18 에 들어온 데이터를 모아 datasets 만들어줘'. 하네스 먼저 수행 후 진행."
(도중 요청) "에러 뜨는 것도 해결" = 관리 › 외부 AI 모델 › CLI › Gemini '로그인 실패: This client is no longer supported for Gemini Code Assist for individuals…'
사내 이름 · 주소 · 계정 · 조사 세부 · 실제 시험 결과는 이 PC 의 `.claude/work/mcp_dldata.local.md` (git 제외) 에.

조사 요약:
- 사내 API 에 MCP 서버가 없음 → MCP 서버(안쪽)를 공개 저장소 밖(C:\workspace\mcp\…)에 따로 만들고, 에이전트는 MCP 클라이언트(바깥쪽)
- 사내 API 의 넓은 기간 이미지 검색은 매우 느림 → MCP 서버가 기간을 31일 이하로 제한, 개수(stats) 먼저
- Gemini: 2026-06-18 부터 Gemini CLI 가 개인 Google 계정(무료·AI Pro·Ultra) 거절 (UNSUPPORTED_CLIENT). 남은 길: Antigravity CLI
  (`agy`, %LOCALAPPDATA%\agy\bin\agy.exe, `agy acp` = ACP v1, auth: oauth-personal · gemini-api-key · agent-platform) ·
  Gemini CLI + 유료 GEMINI_API_KEY · Code Assist Standard/Enterprise
- mcp 파이썬 SDK 2.3.0 이 이미 .venv 에 있음 (claude-agent-sdk 의존) — Client(stdio/URL/in-process), MCPServer

작업 방식: 브랜치 feat/mcp-client (feat/eval-15 위에 쌓음 — 앞 PR 들이 아직 안 합쳐짐), 테스트 먼저, 끝나면 작업 폴더 main 으로 되돌리기.
사내 주소·계정·회사 하네스 내용은 커밋 금지 (harness/ · harnesses/ · .claude/work/*.local.md 는 .gitignore).

- [x] 1 하네스 먼저: harnesses/<프로젝트> — AGENT.md(프로젝트 지침, mcp: [서버]) · agents/dataset.md(용도) · commands/데이터셋.md · 자료/개념.md
- [x] 2 MCP 클라이언트 (바깥쪽): config.McpServer + connections.yaml mcp_servers · agent/mcp.py (Hub: 백그라운드 이벤트 루프, stdio·HTTP, 연결 유지·재연결,
      도구 목록 캐시, call) · 도구 이름 mcp__<서버>__<도구> · 권한(readOnlyHint → read, 아니면 send=승인) · 루프에 붙이기(용도 tools 의 mcp__…, 하네스 mcp:)
      · 시스템 지침에 MCP 서버 안내 · 테스트(가짜 MCP 서버 tests/fake_mcp_server.py)
- [x] 3 MCP 서버 (안쪽): 사내 데이터 관리 MCP 서버 — 공개 저장소 밖, 도구: 프로젝트 · 이미지 개수/찾기 · 데이터셋 목록/상세/만들기 · 이미지 붙이기
- [x] 4 API · 화면: /api/v1/mcp-servers (추가·고치기·삭제·연결 시험), 상태 · 연결 'MCP 서버' 카드, 용도 도구에 MCP 서버, 계약 export + gen:api
- [x] 5 CLI 엔진에도 같은 MCP 서버 (Claude SDK mcp_servers · ACP session/new mcpServers · Codex config mcp_servers.*)
- [x] 6 Gemini 오류: UNSUPPORTED_CLIENT 감지 → 한국어 안내 · 상태 '연결됨' 대신 '개인 계정 막힘' · Antigravity CLI(agy acp) 찾기·설치·로그인·대화 ·
      API 키 저장(GEMINI_API_KEY) — 시험 서버에서 실제 Gemini CLI 오류로 감지 확인
- [x] 7 확인: pytest 734 통과 · vitest 37 · tsc · build · GitHub Actions · 실제 모델 요청 시험(local.md) — 실제로 만들기는 사용자 확인 뒤
- [x] 8 보고 · README · push(feat/mcp-client) · PR 링크 · 작업 폴더 main(+ web 다시 빌드) · 시험 서버 정리 · cron 지우기 (2026-12-22)
- [ ] 사용자 몫: PR 합치기 (앞 PR 들 → feat/mcp-client) → git pull · web build · 실서버 재시작 · 실제 데이터셋 만들기는 관리자 계정으로 확인
      (Gemini 는 끝 — Antigravity CLI 설치 · 로그인 · 실제 대화까지 확인함, 12-22 오후)

---

# 기간별 통계 · 사용자 활동 (2026-12-22 추가 요청: "MCP 로 일정에 따른 통계 분석, 그 유저가 어떤 행위를 했는지")

하네스 먼저 → MCP 서버(저장소 밖) 도구 → 실제 모델 시험. 사내 세부는 `.claude/work/mcp_dldata.local.md`.

- [x] 하네스: 용도 `stats` (조회만 · 도구 8개를 용도에서 골라 붙임) · 명령 `/일별통계` · `/사용자활동` · 자료에 통계 항목 뜻 · 권한.
      데이터셋 용도도 도구를 골라 붙이게 (하네스 머리말 mcp: 로 전부 붙이면 소형 모델에 도구가 너무 많다)
- [x] MCP 서버 도구: image_trend(일별 · 주별 들어온 이미지 · 불량률 · 요약) · labeling_stats · dataset_activity(이벤트: 언제 · 누가 · 어떻게) ·
      user_activity(한 사람의 라벨링 · 데이터셋 작업 · 검수 → 시간 순 타임라인) · review_stats · list_users(관리자만) — 가짜 API 시험 16개
- [x] 에이전트: MCP 결과에서 계정 아이디는 가리지 않는다 (활동 결과에 사람 이름으로 나온다 — 비밀번호 · 토큰만 가림)
- [x] 실제 모델(qwen3.5-9b) 시험: 일별 통계 2스텝 · 본인 활동 2스텝 · 다른 사람(관리자 아님) → 권한 안내 · partial
- [ ] 사용자 몫: 다른 사람 활동 · 사람 목록은 관리자 계정으로 사내 API 계정을 바꿔야 보인다

---

# MCP 도구 더 + 하네스 맵 (2026-12-22 요청: "이어서 할 수 있는 기능 최대한 + 프로젝트 하네스 노드를 맵으로. 현 코드 하네스 업데이트 후 진행")

브랜치 feat/mcp-client 에 이어서 (실서버가 이 브랜치로 돈다 — 끝나면 실서버 재시작). 사내 세부는 `.claude/work/mcp_dldata.local.md`.

- [x] 1 하네스 갱신 (먼저): 용도 4개 (dataset 만들기 · stats 통계 · explore 둘러보기 · organize 정리) · 명령 머리말 role: · 새 명령 · 자료
- [x] 2 MCP 서버 도구 더 (저장소 밖): 읽기 dataset_summary · dataset_images · image_info · list_groups · list_class_sets · compare_periods ·
      attribute_breakdown / 바꿈(승인) copy_dataset · update_dataset · remove_images_from_dataset · create_group · add_datasets_to_group — 가짜 API 시험
- [x] 3 명령 → 용도: 하네스 명령 머리말 role 을 API · 입력창이 따름 (그 명령을 쓰면 그 용도로 실행)
- [x] 4 하네스 맵: GET /api/v1/harness/map?scope= (노드 · 선) + 설정 › 하네스 '맵' (SVG, 노드를 누르면 그 파일 · 도구 설명)
- [x] 4-1 (추가 요청) 표를 깔끔하게: 제목 바로 아래(빈 줄 없이) 쓴 표도 표로 · 숫자 칸 오른쪽 맞춤 · 줄무늬 · 합계 줄 · 짧은 칸은 한 줄로 · 도구 카드의 표도
- [x] 4-2 (추가 요청) "라벨링한 이미지 보여줘": MCP 결과의 이미지를 실행 폴더에 저장해 대화에 그림으로(크게 보기 · ← →) · 라벨을 그린 이미지를 주는 도구 ·
      하네스 명령 `/라벨보기` · `/이미지보기` · CLI(Codex · Antigravity) 도구 결과의 이미지 · 보내기 단추로도 '/' 명령이 펼쳐지게 (고침)
- [x] 5-1 확인: pytest 756 통과 · vitest 46 · tsc · build · 실제 모델(라벨보기 · 이미지보기 · 일별통계) · 화면 1400 / 760 px (시험 서버 8766)
- [x] 5-2 설명서(docs/사용자설명서.md)에 맵 · 명령 role · 표 · 이미지 · MCP 서버 + 캡처 25~27(예시 데이터) · 실제 CLI 셋으로 이미지 결과 확인(예시 데이터만)
- [x] 5-2a 그때 찾아 고친 것: 한글 라벨 글자(□□ — MCP 서버에 WINDIR 없음) · Claude Code 결과의 내부 경로 줄 · Antigravity 의 MCP 호출이 '명령 실행'으로만 보임
      (이름 · 인자 · 그림) · Antigravity 가 작업 폴더 안 쓰기를 묻지 않음(→ 전용 설정으로 묻게, gemini_acp.md 9) · 답 속 file:/// 링크
- [x] 5-3 push(2049d45) · Actions 초록(서버 테스트 · 화면) · 실서버 재시작 13:56 (실행 · CLI 세션 · 열린 연결 없음 확인 뒤 — auth/me 200 · llama ok)
- [x] 6 보고 · 메모리 · 시험용 사본 지우기 · 주기 점검 지우기 — 끝 (2026-12-22 14:05)
- [ ] 사용자 몫: PR 합치기 — feat/mcp-client 하나에 앞의 네 브랜치가 다 들어 있다 (+ fix/standards-test-line-endings)

---

# 관리자 계정 · 실제 규모 (2026-12-22 14시 요청: 실제 데이터셋은 관리자 계정으로)

사내 세부는 `.claude/work/mcp_dldata.local.md`. 이 저장소의 코드는 바뀌지 않았다 (하네스 · MCP 서버는 저장소 밖 → 실서버 재시작 필요 없음).

- [x] 1 앱 사용자의 사내 API 계정을 관리자 계정으로 (config/user_secrets.yaml, 옛 계정은 같은 파일에 보관) — 조회로 확인
- [x] 2 하네스: 수만 장 기준 절차(개수 → 설명에 개수 → 붙이기에 expect) · 조건을 이름에 · 명령은 사용자가 친 말이 맨 앞(대화 목록에서 구별)
- [x] 3 MCP 서버(저장소 밖): 이미지 붙이기를 검색 조건으로 나눠서 · 센 수와 다르면 멈춤 · 속성 값 끝까지 찾기 · 사람 별명 · 많은 사람/이벤트 묶기 — 시험 58 통과
- [x] 4 실제 모델: 가짜 서버(수만 장)에서 끝까지 · 진짜 서버는 조회만 통과시키는 중계로 승인 요청까지
- [x] 5 진짜 서버에 샘플 데이터셋 하나 (사용자 요청 '10개만 추려서 샘플본') — 골고루 고르는 도구를 더하고, 실제 모델 + 승인으로 만들어 되읽어 확인.
      사용자가 보고 나서 직접 지웠다 (14:56) → '지우지 말 것'은 끝난 이야기 · 이미지 날짜를 한국 시각으로 고침

---

# 분석 → 생성 → 요약 영상 · 모델 비교 (2026-12-22 15시 요청: "라벨 친 이미지로, qwen 과 Gemini 를 각각 영상으로 찍어 처리 속도 · 올바르게 했는지 비교")

사내 세부는 `.claude/work/mcp_dldata.local.md`. 브라우저는 Brave 만 쓴다 (사용자: "크롬으로 하지마"). 정답 = 모델과 상관없이 회사 서버를 직접 읽은 값.

- [x] 1 하네스: 용도 `pipeline` · 명령 `/분석생성요약` / MCP 서버(저장소 밖): 라벨 친 이미지 찾기 · 라벨 데이터셋을 도구 하나로 만들기 — 시험 84 통과
- [x] 2 화면: 대화가 가장 최근 내용을 따라 내려가게 (`web/src/lib/follow.ts` · `ui/useFollow.ts`) · 이미지는 받은 자리에(뒤에 일이 이어지면) ·
      결과 글과 보내기 단추는 늘 오른쪽 끝에 · CLI 대화에서 글의 첫 조각이 두 번 보이던 것 · Antigravity 의 할 일 목록 카드
- [x] 3 여러 번 돌려 보고 찾아 고친 것 (한 번만 찍어서는 몰랐다): 두 모델 다 3번 중 1번은 분석만 하고 끝냄 → 용도 머리말 `finish_with`
      (로컬 `agent/loop.py` · CLI `manager._go_on`) · 새로 만들지 않고 원본에 담으려 함 → MCP 서버가 막음 · 요청마다 인증서를 읽어 느림 → `agent/tls.py` 와 MCP 서버
- [x] 4 촬영: qwen · Gemini 를 같은 상태에서 하나씩 → 정답과 견줌 (둘 다 데이터셋은 원본과 같음) · 나란히 비교 영상. 영상은 `workspace/2026-12-22_시연영상/` (git 제외)
      녹화 없이 반복한 평균: qwen 50초(5번) · Gemini 53초(6번) — 속도는 비슷, 글은 Gemini 가 더 자세하고 정확
- [x] 5 시험 765 통과 · push · 실서버 재시작 · 시험 서버(8766)와 중계(8771) 끄기 · 계정 사본 지우기
- [ ] 사용자 몫: 전체 기간 데이터셋을 만들지 정하기 · PR 합치기
