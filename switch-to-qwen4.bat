@echo off
rem Point the gateway + client settings at the Qwen4 Q8 server (port 28340).
rem The server itself is started and stopped manually - run
rem run-qwen4-ud-q8_k_xl-1gpu.bat first and wait for READY, then run this.
rem This script only re-projects settings; it never starts or stops servers.
rem Use a NEW chat session afterwards.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen4
pause