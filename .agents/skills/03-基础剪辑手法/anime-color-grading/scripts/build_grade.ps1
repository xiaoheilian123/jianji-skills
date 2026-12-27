# Build the native 8-bit BGR processor into a fresh project-local directory.
param(
    [Parameter(Mandatory)][string]$OutputDirectory,
    [string]$DevShell = 'C:/Program Files (x86)/Microsoft Visual Studio/18/BuildTools/Common7/Tools/Launch-VsDevShell.ps1'
)
$ErrorActionPreference = 'Stop'
$source = Join-Path $PSScriptRoot 'grade.cpp'
$out = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
if (Test-Path -LiteralPath $out) { throw "请选择未占用的编译目录 $out" }
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    & $DevShell -Arch amd64 -HostArch amd64 -SkipAutomaticLocation
}
if ($env:VSCMD_ARG_TGT_ARCH -notin @('x64','amd64')) { throw '请启用 x64 MSVC 编译环境' }
New-Item -ItemType Directory -Path $out -ErrorAction Stop | Out-Null
Push-Location -LiteralPath $out
try {
    & cl.exe /nologo /O2 /fp:fast /LD /MD /arch:AVX2 /utf-8 $source /link /OUT:grade.dll
    if ($LASTEXITCODE -ne 0) { throw "编译调色模块失败 $LASTEXITCODE" }
    (Get-Item -LiteralPath '.\grade.dll').FullName
} finally {
    Pop-Location
}
