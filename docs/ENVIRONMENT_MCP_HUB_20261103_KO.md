# 4클라이언트 공통 MCP 도구 허브 (2026-11-03)

네 코딩 클라이언트(Claude CLI, Claude Desktop Code, Codex CLI, ChatGPT Desktop)가 하나의 MCP Control(`agent-tools`)에서 같은 개발 조사 도구를 쓰도록 확장한 기록이다. 모델 연결(OpenCodex 10100 → Strata 8080)은 그대로 두었고, 바꾼 쪽은 MCP 도구 경로만이다.

## 목표 구조

```
[Claude CLI / Desktop Code / Codex CLI / ChatGPT Desktop]
        └─ OpenCodex(10100) ─ Strata(8080) ─ 로컬 LLM        ← 모델 연결 (변경 없음)
        └─ agent-tools 디스패처(MCP Control, stdio)
              ├─ Web Search(SearXNG 8888 등 라우터)          ← 기존 유지
              ├─ cua-driver / rea(자식 stdio)                 ← 기존 유지
              └─ toolsetServers: github · context7 · huggingface · arxiv · openalex · serena · unity · unreal
```

OpenCodex는 모델 연결·프로토콜 중계만 담당하고 MCP 도구를 실행하지 않는다. 도구 실행은 각 클라이언트가 stdio로 붙은 `agent-tools`를 통해 한다.

## 조사된 현재 환경 (2026-11-03)

| 항목 | 확인 값 |
|---|---|
| OpenCodex | `@bitkyc08/opencodex` 2.95.0(npm), 작업 스케줄러 서비스 `opencodex-proxy`, 포트 10100(bun), 소유 정보 `~/.opencodex/service-state.json` |
| Strata | `serve.server` 포트 8080(프로필 strata-unsloth-ud-iq4_xs-nvfp4fork-uncensored-on-1m), 제어 8768, 모델 `qwen3.8-flash-next-unsloth-ud-iq4_xs`(text+image, reasoning, 1M 창) |
| 웹 검색 백엔드 | SearXNG(Docker, 127.0.0.1:8888, healthz 200) |
| 런타임 | node v24.22.1, npm 11.19.1, uv/uvx 0.13.1, git 2.55.0, PowerShell 기본 |
| 클라이언트 | claude 2.1.308(`~/.local/bin/claude.exe`), codex-cli 0.166.0-alpha.5.1 |
| 엔진 | Unity CLI 1.0.0-beta.12 + 에디터 6.0.85f1/6.3.27f2/6.7.0b7/7.0.0a12, UE_5.8(`C:\Program Files\Epic Games\UE_5.8`) |
| Codex 설정 위치 | `CODEX_HOME` 미설정 → 기본 `C:\Users\luiny\.codex` (Codex CLI와 ChatGPT Desktop 공통) |

클라이언트 연결 파일: Claude 사용자 범위 `~/.claude.json`(agent-tools) + 프로젝트 범위 `~/.claude.json` projects(strata-maintenance), Codex·ChatGPT Desktop `~/.codex/config.toml`의 `[mcp_servers."agent-tools"]`(strata-client-mcp 블록). Desktop Code는 이 두 Claude 파일을 그대로 사용한다. 설정 4종(`.claude.json`, `strata-mcp.json`, `.codex/config.toml`, `.opencodex/config.json`) 백업: `C:\Users\luiny\Strata-data\config-backups\2026-11-03-mcp-env\`.

## 디스패처 확장 (MCP Control)

기존 `agent-tools`는 CUA·REA 전용이었다(`search_tools`/`call_tool`의 서버 열거형 고정). 이번 변경으로 설정 파일의 `toolsetServers` 항목이 같은 검색·호출 표면에 합류한다.

- 저장소 변경: `tools/claude_mcp/lazy_dispatcher.py`(동적 서버 열거형·summary 노출), `tools/claude_mcp_config.py`(`toolsetServers` 검증·보존 — 설정 재적용 시 소실 안 함), 테스트 갱신·추가. 커밋 `89d0337d`.
- 검사: `python -m unittest tools.test_claude_mcp_lazy_dispatcher tools.test_claude_mcp_dispatcher_bounds` 40개 통과, `tools.test_claude_opencodex_client` 84개 통과, `tools.test_claude_mcp_rea_launcher` 2개 통과 (Strata 가상환경 파이썬, 2026-11-03).
- 동작: 도구가 필요한 서버만 `search_tools` 선택 시점에 시작한다. 클라이언트 컨텍스트에는 항상 `search_tools`·`call_tool`(+`web_search`) 2~3개 스키마만 노출되므로 서버 추가에 따른 컨텍스트 증가가 없다.
- 정본 설정: `~/.claude/strata-mcp.json`의 `toolsetServers`(각 항목 stdio command/args/env/summary). CLI 클라이언트는 새 세션부터 반영되고 열린 세션은 시작 시점의 설정을 유지한다. Claude Desktop 앱은 앱이 시작한 디스패처 연결을 Code 세션 간에 공유하므로, 앱 종료 후 재실행하거나 `/mcp`에서 `agent-tools`를 재연결해야 새 등록이 보인다(2026-11-03 실측: 검증용 새 Code 세션이 변경 전 디스패처 연결을 그대로 사용).
- Streamable HTTP 공통 서버는 새로 만들지 않았다. 네 클라이언트 모두 stdio 디스패처에 이미 연결돼 있어 중복이다. 필요해진 시점에 디스패처에 HTTP 수신 추가를 검토한다(미구축).

## 등록된 도구 서버

| 서버 | 실행 | 버전·라이선스 | 인증 | 실측 결과 (2026-11-03) |
|---|---|---|---|---|
| github | `~/.local/bin/github-mcp-server/github-mcp-server.exe stdio --read-only --toolsets=context,issues,pull_requests,repos,users` | v2.1.0(2026-11-03 릴리스, zip sha256 검증), MIT | gh CLI 인증 자동 사용(키링 gho_, repo 범위). PAT 복사 없음 | 도구 27개, `get_me`·`search_repositories` 성공 |
| context7 | `node.exe …npm\node_modules\@upstash\context7-mcp\dist\index.js`(전역 설치) | 4.5.0, MIT | 키 없음 = 저쿼터(키 있으면 상향, `CONTEXT7_API_KEY`) | `resolve-library-id`·`query-docs` 성공(Next.js 미들웨어 최신 문서 확인) |
| huggingface | `node.exe …@llmindset/hf-mcp-server\dist\server\stdio.js`(전역 설치) | 0.4.32, MIT | `DEFAULT_HF_TOKEN`(기존 `~/.cache/huggingface/token`의 OAuth 토큰을 env에 주입 — 코드가 읽는 변수명은 이쪽이고 `HF_TOKEN`은 안내 문구용. 만료 시 `hf auth login` 후 갱신) | 토큰 반영 확인(`hf_whoami` → @luiny0901), `hub_repo_search` 성공 |
| arxiv | `node.exe …@cyanheads\arxiv-mcp-server\dist\index.js`(전역 설치; 최초 `npx`로 운영) | 1.8.1(2026-10-29), Apache-2.0 | 불필요 | `arxiv_search_papers` 성공(MoE 논문 반환) |
| openalex | `node.exe …mcp-remote\dist\proxy.js https://mcp.openalex.org/mcp`(전역 설치) | 공식 호스팅(코드 MIT, 데이터 CC0) | openalex.org 계정 OAuth 서명 1회, 이후 본인 API 키($1/일 크레딧)로 실행. 토큰은 `~/.mcp-auth` 캐시 | 도구 18개 목록 + `search_works` 실호출 성공(rerank된 논문 반환, 2026-11-03) |
| serena | `~/.local/bin/serena.exe start-mcp-server --project-from-cwd --enable-web-dashboard false` | serena-agent 2.1.0(`uv tool install -p 3.13`), GPL-3.0 | 불필요(로컬) | REPL·`find_symbol`·`get_symbols_overview` 성공. 단 프로젝트 등록(`serena project create <dir> --ls <언어>`) 후 사용 |
| unity | `unity.exe mcp` | Unity CLI 1.0.0-beta.12(최신 beta.15), Pipeline 패키지 0.9.1-exp.1 | Unity 로그인(에디터가 패키지 다운로드 시 세션 만료로 실패할 수 있음 — `unity auth login` 후 Retry) | 에디터 실측 성공(2026-11-03, 재확인 11-04): 6.6.7f1 실행 중 허브 자식 서버가 도구 110개 노출(CLI `unity list` 기준 166), `get_hierarchy`가 SampleScene 루트·컴포넌트까지 반환 — CLI(`unity status`)는 현재 폴더 기준이지만 `unity mcp` 서버는 실행 중인 에디터를 전역으로 찾아, 다른 폴더의 Code 세션에서도 도구가 보인다(도구 0개인 경우는 에디터 미실행일 때뿐임) |
| unreal | `node.exe …mcp-remote\dist\proxy.js http://127.0.0.1:8000/mcp`(stdio→HTTP 브리지, 전역 설치) | mcp-remote 0.16.0, MIT | 불필요 | UE 5.8 공식 Unreal MCP(실험, HTTP/SSE만 지원) 연결 경로 확인. 에디터 종료 시 "접속 오류" 정상 보고. UE_5.8 설치에 `ModelContextProtocol`+`ToolsetRegistry` 플러그인 동봉 확인(파일 기준). 에디터 실측 성공(2026-11-04): 최소 BP 프로젝트(`C:\Users\luiny\UnrealProjects\McpCheck`)를 `-EnablePlugins=ModelContextProtocol,ToolsetRegistry,AllToolsets -ModelContextProtocolStartServer`로 기동, 앱 세션에서 `list_toolsets`가 ActorTools·SceneTools·ObjectTools·Niagara·Sequencer·UMG·SlateInspector 등 전체 툴셋을 반환. 기동 시점 충돌로 브리지가 끝나면 재시도하지 않던 디스패처 결함은 커밋 `66bc7d77`에서 수정(호출 이전 종료 시 자동 재시작, 테스트 41개 통과) |

미설치 항목과 근거:

- **GitHub 원격 서버/원격 프록시 미사용**: 로컬 바이너리로 동일 기능(읽기 전용·toolset 필터)을 커버.
- **GitNexus 미설치**: Serena와 기능 중복, 추가 이점 확인 전까지 보류. **Playwright 미설치**: CUA와 웹 브라우저 자동화가 겹치고 Codex·Desktop은 자체 브라우저 플러그인 보유. **Crawl4AI 미설치**: 원문 조회는 기존 웹검색 경로(web_search+fetch)로 확인됐고 필요 시점에 재검토.
- **Unity AI Assistant 인-에디터 MCP 서버**: 공식 폐기(deprecated) 상태라 설치하지 않았다(공식 문서). 대체가 이번 `unity mcp` 경로.

## 클라이언트 연결과 검증

- **Codex CLI**: `codex exec`로 agent-tools→search_tools→call_tool(github) 및 context7 3단계 시나리오 성공(총 27,243·29,178토큰). `CODEX_HOME` 미설정이므로 `~/.codex/config.toml`이 실제 사용 경로다.
- **Claude CLI**: 사용자 범위 설정에서 agent-tools 공유. 단 Desktop 전용 `CLAUDE_*`·`ANTHROPIC_*` 변수를 제거한 격리 실행(`claude -p`)에서만 정상(기존 관측과 동일). arxiv 도구 호출 성공(exit 0).
- **Claude Desktop Code**: 같은 `~/.claude.json`/`strata-mcp.json`을 사용하므로 설정 공유를 확인했다. 새 Code 세션은 앱이 시작한 디스패처 연결을 공유하므로 등록 변경 후 앱 재시작/`/mcp` 재연결이 필요하다. 2026-11-03 재연결 후 재시험에서 arxiv·github 도구 검색, web_search(SearXNG 경로), CUA 회귀가 모두 성공했다.
- **ChatGPT Desktop**: Codex와 같은 `~/.codex`를 쓰기 때문에 설정은 자동 공유한다. 2026-11-03 실측: 앱을 켜 새 Codex 작업(Strata 모델)에서 `search_tools(server="github")` 요청 프롬프트를 CUA로 전달(백그라운드 `set_value` + 백그라운드 클릭; Chromium 창은 백그라운드 키입력이 차단되고 이 클라이언트에는 전경 승인 창이 없음)했고, 모델이 github 서버 도구 5개(search_code 등 — 읽기 전용 toolset 구성과 일치)를 정확히 보고했다(작업 24초). 생성된 대화 한 건만 남고 파일 변경은 없었다.
- 모든 테스트에서 OpenCodex→Strata 응답 경로가 유지됨(에러·차단 없음).
- 기존 3기능 유지 확인(2026-11-03): `web_search`(SearXNG 라우터)는 Desktop Code에서 실제 검색 성공, CUA는 도구 검색 회귀 통과, REA는 207개 도구 연결에 `open_binary` 실분석 성공. `binary_overview`은 최초 provider 미설치(진단 아래)였고 Ghidra 설치 후 git.exe 대상 완전 개요 반환으로 실측 통과.
- REA 분석 엔진 설치(2026-11-03, 사용자 승인): Ghidra 12.1.4(진단이 검증 버전으로 지정한 12.1.x 최신) + Temurin JDK 21.0.13+9를 포터블 형태로 `C:\Users\luiny\Tools`에 배치, 사용자 환경변수로 `GHIDRA_INSTALL_DIR`·`JAVA_HOME`·`%JAVA_HOME%\bin`(PATH 선행) 설정. `rea doctor`의 ghidra 계열 9항목 healthy 전환, 허브 자식 서버 경유 `binary_overview(git.exe)` 실분석 성공. 9MB급 Go 바이너리는 기본 330초(`REA_GHIDRA_STARTUP_TIMEOUT_MS`)로는 첫 분석이 타임아웃되므로 큰 대상은 값을 올리거나 대상마다 다르다. **설치한 환경변수는 새 프로세스부터 적용**되므로, 설치 전에 시작된 클라이언트의 REA 세션은 재시작 전까지 여전히 provider 없음으로 본다.

## 사용 규칙 (요약)

- 기술 조사: `web_search`(SearXNG 로컬 우선) → 근거는 원문(공식 문서·GitHub) 확인. 라이브러리 API는 `context7`, 오픈소스 구현·커밋·릴리스는 `github`, 모델·데이터셋·논문은 `huggingface`, 논문은 `arxiv`·`openalex`(저자·기관·인용·분석은 openalex), 현재 프로젝트 구조는 `serena`(프로젝트 등록 후), 엔진은 `unity`/`unreal`(각 에디터 실행 중) 순서로 선택.
- 로컬·무료 우선: 추가 유료 키 필수 항목 없음. Context7 무료 한도(키 있으면 월 1,000호출), GitHub는 gh 토큰 스코프 내 읽기 전용. 429·403 시 재시도·쿨다운은 웹검색 라우터 기준을 따른다.
- 게임 엔진: 단순 조회·빌드·테스트는 Unity CLI(`unity status`/`command`/`build`/`test`) 우선, MCP(`unity mcp`)는 실행 중 에디터 조작용. CLI(`unity status`/`command` 등)는 현재 폴더(또는 `--project-path`) 기준으로 에디터를 찾고, MCP 서버는 실행 중인 에디터를 전역으로 붙는다(11-04 재확인). Unreal은 에디터에서 Auto Start Server 또는 `ModelContextProtocol.StartServer` 실행 후 사용(5.8 공식 플러그인, 실험 단계).

## 유지보수

- 서버 추가/삭제: `~/.claude/strata-mcp.json`의 `toolsetServers` 수정(이름은 소문자-하이픈, summary 필수, type은 stdio만). 검증: `C:\Users\luiny\Strata\.venv\Scripts\python.exe -I -c "import sys,pathlib;sys.path.insert(0,r'C:\Users\luiny\Strata-opencode-session-recovery');from tools import claude_mcp_config;print(sorted(claude_mcp_config.read(pathlib.Path.home()/'.claude/strata-mcp.json')['toolsetServers'])))"`. 설정기 재적용(load_claude_mcp_source)에서도 보존된다.
- 디스패처·설정기 검사 묶음: 위 "검사" 항목의 unittest 명령.
- Unity·Unreal·Serena는 상태 의존형이라 에디터/프로젝트 준비가 먼저다: Unity는 프로젝트에 Pipeline 패키지(`unity pipeline install`) 후 에디터 실행, Unreal은 플러그인(`Unreal MCP`+`All Toolsets`) 활성화 후 `ModelContextProtocol.StartServer`, Serena는 `serena project create <프로젝트> --ls <언어>`.
- OpenAlex: 서명 토큰은 `~/.mcp-auth`에 캐시되고 첫 연결 때 브라우저 서명 창이 열린다. 연결 초기화는 서명 보유 인스턴스가 콜백 포트 20400을 소유하므로, 잔류 mcp-remote가 있으면 새 인스턴스는 대기만 한다 — 초기화하려면 `~/.mcp-auth`의 openalex 항목과 잔류 프로세스를 정리 후 다시 연결한다. 무료 크레딧($1/일) 소진은 계정 페이지에서 확인한다.
- Unity 재측정: 테스트 프로젝트 `C:\Users\luiny\UnityProjects\mcp-hub-check`(6.6.7f1, Pipeline 설치됨)를 `unity open`으로 열고 프로젝트 폴더에서 `unity status`/`list`를 실행하면 된다(에디터 종료 후 재열기 시 패키지 인증 오류가 나면 `unity auth login` 후 Retry). 실측 뒤 에디터는 `unity close .`(프로젝트 폴더에서)로 정상 종료 확인.
- Unreal: 에디터 기동은 위 표 방법(커맨드 라인 플러그인·서버 플래그) 또는 에디터에서 플러그인 활성화 후 `ModelContextProtocol.StartServer`. 주의: C++ 소스가 있는 프로젝트는 5.8에서 첫 실행 시 소스 빌드가 필요하며(기존 내보내기 사본 PrototypeUE는 빌드 설정 충돌로 실패 — MCP와 무관), 블루프린트 전용 프로젝트는 그 없이 열린다.
- REA 분석 엔진(2026-11-03 진단; 명령: `node %LOCALAPPDATA%\npm-cache\_npx\<hash>\node_modules\rea-agents\scripts\rea.mjs doctor` — rea-agents@6.7.0은 npm 캐시 실행이라 `rea` CLI가 PATH에 없음): 진단 당시 Hopper·Ghidra·IDA·jadx·Kuna가 모두 미설정이어서(기존 상태; `open_binary`는 동작, `binary_overview` 등 심층 분석만 provider 오류) 이후 Ghidra 12.1.4 + JDK 21 설치로 해결했다(위 REA 엔진 설치 항목). doctor의 `registration:claude_code` config_drift는 on-demand 디스패처 모드가 정본인 환경에서 예상되는 항목.
- 남은 문제: ① Unity CLI는 beta.15가 최신이나 이번 작업 범위 밖이라 올리지 않았다.
- 지침 재적용 완료(2026-11-04): 사용자 승인 후 설정기 `setup` + `strata_client_settings.py --codex-only`로 생성 지침 두 파일(`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`)을 갱신 — 'CUA·REA 전용' 문장이 사라지고, 정본에 딸린 진행 중 지침 변경도 함께 반영됐다. 보호 로직이 멈출 때마다 현재 내용을 기준으로 선언하는 방식(기준 해시 갱신)을 사용했고 백업 영수증: `~\.claude\backups\strata-opencodex-20261103T183000225302Z`, `~\.codex\backups\strata-opencodex-20261103T183114064387Z`, 상태 두 개는 `Strata-data\config-backups\2026-11-04-mcp-dedup\`. 재적용 후 `--check`는 `configured: true`·`codex_guidance: true`. 반영은 새 클라이언트 세션부터(열린 세션은 시작 시점 지침 유지). 정본 `examples/claude/KOREAN_INSTRUCTIONS.md`의 커밋은 여전히 해당 진행 중 작업 몫이다.
- 병목 실측(2026-11-04, 이 PC·warm 캐시 기준, 프로브: `configured_servers`→`tools()` 경로의 최초 기동 시간): github 0.2초, context7 2.6초, huggingface 3.2초, openalex 3.7초, arxiv 4.3초, unity 0.9초(에디터 종료 → 0개), unreal 1.9초(에디터 종료 → 정상 실패), **serena 4~14초로 가장 큼**(uv 도구 실행 + 프로젝트 활성화). 이것은 세션당 1회 비용이며 이후 같은 세션의 검색·호출은 카탈로그 재사용으로 밀리초 수준. 웹 검색은 캐시 히트 0초, 신규 1.4~4.6초(SearXNG 엔진 간격 5초 보호 설계 포함). 직렬화: 서버 안은 순차 1건씩(Unity·Unreal은 에디터가 게임 스레드 직렬 실행이라 실손실 없음), 서버 다른 조합은 병렬(디스패처 동시 16건), 컨텍스트 스키마는 3개 고정. 결론: 상시 병목 없음 — 대기 순서는 ①serena 최초 기동(자주 쓰면 상주 옵션 검토 여지, 기본은 지금대로 지연 실행), ②에디터 미실행 중 unreal 재시도당 약 2초(설계대로 매번 새 시도), ③Context7 키 없음 저쿼터(정책상 유지).
- 병목 개선(2026-11-04, 사용자 승인): npx 해석을 쓰던 arxiv·openalex·unreal을 전역 설치(node 직접 실행, Context7·HF와 같은 방식)로 전환 — 최초 기동이 arxiv 4.3→1.2초, openalex 3.7→1.4초(호출·토큰 캐시 정상), unreal 실패 경로 1.9→0.7초. Serena의 13.7초는 재현되지 않는 일회성 이상치였고 연속 2회 3.9초로 측정되어 추가 조치 없음(지연 실행 유지 — 4초는 uv 도구 자체 실행 비용이며 상주로 바꾸지 않음).
- 웹 검색 경로 분해(2026-11-04): 라우터 자체 부담은 미미 — 로컬 문서 색인 조회 0.1ms, 캐시 네임스페이스 확인 0.3ms, 동일 질문 캐시 히트 0.000초(추가 작업 0), 미등록 API 키(Exa·Tavily)는 시도조차 하지 않음, 차단 감지 엔진은 세션 내 재시도 없음. 지연은 두 곳뿐: ① SearXNG 실제 검색 약 1.3초(공개 엔진들이 대부분 — 오늘도 brave 429·duckduckgo CAPTCHA 혼합 응답), ② 연속 신규 검색의 5초 대기(세션 간 요청 간격 — `CLAUDE_WEB_SEARCH_KO.md` 정본에 기록된 차단 보호 설계, 대기 중 취소 신호 확인). 따라서 추가 개선 없이 현행 유지.
- 컨텍스트 재사용 실측(2026-11-04, 게이트웨이 `/v1/messages`): 고정 접두사 3,185토큰 최초 처리 2.5초 → 동일 접두사 후속 요청은 캐시 재사용 3,163토큰·신규 입력 22토큰으로 0.2초, 접두사를 바꾸면 변경분만 재처리(0.5초). 대화 이어가기에서 고정 프롬프트·MCP 카탈로그·동일 검색·인증이 다시 계산되지 않음을 수치로 확인 — 재계산이 일어나는 유일한 시점은 새 세션 첫 요청(아직 캐시 없음)이다.
- 지역 문서 색인 가동(2026-11-04): 설정만 있고 한 번도 빌드되지 않던 공식 문서 색인을 첫 생성 — 7/7 소스 165쪽. 도중 두 가지 보완: ① 한 사이트 전송 끊김(IncompleteRead)이 전체 갱신을 중단하는 결함 수정(커밋 `2a3b30a4`), ② unity 소스는 이전 도메인(docs.unity3d.com)이 302로 옮겨 `docs.unity.com` 기준으로 교체. 이후 `category=it`이나 도메인 지정 검색은 외부 요청 0건·8ms로 답함(라우터 실측). 색인은 소스당 상한 안에서 저장된 스냅샷이라 최신성이 필요한 질문은 지금까지처럼 외부 검색이 답한다(설계). 갱신: `python tools/claude_mcp/local_docs_index.py refresh --all --max-pages 30`.
- 짧은 질문 응답 지연(2026-11-04, "내일 나주 날씨" 사례 문의): OpenCodex 요청 로그 기준 첫 청크는 0.39~0.44초로 빠른데 전체 4~27초는 생성 시간이었다. 모든 요청의 `requestedEffort=max`(Claude `settings.effortLevel=max`, Codex `model_reasoning_effort="max"`)여서 짧은 질문도 긴 사고 토큰을 만들고, Code 계열은 도구 루프가 여러 요청으로 이어져 체감 지연이 누적된다. 검색이 끼면 +1.3초(검색)·최대 5초(간격)가 더해지지만 부차적. 새 세션 첫 질문은 약 3만 토큰 고정 프롬프트 프리필이 추가된다(기존 실측). 개선은 effort 기본값 조정(세션별 상향 가능)이 유일 — 사용자 선택.
- 지침·설정 감사(2026-11-04): MCP 관련 지침 중 낡은 곳은 생성 지침 두 파일(`~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md`)의 'search_tools·call_tool은 CUA·REA 전용' 문장뿐 — 정본(`examples/claude/KOREAN_INSTRUCTIONS.md`)은 이미 고쳐져 있고 생성물이라 설정기 재적용 시점에 함께 갱신된다(11-04 사용자 승인 후 재적용 완료 — 아래 항목 참조). 그 외 불필요 항목 없음: `settings.json`의 MCP 허용 규칙은 설계 그대로(`search_tools`+유지보수 읽기 4종, `call_tool` 미허용), MCP 인증은 사용자/시스템 환경변수에 흩어짐 없이 제 자리(gh 키링·토큰 파일·`strata-mcp.json` env·클라이언트 등록 env)이고 `SEARXNG_URL`도 등록 env에만 존재, `config.toml`의 `cua_repl`(비활성)은 Codex 앱 내장 computer-use 이중 실행 차단으로 유효한 설정.
- 지침 내용 중복·길이 점검(2026-11-04): 생성 지침 내부의 실제 중복 4곳을 정리 — 언어 절 마지막 불릿의 "입력 언어·영문 로그…언어 변경 요청으로 해석하지 않는다" 문장(같은 절 앞 불릿에 이미 존재), 웹검색 불릿의 "도구 인자 오류는 반환된 스키마에 맞게 수정하며"(항상 함께 로드되는 agent-tools MCP 지침과 동일), 생성 지침의 MCP isError·전송 성공·timeout 2회 기술과 "0개 실행·과거 로그·다른 빌드의 통과" 2회 기술, 예정·진행 상태 설명 2회. 제거 위치는 정본 쪽(`examples/claude/KOREAN_INSTRUCTIONS.md`의 언어 절 축소·web_search 절 1절, `STRATA_SESSION_RECOVERY_KO.md`의 검증·MCP 불릿, `tools/claude_code_guidance.py`의 `CLIENT_EXECUTION`)으로 하고 각 규칙은 한 곳에 하나씩 남겼다(MCP isError·0개 실행은 Codex 생성 지침에도 유일한 실림인 `CLIENT_EXECUTION`이 유지). 의도된 중복으로 유지: SessionStart `language_reminder`와 `COMPACT_RESUME`(`docs/AUTHORING_LANGUAGE_20261025_KO.md`에 절차 기록), wrap_up·계획 항목(CLI에서도 사용), `tools/test_claude_code_guidance.py`가 계약으로 고정한 문장들 — 언어 절이 가장 길지만 나머지는 개별 교정 사례별 의미라 추가 축소는 하지 않았다. 재적용: `setup` 변경 2(`~\.claude\backups\strata-opencodex-20261103T184421892793Z`), `strata_client_settings.py --codex-only` 변경 2(`~\.codex\backups\strata-opencodex-20261103T184427964497Z`), `--check` `configured: true`·`codex_guidance: true`, 지침 검사 35개 통과, 생성 지침 28,896→28,636자. 반영은 새 클라이언트 세션부터.
- 메모리 누수 감사(2026-11-04, 전부 정상): 부하 실측 — 디스패처(PID 기준, 가동 11시간·수백 호출 경과 시점) 작업집합 35.5→35.8MB, 핸들 +1(노이즈), 스레드는 반복 호출 동안 9개로 고정(자식 수와 같은 리더 스레드만 존재). 12회 호출 중 외부 요청은 2건뿐(중복 질의는 캐시·dedupe로 결합, `category=it`은 지역 색인)이고 자식 7개의 프로세스 메모리도 모두 1MB 미만 단위로 평평. 코드 경계: 자식 응답 큐는 최대 4건(가득 차면 누적 대신 연결 오류로 처리), 지연 요청 목록 16건 상한·완료 시 제거, 워커 스레드 목록은 매 요청 후 정리, 검색 캐시 128건 LRU+TTL(`search_cache.py`), 장부는 SQLite가 작업마다 커넥션 종료·`searxng_requests` 행은 조회 시 5초 초과분 자동 삭제·쿨다운 행도 읽을 때 만료 삭제, 문서 색인은 소스당 행 상한으로 `docs.sqlite3` 4.3MB·`usage.sqlite3` 36KB에서 정체. 부계 확인 결과 부모를 잃은 잔류 프로세스 0 — 단 클라이언트가 디스패처를 강제 종료하는 경우 npx 래퍼(cmd→node→node) 밑의 손자는 Windows에서 자동 정리되지 않으므로, npx→node 직접 전환(위 병목 개선)이 잔류 위험도 함께 줄인다(현재 떠 있는 arxiv·openalex 자식 두 쌍은 설정 변경 이전 세대의 합법적 후손).
- 메모리 감사 확대(2026-11-04, MCP 밖 전역, 전부 정상): 스트라타 엔진 76.6GB는 설계 상한 — 시작 로그의 가중치 55.43GiB + 대화 캐시 합산 상한 8GiB에 최대 2개 대화 보관(프로파일 `--conversation-cache-mib 8192 --conversation-cache-slots 2`) + 전문가 캐시(auto)의 합으로, 45초 두 시점에서 76,610MB 동일(증가 0). OpenCodex(bun) 193MB는 GC로 소폭 감소 중, serve.server 260MB·스레드 4·핸들 226 평평. 도커: SearXNG 18시간 가동에 재기동 0·OOM 없음, testnet2는 1.5GiB 제한에 549MiB(MCP 무관). 클라이언트 앱(Desktop·ChatGPT·Codex·브라우저 등)은 프로세스당 평범한 수준이고 시스템 여유 27GB. 메모리는 아니지만 디스크 증가형 관찰 항목: `~\.opencodex\usage.jsonl` 38MB(추기 기록), `.claude\projects` 전사본 339MB, 반면 supervisor `server.log.1`은 8MB 회전 존재. 2026-11-04 현재 미가동이라 점유 없음: Unity·Unreal 에디터, Ghidra.
- Cowork 웹검색·웹 도구 연결(2026-11-04): 서드파티 프로필의 Cowork·Chat에서 웹검색을 붙이는 경로는 데스크톱 내장 `websearch` 서버(관리형, 커스텀 URL은 POST `{q}`→`results[title,url,snippet]` https 계약, 15초·10개 제한)다. 먼저 그 계약용 변환기(search-gateway 컨테이너, localhost 자체 서명 TLS+사용자 루트 CA, 127.0.0.1:8890)를 만들어 연결했으나, 이후 같은 디스패처를 관리형 stdio 등록(`Strata tools`, `transport: "stdio"`+`command/args/env`)으로 전환 — Cowork도 `search_tools` 경유 toolset(github·arxiv·openalex 등)까지 쓰게 됐다. 전환 후 브리지·인증서·CA는 폐기했고(컨테이너 Removed, 사용자 인증 저장소에서 CA 삭제), 전환 전후 프로필 백업은 `AppData\Local\Claude-3p\configLibrary\backups-before-agent\`다. 본문 읽기 거부는 공식 web-tools 문서대로 `coworkEgressAllowedHosts` 미설정 시 전체 거부 때문이라 전체 허용으로 해결(관리형 항목의 로컬 stdio는 '로컬 MCP 서버 허용' 토글이 켜져 있어야 기동). 정리: toolset 추가·삭제는 정본 `~/.claude/strata-mcp.json` 하나로 Cowork·Code 모두에 재시작 후 반영되지만, 서버 실행 방식 변경은 등록 3곳(`~/.claude.json`, 데스크톱 프로필, Codex `config.toml`)을 각각 고쳐야 한다. 재시작 후 새 세션에서 `Strata tools` 서버 노출과 디스패처 규격 도구를 확인했고, Cowork 실사용 확인도 완료됐다.
- 중복 감사(2026-11-04, 전부 정상): 등록은 클라이언트별 1곳 — Claude 사용자 범위 `agent-tools`, Codex/ChatGPT 공유 `config.toml` 1건, Desktop 프로필 managed 0, 프로젝트 `.mcp.json`/`.vscode`/`.cursor` 없음, `doctor.mcp_delivery`의 `additional_user_servers`·`duplicate_direct_servers` 모두 빈 목록. 유휴 시 디스패처는 논리 1개(같은 시각 부모·자식 python 한 쌍은 venv 리다이렉터→본 인터프리터로, 중복 실행이 아니다), 도구 서버 자식(CUA·REA·toolset 8종)은 상주 0개 — `search_tools`로 선택된 쪽만 뜨고 세션이 끝나면 종료된다. 클라이언트 컨텍스트에 노출되는 스키마는 항상 `search_tools`·`call_tool`·`web_search` 3개로, 서버가 늘어도 늘지 않는다.
- 해결 기록(2026-11-04): 앱 세션의 search→call 가드 리셋은 원인 특정 완료 — Desktop 프로필 `configLibrary\57dfacd4-….json`의 `managedMcpServers."Strata tools (local)"`과 사용자 설정 `~/.claude.json`의 `agent-tools`가 같은 디스패처의 중복 등록이라, 앱 재시작 후 두 등록 표면 사이에서 검색 상태와 호출이 같은 연결로 이어지지 못했다(같은 도구 이름의 서버가 두 개면 검색 가드가 어긋날 수 있으므로 등록은 하나만 유지해야 함). 정리는 11-04에 프로필 측 managed 항목 제거로 완료 — 터미널 Claude CLI가 쓰는 사용자 설정 `agent-tools`만 남겼다. 단일 등록인 Codex CLI·직접 프로브는 계속 정상이었고, REA 엔진 경로는 `strata-mcp.json`의 `mcpServers.rea.env`(GHIDRA_INSTALL_DIR·JAVA_HOME)에 고정해 어떤 재시작 환경에도 의존하지 않는다. 정리 후 재시작한 앱 세션에서 최종 재확인(2026-11-04): 서버가 `agent-tools` 하나로 접속되고 search→`open_binary`→`binary_overview` 체인이 통과했다(git.exe, 13세그먼트·함수 182·문자열 237, `upstream_analysis_profile.provider=ghidra 12.1.4`, 이후 `close_binary`로 세션 정리). 백업: `Strata-data\config-backups\2026-11-04-mcp-dedup\`.
- 등록 표면 재확인(2026-11-21): 위 11-04 감사와 지금은 데스크톱 쪽이 다르다. 적용된 데스크톱 프로필 `AppData\Local\Claude-3p\configLibrary\57dfacd4-….json`에 managed 항목 `Strata tools`(stdio·같은 `lazy_dispatcher.py`·`SEARXNG_URL`)가 살아 있고 그 세션의 도구 접두사는 `mcp__Strata_tools__*`다. 터미널 CLI는 `~/.claude.json`의 `agent-tools`, 코덱스 CLI·챗지피티 데스크톱은 `~/.codex/config.toml`의 `[mcp_servers."agent-tools"]`로 같은 디스패처를 가리킨다. 클라이언트당 등록은 하나씩이고 `doctor.mcp_delivery`의 `additional_user_servers`·`duplicate_direct_servers`는 빈 목록이었으며(11-21 확인), 데스크톱이 11-21 21:49 저장한 도구 스키마 목록도 `search_tools`·`call_tool`·`web_search` 3개였다. 다만 `~/.claude/settings.json`의 MCP 허용 규칙은 데스크톱 별칭만 들고 있어 코덱스 설정기가 CLI 서버명 규칙(`mcp__agent-tools__search_tools`)을 추가하기 전까지 `doctor`의 `managed_mcp_permission_configuration`이 false였다(11-21 재적용 후 true).

