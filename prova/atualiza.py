"""Passa o executável por atualizações de verdade: um servidor faz o papel das Releases, e a conversa é pela mesma API que a janela usa."""
import functools,http.server,json,os,shutil,subprocess,sys,threading,time,urllib.request
from pathlib import Path
REL,EXE,DATA,PORT=Path(sys.argv[1]),sys.argv[2],Path(sys.argv[3]),8453; WINE=sys.argv[4:]            # em Wine, o comando que vem antes do .exe
pub=REL/'agora'; shutil.rmtree(pub,ignore_errors=True); pub.mkdir()
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*a): pass
threading.Thread(target=http.server.ThreadingHTTPServer(('127.0.0.1',8470),functools.partial(Q,directory=str(pub))).serve_forever,daemon=True).start()
def publish(v):
    for f in pub.iterdir(): f.unlink()
    for f in (REL/v).iterdir(): shutil.copy(f,pub)
def api(p,b=None,t=5):
    r=urllib.request.Request(f'http://127.0.0.1:{PORT}{p}',json.dumps(b).encode() if b is not None else None,{'X-Fita':'1'})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(r,timeout=t) as x: return json.loads(x.read())
def wait(what,sec=60):
    t=time.time()
    while time.time()-t<sec:
        try:
            s=api('/api/state')
            if what(s): return s,round(time.time()-t,1)
        except OSError: pass
        time.sleep(.2)
    raise SystemExit(f'FALHOU: esperei {sec}s')
def start():
    if WINE: return subprocess.Popen(['sh','-c','wine "$0" --no-browser --port 8453 2>&1 | cat >> "$1"',EXE,str(DATA/'saida.txt')],env=ENV)
    return subprocess.Popen([EXE,'--no-browser','--port',str(PORT)],env=ENV)
ENV={k:v for k,v in os.environ.items() if not WINE or k in ('PATH','HOME','LANG','WINEPREFIX','WINEDEBUG','DISPLAY','WINEDLLOVERRIDES','FITA_DATA','FITA_UPDATE')}; up=lambda s:s['update']; here=Path(os.environ.get('INST') or Path(EXE).parent); side=lambda: sorted(p.name for p in here.iterdir() if p.name.startswith('app'))
start(); s,t=wait(lambda s:True); print('abriu a',s['app'],'em',t,'s; atualiza:',up(s)['able'],'; ao lado:',side())
time.sleep(1); print('sem versão publicada:',api('/api/update',{'check':True},40)['state'],'| erro',api('/api/state')['update']['error'])
publish('1.1.1'); r=api('/api/update',{'check':True},60); print('publiquei a 1.1.1:',r['state'],r['version'],r['notes'],'; ao lado:',side())
t0=time.time(); print('cliquei em atualizar:',api('/api/update',{'go':True})['state']); s,t=wait(lambda s:s['app']=='1.1.1'); print('virou',s['app'],'em',round(time.time()-t0,1),'s; aviso:',up(s)['note'])
time.sleep(3); print('ao lado depois:',side()); api('/api/update',{'seen':True}); print('fechei o aviso:',api('/api/state')['update']['note'],'; procura de novo:',api('/api/update',{'check':True},40)['state'])
publish('1.1.2'); print('publiquei a 1.1.2, quebrada:',api('/api/update',{'check':True},60)['state']); t0=time.time(); api('/api/update',{'go':True}); time.sleep(2); s,t=wait(lambda s:up(s)['note']); print('voltou para a',s['app'],'em',round(time.time()-t0,1),'s; aviso:',up(s)['note']); time.sleep(3)
print('ao lado:',side(),'; oferece ela de novo?',api('/api/update',{'check':True},40)['state'])
publish('1.1.3'); print('publiquei a 1.1.3, que morre seco:',api('/api/update',{'check':True},60)['state']); api('/api/update',{'go':True}); time.sleep(6)
for n in range(1,4):
    start(); time.sleep(4)
    try: s=api('/api/state'); print(f'abri na mão {n} vez(es): abriu a',s['app'],'; aviso:',up(s)['note']); break
    except OSError: print(f'abri na mão {n} vez(es): não abriu; ao lado:',side())
time.sleep(3); print('ao lado no fim:',side()); m=api('/api/state')['mine']; print('banco segue lá:',m is not None); api('/api/quit',{}); time.sleep(3); print('FIM')
