# switch-model.ps1 — 서버를 켜고 끄는 일은 사용자가 수동으로 하고, 이 스크립트는
# "지금 떠 있는 모델 서버"를 감지해 게이트웨이 공급자 baseUrl/defaultModel과 Claude/Codex
# 클라이언트 설정을 그 서버 기준으로 재투영한다. 프로세스 정지·기동은 하지 않는다.
#
# 사용법:
#   switch-model.ps1                     # 떠 있는 서버 자동 감지 (28340=Qwen4, 8080=Qwen3.8)
#   switch-model.ps1 -Target qwen4       # Qwen4가 떠 있어야 하며 아니면 안내 후 종료
#   switch-model.ps1 -Target qwen38
#
# 주의: 이 PC의 Claude/Codex 클라이언트는 모두 게이트웨이(10100)를 거쳐 이 서버로 오므로,
#       재투영 직후 새 응답부터 새 서버로 간다. 이미 열린 대화는 시작 시점 모델을 유지하고
#       새 대화 세션부터 새 서버를 쓴다.
param(
    [ValidateSet('auto', 'qwen4', 'qwen38')]
    [string]$Target = 'auto',
    [switch]$WaitForReady,
    [ValidateRange(1, 3600)]
    [int]$WaitTimeoutSeconds = 1800
)
$ErrorActionPreference = 'Stop'
$repo = 'C:\Users\luiny\Strata-opencode-session-recovery'
$keyFile = Join-Path $env:USERPROFILE '.config\strata\STRATA_API_KEY'

# -WaitForReady로 백그라운드(유휴 감지) 실행될 때 출력 창이 없어 실패 원인을 알 수 없으므로
# 실행 기록을 %LOCALAPPDATA%\Strata\launch\switch-model.log에 남긴다. 수동 실행은 기록하지 않는다.
if ($WaitForReady) {
    $swLog = Join-Path $env:LOCALAPPDATA 'Strata\launch\switch-model.log'
    # Add-Content는 파일이 없을 때 ASCII로 만들어 한글이 깨진다. 항상 UTF-8로 직접 Append한다.
    function Add-SwLog([string]$text) {
        [IO.File]::AppendAllText($swLog, ("{0} {1}`r`n" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $text), [Text.UTF8Encoding]::new($false))
    }
    $swPrev = Get-Command Write-Host
    function Write-Host {
        param([Parameter(ValueFromRemainingArguments = $true)][object[]]$Object)
        $text = ($Object | ForEach-Object { [string]$_ }) -join ' '
        Add-SwLog $text
        & $swPrev @Object
    }
    Add-SwLog ("--- run: target={0} wait={1}s ---" -f $Target, $WaitTimeoutSeconds)
}

# 스크립트 스코프의 trap만 본문에서 난 예외를 잡는다(if 블록 안의 trap은 그 블록 안에서만 유효).
trap {
    if ($WaitForReady) { Add-SwLog ('ERROR: ' + $_.Exception.Message) }
    break
}

# 서버 정의: 포트 / 기대 모델 ID / 사용 측 BAT(안내용)
$known = @(
    [pscustomobject]@{ Name = 'qwen4';  Port = 28340; Model = 'qwen4-35b-a3b-ud-q8_k_xl';              Bat = 'run-qwen4-ud-q8_k_xl-1gpu.bat' },
    [pscustomobject]@{ Name = 'qwen38'; Port = 8080;  Model = 'qwen3.8-flash-next-unsloth-ud-q4_k_xl'; Bat = 'run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-on-1m.bat 외 7종' }
)
function Get-Key { (Get-Content $keyFile -Raw).Trim() }
function Probe-Server([int]$Port) {
    try {
        $m = Invoke-RestMethod "http://127.0.0.1:$Port/v1/models" -Headers @{ Authorization = 'Bearer ' + (Get-Key) } -TimeoutSec 5
        return @($m.data.id)
    } catch { return @() }
}

$running = @()
foreach ($k in $known) {
    $ids = Probe-Server $k.Port
    if ($ids -contains $k.Model) { $running += $k }
    elseif ($ids.Count -gt 0) { Write-Host "참고: 포트 $($k.Port)에서 다른 모델이 응답합니다: $($ids -join ', ')" }
}

if ($Target -ne 'auto') {
    $pick = $known | Where-Object { $_.Name -eq $Target }
    if ($WaitForReady) {
        $deadline = (Get-Date).AddSeconds($WaitTimeoutSeconds)
        Write-Host "$($pick.Name) 서버가 준비될 때까지 최대 $WaitTimeoutSeconds 초 기다립니다."
        while ((Get-Date) -lt $deadline) {
            $ids = Probe-Server $pick.Port
            if ($ids -contains $pick.Model) { $running = @($pick); break }
            Start-Sleep -Seconds 5
        }
        if (-not ($running.Name -contains $pick.Name)) {
            Write-Host "${Target} 서버가 ${WaitTimeoutSeconds}초 안에 준비되지 않았습니다(포트 $($pick.Port)). 재투영하지 않았습니다."
            exit 1
        }
    }
} else {
    if ($running.Count -eq 0) {
        Write-Host '떠 있는 모델 서버가 없습니다(28340·8080 모두 응답 없음).'
        Write-Host '사용할 서버 BAT을 먼저 수동으로 실행하고(READY까지 대기) 이 스크립트를 다시 실행하세요.'
        exit 1
    }
    if ($running.Count -gt 1) {
        Write-Host "서버 2개가 동시에 응답합니다: $(($running.Name) -join ', ') — 하나만 떠 있어야 합니다. -Target qwen4 또는 -Target qwen38로 명시하세요."
        exit 1
    }
    $pick = $running[0]
}
if (-not ($running.Name -contains $pick.Name)) {
    Write-Host "$($pick.Name) 서버가 준비되지 않았습니다(포트 $($pick.Port))."
    Write-Host "먼저 $($pick.Bat) 을(를) 수동으로 실행하고 READY를 기다린 뒤 다시 실행하세요."
    exit 1
}

Write-Host "감지된 서버: $($pick.Name) (포트 $($pick.Port), 모델 $($pick.Model))"
Write-Host '클라이언트 재투영: strata_client_settings --sync-runtime'
# 동기화 실행 파일: supervisor와 같은 .venv python을 우선하고, 없으면 py 런처로 후퇴한다.
$pyExe = 'C:\Users\luiny\Strata\.venv\Scripts\python.exe'
if (-not (Test-Path $pyExe)) { $pyExe = 'py' }
Push-Location $repo
try {
    & $pyExe -B -X utf8 -m tools.strata_client_settings --sync-runtime --server-url "http://127.0.0.1:$($pick.Port)" --api-key-file $keyFile --expected-model $pick.Model
    if ($LASTEXITCODE -ne 0) { throw "sync-runtime 실패 (exit $LASTEXITCODE)" }
} finally { Pop-Location }

# 최종 확인: 게이트웨이 카탈로그에 목표 모델이 있는지
try {
    $g = Invoke-RestMethod 'http://127.0.0.1:10100/v1/models' -TimeoutSec 20
    $ids = @($g.data.id)
    if ($ids -notcontains "strata/$($pick.Model)") { throw "게이트웨이 카탈로그에 strata/$($pick.Model) 이 없습니다: $($ids -join ', ')" }
    Write-Host "확인: 게이트웨이 카탈로그에 strata/$($pick.Model) 존재."
} catch {
    Write-Host "게이트웨이 확인 실패: $($_.Exception.Message)"
    Write-Host '재투영은 완료됐습니다. 잠시 후 클라이언트 모델 목록을 새로고침하세요.'
    exit 0
}

Write-Host ''
Write-Host "전환 완료: $($pick.Name) 기준 (포트 $($pick.Port))"
Write-Host '사용은 새 대화 세션부터입니다. 이미 열린 세션은 시작 시점 모델을 유지합니다.'
