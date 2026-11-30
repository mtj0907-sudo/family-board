# 한 번만 실행합니다. PowerShell 에서: .\scripts\setup-windows.ps1
param([string]$Config = "")
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..").Path
if ($Config -eq "") { $Config = Join-Path $root "config.local.toml" }
if (-not (Test-Path $Config)) { throw "설정 파일이 없습니다: $Config (config.example.toml 을 복사해 config.local.toml 로 만드세요)" }

python -m venv "$root\.venv"
& "$root\.venv\Scripts\pip.exe" install -e "$root"
& "$root\.venv\Scripts\python.exe" -m playwright install chromium

$python = "$root\.venv\Scripts\python.exe"
$action = New-ScheduledTaskAction -Execute $python -Argument "-m blogpub run --config `"$Config`"" -WorkingDirectory $root
# 평일 오전 10시(PC 현지 시간 = KST). 주말에는 등록하지 않습니다.
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At 10:00AM
# 절전에서 깨워 실행, 놓친 경우(PC가 꺼져 있었던 경우) 켜지면 실행
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
# 브라우저 창을 띄우므로 로그인된 상태(화면 잠금은 괜찮음)에서만 실행합니다.
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
Register-ScheduledTask -TaskName "BlogPublisher" -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force
Write-Host "등록 완료. 작업 스케줄러에서 'BlogPublisher' 를 우클릭 > 실행 으로 먼저 시험해 보세요."
