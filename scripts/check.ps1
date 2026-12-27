[CmdletBinding()]
param([switch]$Vision)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
if (-not (Test-Path -LiteralPath (Join-Path $project 'uv.lock') -PathType Leaf) -or
    -not (Test-Path -LiteralPath (Join-Path $project 'pyproject.toml') -PathType Leaf)) {
    throw '此脚本仅检查解压后的迁移包。原项目继续使用现有 Conda 环境。'
}

$issues = @()
$uv = Get-Command uv.exe -CommandType Application -ErrorAction SilentlyContinue
if ($uv) {
    & $uv.Source --version
    if ($LASTEXITCODE -ne 0) { $issues += 'uv 无法启动。' }
} else {
    $issues += '未找到 uv，请检查 PATH。'
}

# 直接检查现有环境，避免检查过程触发 uv 的自动同步。
$py = Join-Path $project '.venv/Scripts/python.exe'
$probe = @'
import importlib, importlib.util, sys, tomllib
from pathlib import Path

root = Path(sys.argv[1])
if sys.version_info[:2] != (3, 12) or Path(sys.prefix) != root / '.venv':
    raise SystemExit('Expected Python 3.12 in the project .venv')
packages = tomllib.loads((root / 'uv.lock').read_text('utf-8'))['package']
modules = {'pillow': 'PIL', 'numpy': 'numpy', 'scipy': 'scipy'}
if sys.argv[2] == '1':
    modules.update({'opencv-python': 'cv2', 'onnxruntime': 'onnxruntime'})
from importlib.metadata import version
print('Python', sys.version.split()[0])
for name, module in modules.items():
    importlib.import_module(module)
    found = version(name)
    if not any(p['name'] == name and p['version'] == found for p in packages):
        raise SystemExit(f'{name} {found} differs from uv.lock')
    print(name, found)
if sys.argv[2] != '1':
    for name in ('cv2', 'onnxruntime'):
        print(name, 'detected' if importlib.util.find_spec(name) else 'optional, missing')
'@
if (Test-Path -LiteralPath $py -PathType Leaf) {
    & $py -I -B -X utf8 -c $probe $project ([int]$Vision.IsPresent)
    if ($LASTEXITCODE -ne 0) { $issues += 'Python 环境检查失败，请重新运行 install.ps1。' }
} else {
    $issues += '未找到项目的 .venv，请运行 install.ps1。'
}

if (-not (Test-Path -LiteralPath $py -PathType Leaf)) { throw ($issues -join [Environment]::NewLine) }
# Isolate the helper's $vision interpreter from the case-insensitive -Vision switch.
$settings = & { . $args[0] -Python $args[1]; $settings } (Join-Path $PSScriptRoot 'tools.ps1') $py
Write-Output "帧库启用 $($settings.library.enabled)  署名启用 $($settings.branding.enabled)"
Write-Output "音效索引 $($settings.detected.sfx_index)  音色目录 $($settings.detected.voice_dir)  Blender $($settings.detected.blender)"
if ($settings.branding.enabled -and -not $settings.detected.logo) { Write-Warning '已启用署名，请核对 branding.logo。' }
$ff = $settings.detected.ffmpeg
$ffprobe = $settings.detected.ffprobe
if ($ff -and $ffprobe) {
    Write-Output "FFmpeg  $ff" "FFprobe $ffprobe"
    $probeVersion = & $ffprobe -version
    if ($LASTEXITCODE -ne 0) { $issues += 'FFprobe 无法启动。' }
    else { $probeVersion | Select-Object -First 1 }
    $encoders = & $ff -hide_banner -encoders
    if ($LASTEXITCODE -ne 0) { throw '无法读取 FFmpeg 编码器列表。' }
    $video = 'libx264', 'libbytevc0', 'h264_nvenc' |
        Where-Object { $encoders -match "\s$_\s" } | Select-Object -First 1
    if ($video -and ($encoders -match '\saac\s')) {
        # 和顺切脚本采用相同选择顺序。实际试编码，不写媒体文件。
        & $ff -v error -nostdin -f lavfi -i 'color=size=256x256:duration=0.08' -f lavfi -i 'anullsrc=r=48000:cl=stereo' -t 0.08 -c:v $video -c:a aac -f null -
        if ($LASTEXITCODE -ne 0) { $issues += "$video / AAC 编码测试失败。" }
        else { Write-Output "编码测试通过  $video / AAC" }
    } else { $issues += '需要支持 H.264 和 AAC 的 FFmpeg，建议使用带 libx264 的版本。' }
    if (-not ($encoders -match '\sqtrle\s')) { Write-Warning '缺少 qtrle，透明字幕轨不可用。' }
} else {
    $issues += '请将 ffmpeg.exe 和 ffprobe.exe 加入 PATH 或一起放到 .runtime/ffmpeg/bin/，然后重新检查。'
}

$font = 'msyh.ttc', 'simsun.ttc', 'simhei.ttf', 'msjh.ttc' |
    ForEach-Object { Join-Path $settings.tools.font_dir $_ } |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
if ($font) { Write-Output "可选中文字体  $font" }
else { Write-Warning '未检测到常用中文字体，制作字幕前请指定可用的字体文件。' }
foreach ($relative in @(
    '.runtime/rvm/rvm_mobilenetv3_fp32.onnx'
    '.agents/skills/07-字幕与视觉包装/anime-hyperframes/node_modules/hyperframes/bin/hyperframes.mjs'
)) {
    $found = Test-Path -LiteralPath (Join-Path $project $relative) -PathType Leaf
    Write-Output "文件存在 $found  $relative"
}
if ($issues.Count) { throw ($issues -join [Environment]::NewLine) }
Write-Output '基础剪辑环境检查通过。扩展资源仅检查文件是否存在。'
