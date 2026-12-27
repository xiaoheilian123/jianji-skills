"""Render a project intro, or attach an already reviewed one to its exact master."""
import argparse
import hashlib
import importlib.util
import json
from fractions import Fraction as Q
from pathlib import Path
import re
import shutil
import subprocess as sp
import sys
import wave

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from media import inspect_body, extract
from join import join

ROOT = Path(__file__).resolve().parents[1] / 'templates'


def templates():
    return {p.name: p for p in sorted(ROOT.iterdir())
            if re.fullmatch('[a-z0-9-]+', p.name) and p.resolve().parent == ROOT
            and (p / 'template.py').is_file()}


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def save(path, obj):
    with path.open('x', encoding='utf8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=2, allow_nan=False)


def load(path):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(data, dict):
        raise ValueError('配置必须是 JSON 对象')
    return data


def executable(folder, program):
    exe = shutil.which(program, path=str(folder.resolve()) if folder else None)
    if not exe:
        raise FileNotFoundError(f'找不到 {program}，请用 --bin-dir 指向工具目录')
    return Path(exe).resolve()


def choose_encoder(ff, name):
    if name != 'auto':
        return name
    for codec in ('h264_nvenc', 'libx264'):
        test = sp.run([ff, '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                       'color=s=320x180', '-frames:v', '1', '-c:v', codec, '-f', 'null', '-'],
                      capture_output=True)
        if test.returncode == 0:
            return codec
    raise RuntimeError('当前 FFmpeg 无可用的 h264_nvenc 或 libx264 编码器')


def encode(ff, encoder, target, wav, scene, size, fps, count, maxrate):
    w, h = size
    codec = (['-preset', 'p6', '-tune', 'hq', '-rc', 'vbr', '-cq', '14', '-b:v', str(maxrate*350000),
              '-maxrate', str(maxrate*1000000), '-bufsize', str(maxrate*1500000), '-spatial-aq', '1', '-aq-strength', '6']
             if encoder == 'h264_nvenc' else ['-preset', 'medium', '-crf', '14'])
    cmd = [ff, '-nostdin', '-n', '-v', 'error', '-xerror', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-video_size', f'{w}x{h}', '-framerate', str(fps), '-i', 'pipe:0', '-i', wav,
           '-map', '0:v:0', '-map', '1:a:0', '-filter_threads', '6', '-vf',
           'scale=out_color_matrix=bt709:out_range=tv:flags=bicubic+accurate_rnd+full_chroma_inp,format=yuv420p,setsar=1',
           '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
           '-c:v', encoder, *codec, '-g', str(round(2*fps)), '-c:a', 'aac', '-b:a', '320k',
           '-ar', '48000', '-movie_timescale', '48000', '-movflags', '+faststart', target]
    with sp.Popen(cmd, stdin=sp.PIPE, bufsize=1024*1024) as pipe:
        for i in range(count):
            rgb = np.ascontiguousarray(scene.render(float(i/fps)))
            if rgb.shape != (h, w, 3) or rgb.dtype != np.uint8:
                raise ValueError(f'第 {i} 帧的尺寸或格式错误')
            if pipe.stdin.write(memoryview(rgb)) != rgb.nbytes:
                raise OSError(f'第 {i} 帧写入不完整')
            if i % max(1, round(2*fps)) == 0:
                print(f'{i}/{count}', flush=True)
    if pipe.returncode:
        raise sp.CalledProcessError(pipe.returncode, cmd)


def verify(ff, probe, path, plan, indices):
    fps, count, size = Q(plan['fps']), plan['frames'], plan['size']
    data = json.loads(sp.check_output([probe, '-v', 'error', '-show_entries',
        'packet=stream_index,pts,duration:stream=codec_type,time_base,start_pts,duration_ts,'
        'nb_frames,width,height,avg_frame_rate,color_space,channels,sample_rate', '-of', 'json', path]))
    v, a = data['streams']
    pts = sorted((p['pts']*Q(v['time_base']), p['duration']*Q(v['time_base']))
                 for p in data['packets'] if p['stream_index'] == 0)
    if ([v['width'], v['height']] != size or Q(v['avg_frame_rate']) != fps
            or v['color_space'] != 'bt709' or pts != [(i/fps, 1/fps) for i in range(count)]):
        raise ValueError('片头画面规格或时间戳不符')
    if (int(a['sample_rate']) != 48000 or a['channels'] != 2 or a['start_pts'] != 0
            or abs(a['duration_ts']*Q(a['time_base'])*48000 - plan['samples']) > 1):
        raise ValueError('音轨规格、起点或时长不符')
    sp.run([ff, '-nostdin', '-v', 'error', '-xerror', '-i', path, '-map', '0:v', '-map', '0:a',
            '-f', 'null', '-'], check=True)
    w, h = size
    scale = min(1, 800/w, 750/h)
    tw, th = round(w*scale), round(h*scale)
    keys = sorted(set([min(count-1, max(0, round(t*fps))) for t in indices]))
    cols = 2 if w >= h else 3
    gallery = Image.new('RGB', (cols*(tw+8)+8, ((len(keys)+cols-1)//cols)*(th+8)+8), '#d6dae0')
    select = '+'.join(f'eq(n,{i})' for i in keys)
    raw = sp.check_output([ff, '-v', 'error', '-xerror', '-i', path, '-vf',
        f"select='{select}',scale={tw}:{th}:in_color_matrix=bt709:out_range=pc:flags=lanczos,format=rgb24",
        '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'])
    images = np.frombuffer(raw, np.uint8).reshape(len(keys), th, tw, 3)
    for i, tile in enumerate(images):
        gallery.paste(Image.fromarray(tile), (8+i%cols*(tw+8), 8+i//cols*(th+8)))
    gallery.save(path.parent/'frames.png')
    return dict(decoded=True, frames_verified=len(pts), inspected_indices=keys, sha256=digest(path))


def render(args, ff, probe, encoder, info):
    cfg = load(args.config)
    size = (info['width'], info['height'])
    fps = Q(info['fps'])
    if args.canvas == 'desktop':
        size, fps = (3840, 2160), Q(48)
    if args.max_edge:
        if args.max_edge < 320:
            raise ValueError('--max-edge 需至少 320 像素')
        scale = min(1, args.max_edge/max(size))
        size = tuple(2*round(d*scale/2) for d in size)
    if min(size) < 120 or any(d%2 for d in size) or fps < 10:
        raise ValueError('请提供偶数边长、短边至少 120、帧率至少 10 的视频')
    folder = templates()[args.template]
    # NVENC signals maxrate in the H.264 parameter set. Match the approved
    # UHD and sub-UHD master presets, or the explicit cap of this project's master.
    cap = args.nvenc_maxrate if args.nvenc_maxrate is not None else (100 if size[0]*size[1]>=3840*2160 else 80)
    if cap<=0 or (args.nvenc_maxrate is not None and encoder!='h264_nvenc'):
        raise ValueError('--nvenc-maxrate 仅用于 NVENC，单位为正整数 Mbps')
    spec = importlib.util.spec_from_file_location('intro_template', folder/'template.py')
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(folder))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    args.out.mkdir(parents=True)
    media = extract(args.body, info, ff, args.out/'stills', cfg.get('thumb_frames'))
    scene = module.Scene(cfg, info, media, size)
    count = round(scene.seconds*fps)
    samples = round(count*48000/fps)
    wav = args.out/'intro.wav'
    events = scene.write_audio(wav, samples)
    with wave.open(str(wav)) as inp:
        if (inp.getnframes(), inp.getframerate(), inp.getnchannels()) != (samples, 48000, 2):
            raise ValueError('模板音轨长度或规格错误')
    plan = dict(template=args.template, config=cfg, body_sha256=digest(args.body), body=info,
                encoder=encoder, nvenc_maxrate=cap if encoder=='h264_nvenc' else None,
                canvas=args.canvas, size=list(size), fps=str(fps), frames=count, samples=samples,
                duration=float(count/fps), thumb_frames=media['thumb_frames'],
                scene=scene.plan, sound_events=events)
    save(args.out/'plan.json', plan)
    path = args.out/'intro.mp4'
    encode(ff, encoder, path, wav, scene, size, fps, count, cap)
    report = verify(ff, probe, path, plan, scene.review_times)
    save(args.out/'verified.json', report)
    return dict(preview=str(path), frames=count, fps=str(fps), duration=plan['duration'],
                size=size, verified=report['decoded'])


def attach(args, ff, probe, encoder, info):
    plan = load(args.preview/'plan.json')
    audit = load(args.preview/'verified.json')
    head = args.preview/'intro.mp4'
    if not audit['decoded'] or audit['sha256'] != digest(head) or plan['body_sha256'] != digest(args.body):
        raise ValueError('片头或正片版本已变动，请按指定正片重出预览')
    if [info['width'],info['height']] != plan['size'] or Q(info['fps']) != Q(plan['fps']):
        raise ValueError('正片规格不同，请用 --canvas body 且不指定 --max-edge 重新渲染')
    args.out.mkdir(parents=True)
    result = join(head, args.body, args.out/'joined.mp4', ff, probe, encoder, copy_only=args.copy_only)
    save(args.out/'verified.json', result)
    return result


def main():
    p = argparse.ArgumentParser(description='制作独立开场或把已核验片头接到对应正片')
    actions = p.add_subparsers(dest='action', required=True)
    actions.add_parser('list')
    for action in ('render','join'):
        sub = actions.add_parser(action)
        sub.add_argument('--body', required=True, type=Path)
        sub.add_argument('--out', required=True, type=Path, help='未占用的新目录')
        sub.add_argument('--bin-dir', type=Path)
        sub.add_argument('--encoder', choices=['auto','h264_nvenc','libx264'], default='auto')
        if action=='render':
            sub.add_argument('--template', choices=templates(), default='codex-desktop')
            sub.add_argument('--config', required=True, type=Path)
            sub.add_argument('--canvas', choices=['body','desktop'], default='body')
            sub.add_argument('--max-edge', type=int)
            sub.add_argument('--nvenc-maxrate', type=int, help='匹配原工程 NVENC 峰值码率，单位 Mbps')
        else:
            sub.add_argument('--preview', required=True, type=Path)
            sub.add_argument('--copy-only', action='store_true', help='禁止视频重编码，音频仍重编')
    args = p.parse_args()
    if args.action=='list':
        print(*templates(), sep='\n')
        return
    args.body = args.body.resolve(strict=True)
    if args.out.exists() or args.out.is_symlink():
        raise FileExistsError(f'输出目录已占用 {args.out}')
    args.out = args.out.resolve()
    ff, probe = (executable(args.bin_dir, s) for s in ('ffmpeg','ffprobe'))
    info = inspect_body(args.body, probe)
    encoder = choose_encoder(ff, args.encoder)
    run = render if args.action=='render' else attach
    print(json.dumps(run(args, ff, probe, encoder, info), ensure_ascii=False, indent=2))


if __name__=='__main__':
    main()
