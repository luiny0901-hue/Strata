@echo off
rem Qwen4-35B-A3B UD-Q8_K_XL - two-card executor (layer split across the two 3090 Ti cards,
rem nvidia-smi 0+1, port 28340). The split is pipeline parallelism, not tensor parallelism:
rem contiguous layer ranges per card, the higher-numbered card (1) also runs the output head
rem and the MTP draft layer. Rebuilt 2026-12-11 after the 2026-12-06 deletion; the 2026-12-11
rem two-card sweep (Q42GPUSWEEPRESULT.md) measured this build's levers: --pipeline-windows 2
rem is the NVIDIA opt-in decode lever, STRATA_ARENA_PIN_GIB works around the WDDM rule that
rem only 8 GiB of the expert arena is pinned on multi-GPU Windows runs.
rem Same trade-offs as the one-card executor: --tune quick, --set prefill=32768 (three-round
rem sweep 2026-12-11), --parallel 1, --set conversation-cache-mib=8192. Stop with run-stop-qwen4.bat.
rem 2026-12-11 confirmation round (Q42GPUCONFRESULT.md): this "B" combination beat the one-card
rem production on decode in every run (+9.7%, 197.6 vs 180.0 tok/s) at prefill parity (-0.8%).
rem   STRATA_ARENA_PIN_GIB=0  WDDM pins only 8 GiB of the expert arena on multi-GPU Windows runs;
rem                           pinning the whole arena is what recovers the prefill loss of a split.
rem   STRATA_SPLIT_MTP_BATCH=1  the last card fills the draft layer's prompt K/V in batches.
setlocal
set "STRATA_CMD=%LOCALAPPDATA%\Strata\terminal\current\bin\strata.cmd"
rem Both Qwen4 executors share port 28340 - only one runs at a time, and the
rem OpenCodex provider strata points at this port whichever card set is used.
set "PORT=28340"

netstat -ano | findstr "LISTENING" | findstr /C:":%PORT% " >nul
if not errorlevel 1 (
    echo A Qwen4 Q8 server is already listening on port %PORT%. Use run-stop-qwen4.bat first.
    pause
    exit /b 1
)

rem A bounded background waiter re-projects clients after the Qwen4 API is ready (same as 1gpu).
start "Qwen4 client sync" /min powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen4 -WaitForReady -WaitTimeoutSeconds 1800

rem conversation-cache-mib=24576 matches the one-card executor (2026-12-11): a near-1M conversation
rem snapshots at ~13 GiB and shares the budget with other parked chats (~8 GiB each), so the old
rem 8 GiB budget could not park it, costing the next turn a full re-prefill. See the one-card BAT
rem comment for the trade-off.
"%STRATA_CMD%" launch --model ud-q8_k_xl --family qwen4-35b-a3b --context 1m --tune quick --access local --port %PORT% --gpu 0,1 --parallel 1 --set prefill=32768 --set conversation-cache-mib=24576 --set STRATA_ARENA_PIN_GIB=0 --set STRATA_SPLIT_MTP_BATCH=1 --yes --no-tui
if errorlevel 1 (
    echo Start failed. Engine logs: %LOCALAPPDATA%\Strata\launch
    pause
    exit /b 1
)

echo Qwen4 Q8 two-card (layer split) is serving.
echo   OpenAI     http://127.0.0.1:%PORT%/v1
echo   Anthropic  http://127.0.0.1:%PORT%   (no /v1 at the end)
echo Stop with run-stop-qwen4.bat.
pause
