"""Prepare or check known local files. No network access. CPython 3.12."""
from pathlib import Path, PurePosixPath
import argparse, hashlib, json, os, shutil, sys, tempfile, zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from jianji_config import CONFIG
from skill_paths import PROJECT

SKILL = Path(__file__).resolve().parents[1]
RUNTIME = PROJECT / '.local/gpt-sovits'
ENGINE = RUNTIME / 'engine'
BASE = RUNTIME / 'pretrained'
VOICES = CONFIG['audio']['voice_dir']
DATA = json.loads((SKILL / 'resources/manifest.json').read_text('utf8'))
PRESET = DATA['voice']
VOICE = VOICES / PRESET['name']


def verify(path, spec):
    if not path.is_file() or path.stat().st_size != spec['bytes']:
        raise ValueError(f'文件缺失或长度不符 {path}')
    with path.open('rb') as fh:
        if hashlib.file_digest(fh, 'sha256').hexdigest() != spec['sha256']:
            raise ValueError(f'SHA256 不符 {path}')


def checked_path(root, rel):
    item = PurePosixPath(rel)
    if item.is_absolute() or '..' in item.parts or '\\' in rel or ':' in rel:
        raise ValueError(rel)
    dest = root / item
    if not dest.resolve().is_relative_to(root.resolve()):
        raise ValueError(rel)
    return dest


def copy_member(z, member, destination, spec):
    if destination.exists():
        verify(destination, spec)
        return
    destination.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False, suffix='.part') as out:
        with z.open(member) as source:
            shutil.copyfileobj(source, out)
    part = Path(out.name)
    verify(part, spec)
    if destination.exists():
        raise FileExistsError(destination)
    part.rename(destination)


def unpack_voice():
    zip_path = VOICES / PRESET['filename']
    verify(zip_path, PRESET)
    with zipfile.ZipFile(zip_path) as z:
        for f in PRESET['files']:
            copy_member(z, 'MamboTTS-v1.2.1-full/models/' + f['path'], checked_path(VOICE,f['path']), f)
    print('已核对压缩包、两份权重及参考音频', VOICE)


def engine(cache):
    path = cache / DATA['archive']['filename']
    verify(path, DATA['archive'])
    prefix = 'GPT-SoVITS-' + DATA['source'] + '/'
    n = 0
    with zipfile.ZipFile(path) as z:
        for member in z.namelist():
            if not member.startswith(prefix) or member.endswith('/'):
                continue
            rel = member[len(prefix):]
            if rel != 'LICENSE' and not (rel.startswith('GPT_SoVITS/') and rel.endswith(('.py','.txt','.json'))):
                continue
            blob = z.read(member)
            copy_member(z, member, checked_path(ENGINE,rel),
                        dict(bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest()))
            n += 1
    if not (ENGINE / 'GPT_SoVITS/module/models.py').is_file():
        raise ValueError('引擎文件不全')
    print('已核对引擎', DATA['source'], n)


def frontend(cache):
    for item in DATA['frontend']:
        src, dst = cache / item['filename'], checked_path(BASE, item['id'])
        if not dst.exists():
            verify(src, item)
            dst.parent.mkdir(parents=True,exist_ok=True)
            if src.drive == dst.drive:
                os.link(src,dst)
            else:
                with src.open('rb') as reader, dst.open('xb') as out:
                    shutil.copyfileobj(reader,out)
        verify(dst,item)
    print('已核对中文语音及文本模型',BASE)


def check():
    for f in PRESET['files']:
        verify(checked_path(VOICE,f['path']),f)
    for item in DATA['frontend']:
        verify(checked_path(BASE,item['id']),item)
    if not (ENGINE / 'GPT_SoVITS/module/models.py').is_file():
        raise FileNotFoundError(ENGINE)
    print('配音资源完整')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('parts', nargs='+', choices=('engine','voice','frontend','check'))
    parser.add_argument('--cache',type=Path,default=PROJECT / '.local/mambo')
    args = parser.parse_args()
    for part in args.parts:
        if part=='engine':
            engine(args.cache)
        elif part=='voice':
            unpack_voice()
        elif part=='frontend':
            frontend(args.cache)
        else:
            check()
