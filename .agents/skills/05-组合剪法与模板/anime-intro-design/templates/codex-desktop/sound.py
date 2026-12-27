"""Original desktop sounds. Times are measured on the approved 48 Hz motion timeline."""
from math import pi
import numpy as np
from scipy import signal as sig
from scipy.io import wavfile

SR = 48000

def write_sound(out, key_span, samples):
    shift = key_span - 124
    N = (408 + shift)*1000
    rng = np.random.default_rng(20261217)
    rand = rng.uniform
    tau = 2*pi
    dry = np.zeros((N,2))
    music = np.zeros_like(dry)
    fx = np.zeros_like(dry)
    events = []

    def peak(x):
        return float(np.max(np.abs(x)))

    def unit(x):
        return x/peak(x)

    def clock(seconds):
        return np.arange(round(seconds*SR))/SR

    def noise(t,lo,hi):
        b = sig.butter(2,[lo,hi],btype="bandpass",fs=SR,output="sos")
        x=sig.sosfilt(b,rng.standard_normal(len(t)))
        return x/np.std(x)

    def inject(dest, y, at, level, pan=0, kind=''):
        if 78<=at<=203:
            at=78+(at-78)*key_span/124
        elif at>203:
            at+=shift
        if at>=72:at+=24
        n=round(at*SR/48)
        m=min(N-n,len(y))
        if m<1:
            raise ValueError(at)
        dest[n:n+m]+=y[:m,None]*level*np.sqrt([1-pan,1+pan])
        if kind:
            events.append(dict(seconds=round((at+24)/48,6),sound=kind))

    def modes(t, bank, jitter=1):
        x=np.zeros_like(t)
        for f,a,k in bank:
            f *= jitter*rand(.966,1.034)
            x+=a*np.exp(-t/k)*np.sin(tau*f*t+rand(-.42,.41))
        return x

    def mouse(f, vol, pan, lift=2.56):
        for release in [False,True]:
            t=clock(.079)
            k=rand(.97,1.03)*(1.19 if release else 1)
            y=modes(t,[(365,.58,.009),(1060,.22,.004),(1980,.65,.003),
                       (2620,.5,.006),(3410,.38,.0036),(5100,.33,.002)],k)
            y+=.76*noise(t,1900,9320)*np.exp(-t/.0016)
            y+=.61*noise(t,218,932)*np.exp(-t/.0092)
            y+=.29*noise(t,440,2390)*np.exp(-t/.005)
            y*=1-np.exp(-t/.00016)
            inject(dry,unit(y),f+release*lift,vol*(.46 if release else 1),pan,'mouse up' if release else 'mouse down')

    def press(f, vol, pan, weight=1., release=True):
        k=rand(.88,1.17)
        t=clock(.126)
        # spring travel, tactile contact, then the deck resonance
        x=.32*noise(t,1600,6400)*np.exp(-t/.0013)
        x+=.31*noise(t,350,1550)*np.exp(-t/.0028)
        x*=1-np.exp(-t/.0003)
        s=round(SR*rand(.001,.005))
        u=t[:-s]
        amp=rand(.67,1.12)
        th=weight
        z=modes(u,[(169,.42*th,.015),(317,.47*th,.010),(427,.78*th,.010),
                   (553,.62,.007),(790,.21,.004),(1170,.21,.004),(2025,.28,.003),
                   (2650,.29,.006),(3930,.18,.003),(5300,.09,.0025)],k)
        z+=amp*noise(u,242,956)*np.exp(-u/.0078)*.84
        z+=amp*noise(u,1320,4890)*np.exp(-u/.003)*.55
        z+=amp*noise(u,4800,11100)*np.exp(-u/.0017)*.24
        z*=1-np.exp(-u/.00037)
        x[s:]+=z
        inject(dry,unit(x),f,vol,pan,'switch')
        if release:
            rise=rand(1.77,3.1)
            y=modes(t,[(515,.41,.008),(876,.36,.004),(1810,.4,.005),(3150,.34,.0022),(5790,.15,.002)],k)
            y+=noise(t,1000,6700)*np.exp(-t/.0034)*.6
            y*=1-np.exp(-t/.00028)
            inject(dry,unit(y),f+rise,vol*rand(.21,.41),pan,'return')

    def felt(f,note,gain,pan,length):
        # Three unisons, inharmonic partials, bridge coupling and damper release.
        t=clock(length+.62)
        fundamental=440*2**((note-69)/12)
        b=.00023*(fundamental/440)**1.33
        amp=[1,.46,.33,.114,.081,.062,.031,.022,.012,.007,.002]
        v=np.zeros_like(t)
        for h,a in enumerate(amp,1):
            f0=fundamental*h*np.sqrt((1+b*h*h)/(1+b))
            d=rand(.98,1.06)*(1.24/h**.63)*(440/fundamental)**.55
            phase=rand(-.61,.61)
            env=.46*np.exp(-t/(d*.18))+.54*np.exp(-t/d)
            env*=1-np.exp(-t/(.0037/h**.44))
            for cents,g in ((-1.54,.34),(0,.41),(1.98,.25)):
                v+=g*a*np.sin(tau*(f0*2**(cents/1200)*t+.0007*(1-np.exp(-40*t)))+phase)*env
        v+=.074*modes(t,[(204,1,.017),(429,.46,.022),(142,.8,.031)])
        v+=.067*noise(t,840,5700)*np.exp(-t/.0074)
        v+=.029*noise(t,105,1025)*np.exp(-t/.023)
        v*=np.exp(-np.maximum(0,t-length)/.087)*(1-np.exp(-t/.0009))
        inject(music,unit(v),f,gain*.78,pan,'piano MIDI '+str(note))

    def short_note(f,pitch,level,pan):
        t=clock(.27)
        x=np.sin(tau*pitch*t+1.45*(1-np.exp(-t/.003)))*np.exp(-t/.042)
        x+=.21*np.sin(tau*pitch*2.004*t)*np.exp(-t/.015)
        x*=1-np.exp(-t/.0018)
        inject(fx,unit(x),f,level,pan,'UI')

    mouse(15,.339,.12,2.1)
    grip,release=36,66
    mouse(grip,.142,.12,release-grip)
    short_note(release,1174.66,.032,.165)
    short_note(release+1,1396.91,.027,.165)
    mouse(72,.268,-.12)
    groups=[[78,81.8,84.5,87.9,90.6,94.9,98.15,101.65,103.9,107.6,110.5],
            [116,119.3,122.55,124.9,128.6,131.65,134.8,137.45,140.3,144.25,147.15,149],
            [155,158.55,161.1,164.85,167.9,171.75,174.37],
            [181,184.2,187.54,190.17,193.82,196.85,199.76,203]]
    for frames in groups:
        # Short prompts need fewer keystrokes, long ones need additional releases.
        if key_span!=124:
            frames=np.interp(np.linspace(0,len(frames)-1,max(2,round(len(frames)*key_span/124))),
                             np.arange(len(frames)),frames)
        for i,f in enumerate(frames):
            stress=i in (0,len(frames)-1)
            press(f,rand(.164,.212)*(1.25 if stress else rand(.75,1.02)),rand(-.21,.21),1.32 if stress else 1.)
    press(218,.389,.149,1.56)
    short_note(219,523.25,.034,.08)
    for f,n,vol,p,length in [(228,74,.154,-.055,.87),(238.95,77,.142,.096,.86),
                             (272.1,70,.133,-.156,.52),(283.17,72,.128,.028,.59),
                             (305.4,65,.061,-.125,1.13),(305.96,69,.077,0,.91),(306.65,77,.108,.113,.84)]:
        felt(f,n,vol,p,length)

    for i,f in enumerate([258,270,282,294]):
        t=clock(.072)
        v=(.44*noise(t,390,1980)+np.sin(tau*(210+11*i)*t+1.05*(1-np.exp(-t/.004))))*np.exp(-t/.009)*(1-np.exp(-t/.001))
        inject(fx,unit(v),f,.045,(i-1.5)*.136,'thumbnail')

    mouse(348,.366,0)
    # Gentle push through the preview. An F swell resolves into the opening F pickup.
    t=clock(.745)
    x=np.exp(-t/.142)*np.sin(tau*(59*t+1.88*(1-np.exp(-t/.021))))*(1-np.exp(-t/.005))
    inject(fx,x,348,.163,0,'play')
    t=clock(30/48)
    u=t/t[-1]
    env=u**1.55*(1-np.exp(-(1-u)/.049))
    for pan in [-.57,.57]:
        x=(.5*noise(t,145,789)+.36*noise(t,370,1800)+.126*noise(t,2100,8900))*env
        x+=.45*noise(t,55,270)*np.sin(pi*u**1.42)**2
        inject(fx,unit(x),354,.115,pan,'air')
    x=(np.sin(tau*349.23*t)+.51*np.sin(tau*523.25*t)+.37*np.sin(tau*698.45*t))*env
    inject(music,x,354,.063,.01,'F')

    def space(x,delay,tail,level):
        # Independent diffuse fields and discrete reflections preserve a firm centre.
        w=np.zeros_like(x)
        t=clock(tail)
        for i in range(2):
            ir=noise(t,168,4450)*np.exp(-t*7/tail)*(1-np.exp(-t/.018))
            ir*=level/np.linalg.norm(ir)
            for off,v in ((.005,.11),(.013,.14),(.033,-.09)):
                ir[round((off+rand(-.002,.002))*SR)]+=v
            start=round(SR*delay)
            value=.79*x[:,i]+.21*x[:,1-i]
            w[start:,i]=sig.fftconvolve(value,ir)[:N-start]
        return x+w

    mix=space(dry,.006,1.09,.38)+space(music,.016,1.87,.39)+space(fx,.008,.48,.16)
    mix=sig.sosfilt(sig.butter(2,39,fs=SR,btype='highpass',output='sos'),mix,axis=0)
    mix[-4096:-2048]*=np.sin(np.linspace(pi/2,0,2048)[:,None])**2
    mix[-2048:]=0 # leave AAC room before the unmodified main track
    mix=np.rint(32767*mix).astype(np.float64)/32767
    truepeak=peak(sig.resample_poly(mix,4,1,axis=0))
    assert mix.shape==(N,2) and truepeak<.7 and peak(mix)<.7
    assert not mix[0].any() and not mix[-2048:].any()
    tail=samples-24000-N
    if tail<0:
        raise ValueError('片头音轨短于动作时长')
    pcm=np.pad(np.rint(32767*mix).astype(np.int16),((24000,tail),(0,0)))
    wavfile.write(out,SR,pcm)
    return sorted(events,key=lambda event:event['seconds'])
