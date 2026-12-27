[CmdletBinding()]
param([switch]$Vision)

$ErrorActionPreference = 'Stop'
$python = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv/Scripts/python.exe'
if (-not (Test-Path -LiteralPath $python -PathType Leaf)) { throw '未找到项目的 .venv，请先运行安装。' }
$checkArgs = @((Join-Path $PSScriptRoot 'install.py'), '--check')
if ($Vision) { $checkArgs += '--vision' }
& $python -I -B -X utf8 @checkArgs
if ($LASTEXITCODE -ne 0) { throw "剪辑环境检查失败，退出码 $LASTEXITCODE。请查看上方具体错误。" }
