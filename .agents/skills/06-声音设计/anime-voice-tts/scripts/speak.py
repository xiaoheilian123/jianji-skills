"""Offline GPT-SoVITS v2 Mandarin speech. Invoke with Python 3.12 -I -B -X utf8."""
import argparse
import json
import math
import os
from pathlib import Path
import random
import re
import sys

if __name__ == '__main__' and not sys.flags.isolated:
    raise SystemExit('请用 Python 3.12 加 -I -B -X utf8 启动，避免混用环境。')
sys.path.insert(0, str(Path(__file__).resolve().parent))
from assets import BASE, DATA, ENGINE, PRESET, RUNTIME, VOICE, check
from jianji_config import CONFIG


class HParams:
    """Data only, for the verified v2 checkpoint."""


def bootstrap():
    if not sys.flags.isolated or not sys.flags.utf8_mode:
        raise RuntimeError('使用 -I -B -X utf8')
    pkgs = RUNTIME / 'packages'
    if not (pkgs / 'torch').is_dir():
        raise FileNotFoundError(pkgs)
    cache = CONFIG['paths']['cache'] / 'gpt-sovits'
    cache.mkdir(parents=True,exist_ok=True)
    os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1',
                      HF_HOME=str(cache), NUMBA_CACHE_DIR=str(cache / 'numba'), TQDM_DISABLE='1',
                      TOKENIZERS_PARALLELISM='false')
    sys.path[:] = [str(pkgs), str(ENGINE), str(ENGINE / 'GPT_SoVITS')] + [
        path for path in sys.path if 'site-packages' not in path.lower()
    ]
    import numpy as np
    import torch
    import jieba
    import jieba.posseg
    # Both expose lcut and the POS segmenter used in chinese.py.
    jieba.dt.tmp_dir = str(cache)
    sys.modules['jieba_fast'] = jieba
    sys.modules['jieba_fast.posseg'] = jieba.posseg
    for mod in (np,torch,jieba):
        if not Path(mod.__file__).resolve().is_relative_to(pkgs.resolve()):
            raise RuntimeError('依赖未隔离 ' + mod.__name__)
    torch.set_num_threads(min(6, os.cpu_count() or 1))
    torch.set_num_interop_threads(1)
    print('CPU',sys.executable,torch.__version__,np.__version__,flush=True)


def validate_text(text):
    text = text.strip()
    if not re.search('[一-鿿]', text) or re.search(r'[^一-鿿0-9，。？！、,.!?…：；《》“”\s]', text):
        raise ValueError('请使用中文短句、数字和常用标点，英文和特殊符号请先确认中文读法。')
    return text if text[-1] in '。！？.!?' else text + '。'


def output_paths(out, count):
    if out.suffix.lower() != '.wav':
        raise ValueError('输出文件须为 WAV')
    targets = [out if n == 0 else out.with_name(f'{out.stem}_{n+1:02d}.wav') for n in range(count)]
    for path in targets:
        for item in (path, path.with_suffix('.json')):
            if item.exists():
                raise FileExistsError(item)
    return targets


def load_models():
    import torch
    import soundfile as sf
    import numpy as np
    import soxr
    from AR.models.t2s_model import Text2SemanticDecoder
    from module.models import SynthesizerTrn
    from module.mel_processing import spectrogram_torch
    from transformers import BertModel, BertTokenizerFast, HubertModel

    gptfile, sovitsfile, ref = [VOICE / spec['path'] for spec in PRESET['files']]
    with torch.serialization.safe_globals([(HParams, 'utils.HParams')]):
        ck = torch.load(sovitsfile, map_location='cpu', weights_only=True)
    cfg = ck['config']
    d = cfg.data
    if cfg.model.version != 'v2':
        raise ValueError('该入口使用 GPT-SoVITS v2')
    vq = SynthesizerTrn(d.filter_length // 2 + 1, cfg.train.segment_size // d.hop_length,
                        n_speakers=d.n_speakers, **vars(cfg.model))
    # The posterior encoder is used only during training.
    if hasattr(vq, 'enc_q'):
        del vq.enc_q
    vq.load_state_dict({k:v for k,v in ck['weight'].items() if not k.startswith('enc_q.')}, strict=True)
    vq.eval()
    del ck
    ck = torch.load(gptfile, map_location='cpu', weights_only=True)
    ar = Text2SemanticDecoder(config=ck['config'])
    ar.load_state_dict({k.removeprefix('model.'):v for k,v in ck['weight'].items()}, strict=True)
    ar.eval()
    del ck
    wave, sr = sf.read(ref, dtype='float32',always_2d=True)
    mono = wave.mean(axis=1)
    at16 = soxr.resample(mono, sr, 16000)
    wav = torch.from_numpy(np.pad(at16,(0,int(d.sampling_rate*.3))))
    hubert = HubertModel.from_pretrained(str(BASE/'chinese-hubert-base'), local_files_only=True).eval()
    features = hubert(wav[None,:]).last_hidden_state.transpose(1,2)
    prompt = vq.extract_latent(features)[0,0].unsqueeze(0)
    del features, hubert
    at_native = torch.from_numpy(soxr.resample(mono,sr,d.sampling_rate))[None,:]
    spec = spectrogram_torch(at_native,d.filter_length,d.sampling_rate,d.hop_length,d.win_length,center=False)
    location = BASE / 'chinese-roberta-wwm-ext-large'
    tok = BertTokenizerFast(tokenizer_file=str(location/'tokenizer.json'))
    bert = BertModel.from_pretrained(str(location), local_files_only=True,add_pooling_layer=False).eval()
    return d.sampling_rate,ar,vq,prompt,spec,tok,bert


def encode_text(text,tok,bert):
    import torch
    from text import chinese,cleaned_text_to_sequence
    norm = chinese.text_normalize(text)
    phones,repeats = chinese.g2p(norm)
    ids = cleaned_text_to_sequence(phones,'v2')
    args = tok(norm,return_tensors='pt')
    vectors = bert(**args,output_hidden_states=True).hidden_states[-3][0,1:-1]
    if len(vectors) != len(repeats) or sum(repeats) != len(ids):
        raise ValueError('字和音素没有对齐，请改写数字、特殊符号或生僻字。')
    return torch.LongTensor(ids),torch.repeat_interleave(vectors,torch.tensor(repeats),dim=0).T,phones


def generate(text,targets,speed,seed):
    import torch
    import numpy as np
    import soundfile as sf
    from scipy.signal import resample_poly
    with torch.no_grad():
        sr,ar,vq,prompt,spec,tok,bert=load_models()
        p1,b1,_=encode_text(validate_text(PRESET['prompt']),tok,bert)
        p2,b2,phones=encode_text(text,tok,bert)
        del bert,tok
        ids=torch.cat([p1,p2])[None,:]
        features=torch.cat([b1,b2],dim=1)[None,:,:]
        for n,out in enumerate(targets):
            current=seed+n
            random.seed(current)
            torch.manual_seed(current)
            np.random.seed(current % 2**32)
            tokens,count=ar.infer_panel(ids,torch.LongTensor([ids.shape[1]]),prompt,features,
                     top_k=5,top_p=1.,temperature=1.,early_stop_num=1250,repetition_penalty=1.35)
            if count <= 0 or count >= 1250:
                raise ValueError('未自然收尾，请分短句生成')
            audio=vq.decode(tokens[:,-count:][:,None,:],p2[None,:],[spec],speed=speed)[0,0].cpu().numpy()
            y=resample_poly(audio,48000//math.gcd(sr,48000),sr//math.gcd(sr,48000))
            peak=float(np.max(np.abs(y)))
            if not np.isfinite(peak) or peak < 1.e-4:
                raise ValueError('音轨异常')
            y = y*(.86/peak)
            out.parent.mkdir(exist_ok=True,parents=True)
            with out.open('xb') as fh:
                sf.write(fh,y,48000,format='WAV',subtype='PCM_24')
            info=sf.info(out)
            if (info.frames,info.channels,info.samplerate)!=(len(y),1,48000):
                raise ValueError('WAV 回读未通过')
            log=dict(text=text,voice=PRESET['name'],engine=DATA['source'],seed=current,speed=speed,
                     phones=phones,native_sr=sr,frames=len(y),hz=48000,channels=1,seconds=len(y)/48000)
            with out.with_suffix('.json').open('x',encoding='utf8') as fh:
                json.dump(log,fh,ensure_ascii=False,indent=2)
            print(out,round(log['seconds'],3),flush=True)


def main():
    ap=argparse.ArgumentParser(description='本地中文短句配音')
    ap.add_argument('--text',required=True)
    ap.add_argument('--out',type=Path,required=True)
    ap.add_argument('--voice',choices=(PRESET['name'],),default=PRESET['name'])
    ap.add_argument('--speed',type=float,default=1.)
    ap.add_argument('--seed',type=int,default=1234)
    ap.add_argument('--takes',type=int,default=1)
    a=ap.parse_args()
    if not .5 <= a.speed <= 2 or a.takes < 1 or a.seed < 0 or a.seed + a.takes > 2**32:
        ap.error('请检查语速、份数及随机种子。')
    text=validate_text(a.text)
    targets=output_paths(a.out,a.takes)
    check()
    bootstrap()
    generate(text,targets,a.speed,a.seed)


if __name__=='__main__':
    main()
