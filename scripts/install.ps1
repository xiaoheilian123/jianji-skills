[CmdletBinding()]
param([switch]$Vision, [switch]$InstallTools)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
foreach ($file in 'pyproject.toml', 'uv.lock', '.python-version') {
    if (-not (Test-Path -LiteralPath (Join-Path $project $file) -PathType Leaf)) {
        throw "缺少 $file。请检查是否下载了完整的项目。"
    }
}

if ($InstallTools) {
    $tools = @()
    if (-not (Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue)) {
        $tools += 'astral-sh.uv'
    }
    $bin = Join-Path $project '.runtime/ffmpeg/bin'
    $inPath = (Get-Command ffmpeg.exe -CommandType Application -ErrorAction SilentlyContinue) -and
              (Get-Command ffprobe.exe -CommandType Application -ErrorAction SilentlyContinue)
    if (-not $inPath -and -not ((Test-Path -LiteralPath "$bin/ffmpeg.exe" -PathType Leaf) -and
                                (Test-Path -LiteralPath "$bin/ffprobe.exe" -PathType Leaf))) {
        $tools += 'Gyan.FFmpeg'
    }
    foreach ($id in $tools) {
        if (-not (Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue)) {
            throw '没有 WinGet，请按 README 中的链接手动安装缺少的工具。'
        }
        & winget.exe install --id $id --exact --source winget
        if ($LASTEXITCODE -ne 0) { throw "WinGet 安装 $id 失败，请查看输出。" }
    }
    if ($tools.Count) {
        $env:Path += ';' + [Environment]::GetEnvironmentVariable('Path','Machine') +
                     ';' + [Environment]::GetEnvironmentVariable('Path','User')
    }
}
$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue
if (-not $uv) {
    throw '请先安装 uv，重新打开 PowerShell 后再运行本脚本。安装说明见 https://docs.astral.sh/uv/getting-started/installation/'
}
$venv = Join-Path $project '.venv'
if (Test-Path -LiteralPath $venv) {
    $item = Get-Item -LiteralPath $venv -Force
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        -not (Test-Path -LiteralPath (Join-Path $venv 'pyvenv.cfg') -PathType Leaf)) {
        throw "无法确认 .venv 是本项目的独立虚拟环境，请在空目录重新解压。"
    }
}

# 仅同步解压目录里的 .venv。基础安装保留已装的扩展。
$previous = $env:UV_PROJECT_ENVIRONMENT
$machine = $env:PROCESSOR_ARCHITECTURE
try {
    if (-not $machine -and $IsWindows -and [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -eq 'X64' -and
        [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -eq 'X64') {
        $env:PROCESSOR_ARCHITECTURE = 'AMD64'
    }
    $env:UV_PROJECT_ENVIRONMENT = $venv
    $options = @('sync', '--project', $project, '--locked', '--inexact', '--managed-python', '--python', '3.12')
    if ($Vision) { $options += @('--extra', 'vision') }
    & $uv.Source @options
    if ($LASTEXITCODE -ne 0) { throw "uv 同步失败，退出码 $LASTEXITCODE。" }
} finally {
    $env:UV_PROJECT_ENVIRONMENT = $previous
    $env:PROCESSOR_ARCHITECTURE = $machine
}

& (Join-Path $PSScriptRoot 'check.ps1') -Vision:$Vision

& (Join-Path $venv 'Scripts/python.exe') -I -B -X utf8 (Join-Path $PSScriptRoot 'smoke_test.py')
if ($LASTEXITCODE) { throw '自动试剪失败，请检查上方输出。' }
