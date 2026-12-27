#Requires -Version 7.0
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [ValidateSet('.agents/skills', '.claude/skills', '.github/skills', '.cursor/skills', '.codex/skills')]
    [string]$SkillRoot = '.agents/skills',
    [switch]$InstallTools
)

$ErrorActionPreference = 'Stop'
if (-not $IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64' -or
    [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -ne 'X64') {
    throw '项目安装器当前支持 Windows x64 和 PowerShell 7。'
}
$destination = Get-Item -LiteralPath $ProjectPath -Force
if (-not ($destination -is [IO.DirectoryInfo]) -or -not $destination.Parent) {
    throw '请指定已有的项目目录，不要使用磁盘根目录。'
}
if (-not (Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue)) {
    if (-not $InstallTools) {
        throw '未找到 uv。可先安装 uv，或在用户同意 WinGet 安装系统工具后追加 -InstallTools。'
    }
    & winget.exe install --id astral-sh.uv --exact --source winget
    if ($LASTEXITCODE -ne 0) { throw "WinGet 安装 uv 失败 ($LASTEXITCODE)" }
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','Machine') +
                 ';' + [Environment]::GetEnvironmentVariable('Path','User')
}
$uvExe = (Get-Command uv.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
$installer = Join-Path $PSScriptRoot 'install_project.py'
$installArgs = @($installer, $destination.FullName, '--skills', $SkillRoot,
                 '--pwsh', (Join-Path $PSHOME 'pwsh.exe'))
if ($InstallTools) { $installArgs += '--install-tools' }
# Some agent shells omit this Windows variable. Python needs it for the lock's platform marker.
$machine = $env:PROCESSOR_ARCHITECTURE
try {
    if (-not $machine) { $env:PROCESSOR_ARCHITECTURE = 'AMD64' }
    & $uvExe run --isolated --no-project --no-config --managed-python --python 3.12 -- python -I -B -X utf8 @installArgs
    if ($LASTEXITCODE -ne 0) { throw "Jianji 安装未通过，退出码 $LASTEXITCODE。请查看上方具体错误。" }
} finally {
    $env:PROCESSOR_ARCHITECTURE = $machine
}
if ($InstallTools -and (-not (Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue) -or
                        -not (Get-Command ffprobe.exe -CommandType Application -ErrorAction SilentlyContinue))) {
    $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','Machine') +
                 ';' + [Environment]::GetEnvironmentVariable('Path','User')
}
