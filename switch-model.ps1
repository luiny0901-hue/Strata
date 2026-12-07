# switch-model.ps1 — 로컬 Strata 서버를 Qwen4 Q8(28340) <-> Qwen3.8 Q4_K_XL(8080)로 전환하고
# 게이트웨이·클라이언트 설정을 한 번에 재투영한다.
#
# 순서: 현재 서버 감지 -> 유휴 확인(바쁘면 확인 프롬프트) -> 현재 서버 정지 ->
#       목표 BAT 실행(별도 창) -> READY 대기 -> strata_client_settings --sync-runtime ->
#       게이트웨이 카탈로그 확인.
#
# 주의: 이 PC의 Claude/Codex 클라이언트는 모두 게이트웨이(10100)를 거쳐 이 서버로 오므로,
#       전환 창(수 분) 동안 진행 중이던 대화가 끊길 수 있다. 다른 대화가 작업 중이면
#       유휴 확인 프롬프트에서 멈추니 그때까지 기다렸다가 진행할 것.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('qwen4', 'qwen38')]
    [string]$Target,
    # Qwen3.8 변형 BAT(8종 중 기본값은 uncensored ON 1M). 예: -Q38Bat 'run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-off-1m.bat'
    [string]$Q38Bat = 'run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-on-1m.bat',
    [int]$ReadyTimeoutMin = 15
)
$ErrorActionPreference = 'Stop'
$root = 'C:\Users\luiny\Strata'
$repo = 'C:\Users\luiny\Strata-opencode-session-recovery'
$keyFile = Join-Path $env:USERPROFILE '.config\strata\STRATA_API_KEY'
$strataCmd = Join-Path $env:LOCALAPPDATA 'Strata\terminal\current\bin\strata.cmd'

if ($Target -eq 'qwen4') {
    $port = 28340
    $model = 'qwen4-35b-a3b-ud-q8_k_xl'
    $bat = Join-Path $root 'run-qwen4-ud-q8_k_xl-1gpu.bat'
    $how = 'strata'   # 새 스택은 strata launch --stop이 소유자
} else {
    $port = 8080
    $model = 'qwen3.8-flash-next-unsloth-ud-q4_k_xl'
    $bat = Join-Path $root $Q38Bat
}
$otherPort = if ($Target -eq 'qwen4') { 8080 } else { 28340 }

function Get-ListenerPid([int]$P) {
    Get-NetTCPConnection -State Listen -LocalPort $P -ErrorAction SilentlyContinue |
        Select-Object -ExpandProperty OwningProcess -Unique
}
function Get-Key { (Get-Content $keyFile -Raw).Trim() }
function Test-ServerBusy([int]$P) {
    try {
        $s = Invoke-RestMethod "http://127.0.0.1:$P/slots" -Headers @{ Authorization = 'Bearer ' + (Get-Key) } -TimeoutSec 5
        return [bool](@($s) | Where-Object { $_.is_processing })
    } catch { return $false }   # 서버가 응답하지 않으면 작업 중이 아닌 것으로 간주
}
function Wait-PortFree([int]$P) {
    $dl = (Get-Date).AddSeconds(150)
    while ((Get-Date) -lt $dl) {
        if (-not (Get-ListenerPid $P)) { return }
        Start-Sleep -Seconds 3
    }
    foreach ($p in (Get-ListenerPid $P)) { taskkill /PID $p /T /F 2>$null | Out-Null }
    Start-Sleep -Seconds 5
    if (Get-ListenerPid $P) { throw "포트 $P가 정지 후에도 열려 있습니다." }
}

Write-Host "목표: $Target (포트 $port, 모델 $model)"
if (-not (Test-Path $bat)) { throw "BAT을 찾을 수 없습니다: $bat" }

$current = @()
foreach ($p in 28340, 8080) { if (Get-ListenerPid $p) { $current += $p } }
if ($current.Count -eq 0) { Write-Host '현재 떠 있는 서버 없음.' }
elseif ($current -eq @($port)) { Write-Host '목표 서버가 이미 실행 중 — 정지/기동을 건너뛰고 재투영만 진행합니다.' }

if ($current.Count -gt 0 -and -not ($current -eq @($port))) {
    # 유휴 확인: 진행 중 요청이 있으면 확인을 받는다
    foreach ($p in $current) {
        if (Test-ServerBusy $p) {
            Write-Host "경고: 포트 $p 에서 요청이 진행 중입니다."
            $ans = Read-Host '진행 중 요청을 끊고 전환할까요? (y/N)'
            if ($ans -notmatch '^[yY]') { Write-Host '취소했습니다.'; exit 0 }
        }
    }
    foreach ($p in $current) {
        if ($p -eq $port) { continue }
        if ($p -eq 28340) {
            Write-Host 'Qwen4 정지: strata launch --stop'
            & $strataCmd launch --stop
        } else {
            Write-Host "Qwen3.8 정지: 포트 $p 프로세스 종료"
            foreach ($pid2 in (Get-ListenerPid $p)) { taskkill /PID $pid2 /T /F 2>$null | Out-Null }
        }
        Wait-PortFree $p
        Write-Host "포트 $p 해제 확인."
    }
}

# 목표 기동 (BAT은 자체 포트 가드 포함, 별도 창)
if (-not (Get-ListenerPid $port)) {
    Write-Host "기동: $bat"
    Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', "`"$bat`"" -WorkingDirectory $root
    Write-Host "READY 대기 중(최대 $ReadyTimeoutMin 분)..."
    $dl = (Get-Date).AddMinutes($ReadyTimeoutMin)
    $ready = $false
    while ((Get-Date) -lt $dl) {
        Start-Sleep -Seconds 10
        try {
            $m = Invoke-RestMethod "http://127.0.0.1:$port/v1/models" -Headers @{ Authorization = 'Bearer ' + (Get-Key) } -TimeoutSec 10
            if (@($m.data).id -contains $model) { $ready = $true; break }
        } catch { }
    }
    if (-not $ready) { throw "서버가 $ReadyTimeoutMin 분 안에 READY하지 않았습니다. 기동 창과 %LOCALAPPDATA%\Strata\launch 로그를 확인하세요." }
    Write-Host "READY: $model (포트 $port)"
}

# 클라이언트 재투영 (게이트웨이 공급자 baseUrl/defaultModel + Claude settings + Desktop wire)
Write-Host '클라이언트 재투영: strata_client_settings --sync-runtime'
Push-Location $repo
try {
    & py -B -X utf8 -m tools.strata_client_settings --sync-runtime --server-url "http://127.0.0.1:$port" --api-key-file $keyFile --expected-model $model
    if ($LASTEXITCODE -ne 0) { throw "sync-runtime 실패 (exit $LASTEXITCODE)" }
} finally { Pop-Location }

# 최종 확인: 게이트웨이 카탈로그에 목표 모델이 있는지
try {
    $g = Invoke-RestMethod 'http://127.0.0.1:10100/v1/models' -TimeoutSec 20
    $ids = @($g.data.id)
    if ($ids -notcontains "strata/$model") { throw "게이트웨이 카탈로그에 strata/$model 이 없습니다: $($ids -join ', ')" }
    Write-Host "확인: 게이트웨이 카탈로그에 strata/$model 존재."
} catch {
    Write-Host "게이트웨이 확인 실패: $($_.Exception.Message)"
    Write-Host '서버와 재투영은 완료됐습니다. 게이트웨이 재시작 없이 잠시 후 클라이언트 모델 목록을 새로고침하세요.'
    exit 0
}

Write-Host ''
Write-Host "전환 완료: $Target (포트 $port)"
Write-Host '사용은 새 대화 세션부터입니다. 이미 열린 세션은 시작 시점 모델을 유지합니다.'
