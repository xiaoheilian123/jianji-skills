[CmdletBinding()]
param([string]$OutputPath, [string]$Python, [switch]$Check)

$ErrorActionPreference = 'Stop'
if (-not $Python) {
    $Python = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv/Scripts/python.exe'
}
$options = @('-I', '-B', '-X', 'utf8', (Join-Path $PSScriptRoot 'package.py'))
if ($Check) { $options += '--check' }
if ($OutputPath) { $options += $OutputPath }
& $Python @options
if ($LASTEXITCODE -ne 0) { throw "Package validation failed ($LASTEXITCODE)" }
