[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$ProjectPath,
    [ValidateSet('.agents/skills', '.claude/skills', '.github/skills', '.cursor/skills', '.codex/skills')]
    [string]$SkillRoot = '.agents/skills',
    [switch]$InstallTools,
    [switch]$Vision
)

$ErrorActionPreference = 'Stop'
$destination = Get-Item -LiteralPath $ProjectPath -Force
if (-not ($destination -is [IO.DirectoryInfo]) -or -not $destination.Parent) {
    throw '请指定已有的项目目录，不要使用磁盘根目录。'
}
& (Join-Path $PSScriptRoot 'install.ps1') -ProjectPath $destination.FullName -SkillRoot $SkillRoot -InstallTools:$InstallTools -Vision:$Vision
