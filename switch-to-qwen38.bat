@echo off
rem Point the gateway + client settings at the Qwen3.8 Flash-Next Q4_K_XL server
rem (port 8080). The server itself is started and stopped manually - run one of
rem the run-unsloth-ud-q4_k_xl-nvfp4-fork-*.bat executors first and wait for READY,
rem then run this. This script only re-projects settings; it never starts or stops
rem servers. Use a NEW chat session afterwards.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0switch-model.ps1" -Target qwen38
pause