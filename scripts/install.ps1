[CmdletBinding()]
param(
    [switch]$Vision, [switch]$InstallTools,
    [string]$ProjectPath, [string]$SkillRoot = '.agents/skills'
)

$ErrorActionPreference = 'Stop'
$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $uv -and $InstallTools) {
    & winget.exe install --id astral-sh.uv --exact --source winget
    if ($LASTEXITCODE -ne 0) { throw "WinGet 安装 uv 失败 ($LASTEXITCODE)" }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','Machine') +
                 ';' + [Environment]::GetEnvironmentVariable('Path','User')
    $uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
}
if (-not $uv) {
    throw '请先安装 uv，重新打开终端。安装说明见 https://docs.astral.sh/uv/getting-started/installation/'
}
$installArgs = @((Join-Path $PSScriptRoot 'install.py'))
if ($ProjectPath) { $installArgs += @('--project', $ProjectPath, '--skills', $SkillRoot) }
if ($Vision) { $installArgs += '--vision' }
& $uv.Source run --isolated --no-project --no-config --managed-python --python 3.12 -- python -I -B -X utf8 @installArgs
if ($LASTEXITCODE -ne 0) { throw "Jianji 安装未通过，退出码 $LASTEXITCODE。请查看上方具体错误。" }
