@echo off
rem Switch the local Strata server to Qwen4 Q8 one-card (port 28340) and re-project
rem the gateway + client settings. Stops the Qwen3.8 server first if it is running.
rem Open conversations keep their startup model - use a NEW chat session afterwards.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen4
pause