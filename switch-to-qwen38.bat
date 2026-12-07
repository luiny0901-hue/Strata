@echo off
rem Switch the local Strata server to Qwen3.8 Flash-Next Q4_K_XL uncensored ON 1M
rem (port 8080) and re-project the gateway + client settings. Stops the Qwen4 server
rem first if it is running. For another variant (OFF / 262K / 2GPU) pass -Q38Bat to
rem switch-model.ps1 directly.
rem Open conversations keep their startup model - use a NEW chat session afterwards.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen38
pause