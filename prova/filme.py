"""Grava a janela do 'jogo' com o som dela, corta um clipe e mede se imagem e som ficaram juntos, no Windows de verdade."""
import json,math,os,subprocess,sys,time
from array import array
from pathlib import Path
from unittest import mock
sys.path[:0]=[str(Path('tests').resolve()),str(Path('.').resolve())]
import test_fita as base
from fita import demo,film,sound
from fita.config import Config
from fita.service import Service
print('Windows',sys.getwindowsversion(),flush=True); db,st=base.fresh('prova'); s=Service(Config(),db,demo.FakeClient(),demo.fake_opgg,demo.static); f=s.film; f.home=Path(os.environ['TEMP'])/('gravando-'+sys.argv[1])
s.cfg.values.update(film=True,film_sound=sys.argv[1]); print('janela do jogo:',film.window(),'dono:',sound.owner((film.window() or [0])[0]),flush=True)
assert s.run_now('sync') is None; row=s.db.one("SELECT match_id, champ, ts, duration FROM mine ORDER BY ts DESC LIMIT 1"); key=next(k for k,v in s.st.by_id.items() if v==row['champ'])
with mock.patch.object(film,'SHORT',2):
    w0=time.time(); told=0
    while time.time()-w0<120 and not (f.now and f.now['parts'] and f.now['parts'][-1].get('len',0)>14):
        f._feed(400+time.time()-w0,key,time.time()); time.sleep(.4)
        if f.now and f.now['parts'] and not told: told=1; print('começou a gravar em',round(time.time()-w0,1),'s com',f.how,flush=True)
    print('estado:',f.view(),'| por quê:',f.why,'| falhou:',sorted(f.failed),flush=True); f.close()
r=(f.reels() or [None])[0]; print('gravação:',json.dumps(r)[:600],flush=True); print('fitas de som:',[(p.name,round(z,2),round(n,2),m) for p,z,n,m in sound.tapes(r.get('sound') or [])],flush=True)
def spectrum(raw,hz,rate):                       # quanto de um tom tem em cada 20 ms
    n=rate//50; out=[]
    for i in range(0,len(raw)-n,n):
        a=b=0.
        for k in range(n): v=raw[i+k]; a+=v*math.cos(2*math.pi*hz*k/rate); b+=v*math.sin(2*math.pi*hz*k/rate)
        out.append(math.hypot(a,b)/n)
    return out
if r and r['parts']:
    p=r['parts'][-1]; a=400+(p['zero']-w0)+3; rep={'high':[{'title':'Abate duplo','cuts':[[a,a+7]],'score':40}]}
    with mock.patch.object(s,'report',lambda mid:rep): print('clipes:',f.cut(r,row,rep),'| som:',f.view()['sound'],flush=True)
    file=s.db.one("SELECT file FROM clips")['file']; ff=str(film.engine()); run=lambda *x: subprocess.run([ff,'-loglevel','error','-i',file,*x,'-'],capture_output=True).stdout
    see=run('-vf','fps=50,scale=1:1,format=gray','-f','rawvideo'); up=lambda v,t:[i/50 for i in range(1,len(v)) if v[i]>t>=v[i-1]]
    raw=array('h',run('-map','0:a:0','-ar','8000','-ac','1','-f','s16le')); game,other=spectrum(raw,1000,8000),spectrum(raw,440,8000)
    print('duração',round(film.length(file),2),'| piscadas em',up(see,140)); print('apito do jogo em',up(game,300),'pico',round(max(game or [0]))); print('apito do outro programa em',up(other,300),'pico',round(max(other or [0])))
    h=up(game,300); print('som menos imagem, em ms:',[round(1000*min((y-x for y in h),key=abs)) for x in up(see,140) if h],flush=True)
    import shutil; shutil.copy(file,f'resultado/clipe-{sys.argv[1]}.mp4')
