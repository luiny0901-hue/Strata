@echo off
rem Qwen4-35B-A3B UD-Q8_K_XL - one-card executor (compute-only card fc1bef3e = --gpu 1, port 28340).
rem The Q8 file set is about 62 GB: it does not fit one 24 GB card, so the engine streams the
rem experts (quality-first path, decode slower than Q4). First start downloads the model (~30 min).
rem Context is 1M by default (verified on one card, VRAM ~96 percent full, and expert streaming makes
rem prefill slower than Q4). Lower it (32k / 128k) for headroom or a Q4-style prefill rate. Stop with run-stop-qwen4.bat.
setlocal
set "STRATA_CMD=%LOCALAPPDATA%\Strata\terminal\current\bin\strata.cmd"
rem All four Qwen4 executors share port 28340 - only one runs at a time, and the
rem OpenCodex provider strata-qwen4 points at this port.
rem --tune quick measured +24 percent decode over skip (Q4 build A/B, 2026-12-06).
rem --set prefill=32768: bigger prompt chunks roughly doubled the 48k-prompt prefill on the streamed Q8
rem (3,271 to 6,810 tok/s, sweep 2026-12-06), and the 2026-12-11 three-round tuning sweep confirmed
rem another reproducible +2~3 percent prefill at 32768 with no decode cost (adoption bar +2 percent,
rem every combination run above every baseline run in the alternating confirmation round).
rem --parallel 1: one slot. The engine warned that 3 slots leave under 8 GiB free and may end it;
rem 1 slot saves about 20.6 GiB of pinned KV (10.31 GiB per slot). Trade-off: switching to another
rem chat re-prefills it instead of restoring a parked slot in ~85 ms. User choice, 2026-12-06.
rem --set conversation-cache-mib=24576: raised from the 8 GiB RAM-saving choice (2026-12-06) on
rem 2026-12-11 after the near-1M depth probe: a 1M-token conversation snapshots at ~13 GiB, which
rem the 8 GiB budget could not park ("skip parking"), so any interleaved request cost the next
rem turn a full ~280 s re-prefill. 16 GiB proved insufficient in measurement - the budget is shared
rem across parked conversations and a working chat parks ~8 GiB beside it (13+8=21), so 24 GiB is
rem the measured-fit value (trade-off: parked large chats hold system RAM; the expert arena is
rem untouched). User chose the raise, 2026-12-11; value confirmed by the follow-up depth probe.
set "PORT=28340"

netstat -ano | findstr "LISTENING" | findstr /C:":%PORT% " >nul
if not errorlevel 1 (
    echo A Qwen4 Q8 server is already listening on port %PORT%. Use run-stop-qwen4.bat first.
    pause
    exit /b 1
)

rem A bounded background waiter re-projects clients after the Qwen4 API is ready.
rem It only updates settings; it never starts, stops, or switches a model server.
start "Qwen4 client sync" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen4 -WaitForReady -WaitTimeoutSeconds 1800

"%STRATA_CMD%" launch --model ud-q8_k_xl --family qwen4-35b-a3b --context 1m --tune quick --access local --port %PORT% --gpu 1 --parallel 1 --set prefill=32768 --set conversation-cache-mib=24576 --yes --no-tui
if errorlevel 1 (
    echo Start failed. Engine logs: %LOCALAPPDATA%\Strata\launch
    pause
    exit /b 1
)

echo Qwen4 Q8 one-card is serving.
echo   OpenAI     http://127.0.0.1:%PORT%/v1
echo   Anthropic  http://127.0.0.1:%PORT%   (no /v1 at the end)
echo Stop with run-stop-qwen4.bat.
pause
