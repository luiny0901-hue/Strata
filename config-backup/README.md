# 설정 스냅샷 (2026-11-30, luiny PC 기준)

PC 초기화나 다른 PC에서 이 환경을 다시 붙일 때 쓰는 **참본 사본**입니다. 설정기가 이 폴더를 읽지 않으며, 복원 순서는 항상 ① 통합 설치기·설치기 실행(`INSTALL-STRATA-AGENT.bat`, `setup-claude-opencodex.bat`)으로 기본값을 만들고 ② 여기서 값과 대조해 채우는 것입니다. toolset 서버(github·context7 등)의 설치·등록 절차는 [docs/ENVIRONMENT_MCP_HUB_20261103_KO.md](../docs/ENVIRONMENT_MCP_HUB_20261103_KO.md)를 따릅니다.

| 파일 | 실제 위치 | 내용 |
| --- | --- | --- |
| `strata-mcp.json` | `~/.claude/strata-mcp.json` | MCP 정본. REA 관리 서버와 toolsetServers(agent-desktop 포함) 목록. **Hugging Face `DEFAULT_HF_TOKEN`은 자리표시로 대체** — 복원 후 `hf auth login`으로 받은 토큰을 넣습니다 |
| `claude-settings.json` | `~/.claude/settings.json` | 게이트웨이 env·모델·권한 규칙·SessionStart 훅. `ANTHROPIC_AUTH_TOKEN: opencodex-proxy`는 문서화된 공개 표식이라 그대로 두었습니다 |
| `codex-config.toml` | `~/.codex/config.toml` | Codex·ChatGPT Desktop 공통 설정. `strata-client-mcp` 블록이 agent-tools 연결 정본이며, pipe 경로·해시 등 앱이 다시 쓰는 값은 복사 시점 값입니다 |
| `desktop-restart.json` | `~/.config/strata/server-control/desktop-restart.json` | Desktop 재시작 복귀(선택 기능) 설정. 제어 API 키(`restart-control.key`)는 비밀이라 넣지 않았고 재설치 시 자동 생성됩니다 |

## 주의

- 경로·사용자명(`C:\Users\luiny`), 저장소 위치 두 개(`Strata`, `Strata-opencodex-session-recovery`)는 이 PC 기준입니다. 다른 머신에서는 실제 체크아웃 경로에 맞춰 고치거나 설정기 기본 생성을 우선합니다.
- OpenAI 로그인(`~/.codex/auth.json`), gh 인증, Strata 세이브·모델 파일은 이 스냅샷에 포함하지 않습니다(비밀 또는 대용량 자산).
- 새로 고칠 때: 위 네 파일을 복사한 뒤 `strata-mcp.json`의 `DEFAULT_HF_TOKEN` 값만 자리표시로 바꾸면 됩니다. 예:
  `Copy-Item "$HOME\.claude\strata-mcp.json" ..\config-backup\strata-mcp.json` 후 토큰 값 치환.
