# Dot-source in a task shell. No persistent environment changes.
[CmdletBinding()]
param([string]$TaskId, [string]$Python)

$root = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '../.agents/skills')).ProviderPath
$wf = Join-Path $root '01-导演与策划/anime-edit-director/scripts/workflow.py'
$bootstrapPython = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv/Scripts/python.exe'
if ($Python) { $bootstrapPython = $Python }
elseif (-not (Test-Path -LiteralPath $bootstrapPython -PathType Leaf)) {
    if (Test-Path -LiteralPath (Join-Path $PSScriptRoot '../.jianji-installed')) {
        throw '剪辑专用环境不完整，请从原安装包重新运行项目安装器。'
    }
    $bootstrapPython = (Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1).Source
}
$previousEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
    $settingsJson = & $bootstrapPython -I -B -X utf8 (Join-Path $root 'jianji_config.py')
    if ($LASTEXITCODE -ne 0 -or -not $settingsJson) { throw '读取配置失败，请核对 jianji.local.toml 和 Python 3.12。' }
    $settings = ($settingsJson -join [Environment]::NewLine) | ConvertFrom-Json -ErrorAction Stop
} finally {
    [Console]::OutputEncoding = $previousEncoding
}
$py = if ($Python) { $Python } else { $settings.tools.python }
$vision = $settings.tools.vision_python
$cv = $settings.tools.grade_python
$bin = $settings.tools.ffmpeg_dir
if (-not $bin -and $settings.detected.ffmpeg -and $settings.detected.ffprobe) {
    $ffmpegParent = Split-Path -Parent $settings.detected.ffmpeg
    if ($ffmpegParent -eq (Split-Path -Parent $settings.detected.ffprobe)) { $bin = $ffmpegParent }
}
if ($TaskId) {
    if ($TaskId -notmatch '^[\p{L}\p{N}_-][\p{L}\p{N}_. -]*$' -or $TaskId -match '[. ]$') {
        throw '请使用单层任务名称，不能包含路径分隔符。'
    }
    $taskTemp = Join-Path $settings.paths.temp $TaskId
    $toolCache = $settings.paths.cache
    foreach ($folder in @($taskTemp, $toolCache)) {
        $directory = [IO.Directory]::CreateDirectory($folder)
        if ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "目录不能是链接 $folder" }
    }
    $env:TEMP = $taskTemp
    $env:TMP = $taskTemp
    $env:TMPDIR = $taskTemp
}
