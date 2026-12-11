@echo off
rem Stops the Qwen4 server started by run-qwen4-ud-q4_k_xl-1gpu.bat or -2gpu.bat (new Strata stack).
setlocal
"%LOCALAPPDATA%\Strata\terminal\current\bin\strata.cmd" launch --stop
pause
