"""Join a rendered opening to a local CFR master, verifying before publishing."""
from fractions import Fraction as Q
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import tempfile

RATE = 48000


def _probe(tool, path, *opts):
    data = sp.check_output([tool, '-v', 'error', '-protocol_whitelist', 'file',
                            '-show_data_hash', 'sha256', '-of', 'json', *opts, path])
    return json.loads(data)


def _inspect(tool, path):
    streams = _probe(tool, path, '-show_streams')['streams']
    video = [s for s in streams if s['codec_type'] == 'video']
    audio = [s for s in streams if s['codec_type'] == 'audio']
    if len(video) != 1 or len(audio) > 1 or any(s['codec_type'] == 'subtitle' for s in streams):
        raise ValueError(f'{path.name} 请先选定单路画面和至多一条混音，另行处理内封字幕。')
    v = video[0]
    angle = float(next((d['rotation'] for d in v.get('side_data_list', []) if 'rotation' in d),
                       v.get('tags', {}).get('rotate', 0))) % 360
    if angle % 90 or v.get('sample_aspect_ratio') not in (None, 'N/A', '1:1'):
        raise ValueError(f'{path.name} 需要方形像素和直角旋转。')
    if (v.get('color_transfer') in ('smpte2084', 'arib-std-b67') or
            v.get('color_primaries') == 'bt2020' or v.get('color_space', '').startswith('bt2020')):
        raise ValueError(f'{path.name} 请先确认 SDR 母版。')
    size = (v['width'], v['height'])
    rates = {Q(v[key]) for key in ('avg_frame_rate', 'r_frame_rate')
             if v.get(key) not in (None, 'N/A', '0/0', '0/1')}
    if len(rates) != 1 or min(rates) <= 0:
        raise ValueError(f'{path.name} 无法确定帧率。')
    return v, audio[0] if audio else None, size[::-1] if angle % 180 else size, rates.pop(), angle


def _packets(tool, path, v, fps, offset=0):
    pkts = _probe(tool, path, '-select_streams', 'v:0', '-show_entries',
                  'packet=pts,dts,duration,data_hash')['packets']
    tick = Q(v['time_base'])
    start = v.get('start_pts', 0)
    if not pkts or any(abs((pts - start)*tick - i/fps) > tick/2
                       for i, pts in enumerate(sorted(p['pts'] for p in pkts))):
        raise ValueError(f'{path.name} 时间戳不连续或属于变帧率，请先核对时间线。')
    return [(p['pts'] + offset, p.get('dts', p['pts']) + offset,
             p.get('duration'), p['data_hash']) for p in pkts]


def _sound(index, video, audio, samples):
    # Keep the actual audio delay relative to the first displayed video frame.
    if audio:
        start = video.get('start_pts', 0) * Q(video['time_base'])
        src = (f'[{index}:a:0]asetpts=PTS-({start})/TB,'
               f'aresample={RATE}:async=1:first_pts=0,aformat=channel_layouts=stereo,'
               f'apad=whole_len={samples}')
    else:
        src = f'anullsrc=r={RATE}:cl=stereo'
    return f'{src},atrim=end_sample={samples},asetpts=N/SR/TB[a{index}];'


def _quote(path):
    # Signed-off paths are local. Reject manifest line breaks and escape apostrophes.
    if '\n' in str(path) or '\r' in str(path):
        raise ValueError('文件路径不能有换行符。')
    return "file 'file:" + path.as_posix().replace("'", "'\\''") + "'\n"


def join(head, body, output, ffmpeg, ffprobe, encoder, *, copy_only=False):
    """Preserve matching H.264 packets when possible. Audio is always encoded once."""
    head, body, output = (Path(p).absolute() for p in (head, body, output))
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if output.suffix.lower() != '.mp4' or encoder not in ('libx264', 'h264_nvenc'):
        raise ValueError('请输入 MP4 输出路径和支持的 H.264 编码器。')
    for p in (head, body):
        if not p.is_file():
            raise FileNotFoundError(p)
    h, ha, size, fps, hr = _inspect(ffprobe, head)
    b, ba, bsize, bfps, br = _inspect(ffprobe, body)
    if size != bsize or fps != bfps or not ha:
        raise ValueError('需要有音轨的片头，显示尺寸和帧率均需匹配正片。')
    hp = _packets(ffprobe, head, h, fps)
    splice = len(hp)/fps
    ticks = splice / Q(h['time_base'])
    bp = _packets(ffprobe, body, b, fps, round(ticks))
    frames = len(hp) + len(bp)
    total = frames/fps
    cut, samples = round(splice*RATE), round(total*RATE)
    audio = (_sound(0, h, ha, cut) + _sound(1, b, ba, samples - cut) +
             '[a0][a1]concat=n=2:v=0:a=1[mix]')
    inputs = [ffmpeg, '-v', 'error', '-nostdin', '-xerror', '-n', '-copyts',
              '-protocol_whitelist', 'file', '-i', head, '-protocol_whitelist', 'file', '-i', body]
    mux = ['-map', '[mix]', '-map_metadata', '-1', '-map_chapters', '-1',
           '-c:a', 'aac', '-b:a', '320k', '-ar', str(RATE), '-ac', '2',
           '-movie_timescale', str(RATE), '-movflags', '+faststart']
    compatible = (not hr and not br and ticks.denominator == 1 and
                  h['codec_name'] == b['codec_name'] == 'h264' and h.get('extradata_hash') and
                  h.get('start_pts') == b.get('start_pts') == h['index'] == b['index'] == 0 and
                  all(h.get(k) == b.get(k) for k in ('extradata_hash', 'time_base', 'pix_fmt',
                      'color_space', 'color_transfer', 'color_primaries', 'color_range')))

    def verify(path, copied):
        v, a, actual, rate, r = _inspect(ffprobe, path)
        if actual != size or rate != fps or r or v.get('start_pts') != 0 or not a:
            raise ValueError('合片画幅、旋转、帧率或起始时间不符。')
        vp = _packets(ffprobe, path, v, fps)
        if len(vp) != frames or v['duration_ts'] * Q(v['time_base']) != total:
            raise ValueError('视频总帧数或时长不符。')
        if copied and (vp != hp + bp or v['extradata_hash'] != h['extradata_hash']):
            raise ValueError('视频直拷时序、参数集或包摘要不符。')
        if (a['codec_name'] != 'aac' or a['channels'] != 2 or int(a['sample_rate']) != RATE or
                a.get('start_pts') != 0 or abs(a['duration_ts'] * Q(a['time_base']) * RATE - samples) > 1):
            raise ValueError('音轨参数、时长或起点不符。')
        sp.run([ffmpeg, '-nostdin', '-v', 'error', '-xerror', '-i', path,
                '-map', '0:v:0', '-map', '0:a:0', '-f', 'null', '-'], check=True)

    copied = False
    reason = '视频流、参数集或时基不兼容'
    with tempfile.TemporaryDirectory(prefix='join_', dir=output.parent) as tmp:
        if compatible:
            manifest = Path(tmp) / 'video.ffconcat'
            manifest.write_text('ffconcat version 1.0\n' + _quote(head) +
                                f'duration {float(splice):.9f}\n' + _quote(body), encoding='utf8')
            candidate = Path(tmp) / 'copy.mp4'
            try:
                sp.run([*inputs, '-f', 'concat', '-safe', '0', '-auto_convert', '0',
                        '-protocol_whitelist', 'file', '-i', manifest, '-filter_complex', audio,
                        '-map', '2:v:0', '-c:v', 'copy', *mux, candidate], check=True)
                verify(candidate, True)
                copied = True
            except (sp.CalledProcessError, ValueError) as error:
                reason = str(error)
        if not copied:
            if copy_only:
                raise ValueError(f'未允许视频重编码，直拷失败。{reason}')
            candidate = Path(tmp) / 'encode.mp4'
            video = ''.join(f'[{i}:v:0]setpts=PTS-STARTPTS,scale=out_color_matrix=bt709:'
                            f'out_range=tv,format=yuv420p,setsar=1[v{i}];' for i in (0, 1))
            video += (f'[v0][v1]concat=n=2:v=1:a=0,settb=1/{fps.numerator},'
                      f'setpts=N*{fps.denominator}[picture];')
            settings = (['-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', '14', '-b:v', '0']
                        if encoder == 'h264_nvenc' else ['-preset', 'slow', '-crf', '14'])
            sp.run([*inputs, '-filter_complex', video + audio, '-map', '[picture]', '-r', str(fps),
                    '-c:v', encoder, *settings, '-colorspace', 'bt709', '-color_trc', 'bt709',
                    '-color_primaries', 'bt709', *mux, candidate], check=True)
            verify(candidate, False)
        # Same filesystem. A new hard link or exclusive open cannot replace an older delivery.
        try:
            os.link(candidate, output)
        except FileExistsError:
            raise
        except OSError:
            with candidate.open('rb') as src, output.open('xb') as dst:
                shutil.copyfileobj(src, dst)

    return dict(output=str(output), size=list(size), fps=str(fps), frames=frames,
                body_start_frame=len(hp), body_start_seconds=float(splice),
                body_offset_samples=cut, duration=float(total), decoded=True,
                video_mode='copy' if copied else 'reencode', encoder=None if copied else encoder,
                video_packets_verified=frames if copied else 0, fallback_reason=None if copied else reason,
                audio_mode='aac_reencode', body_silent=not ba, sample_rate=RATE)
