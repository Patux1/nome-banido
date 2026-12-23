"""Com a janela de verdade (Edge): a versão nova tem que herdar a mesma janela, e o aviso tem que aparecer nela."""
import ctypes,os,sys,time
src=open('prova/atualiza.py',encoding='utf-8').read().split("start(); s,t=wait")[0]; exec(src)
from PIL import ImageGrab
from ctypes import wintypes as w
u=ctypes.windll.user32
def wins():
    out=[]
    @ctypes.WINFUNCTYPE(ctypes.c_int,w.HWND,w.LPARAM)
    def f(h,_):
        b=ctypes.create_unicode_buffer(200); u.GetWindowTextW(h,b,200)
        if u.IsWindowVisible(h) and 'Nome Banido' in b.value: out.append((h,b.value))
        return 1
    u.EnumWindows(f,0); return out
def shot(n): ImageGrab.grab().save(f'resultado/{n}.png')
subprocess.Popen([EXE,'--port',str(PORT)],env=ENV); s,t=wait(lambda s:True); time.sleep(14); print('versão',s['app'],'janela:',wins(),'| com janela própria:',api('/api/state')['windowed'],flush=True); shot('6-antes')
publish('1.1.1'); print('publiquei:',api('/api/update',{'check':True},60)['state']); time.sleep(8); shot('7-aviso')
old=wins(); t0=time.time(); api('/api/update',{'go':True}); s,t=wait(lambda s:s['app']=='1.1.1'); print('virou',s['app'],'em',round(time.time()-t0,1),'s',flush=True); time.sleep(12); shot('8-depois')
print('janela depois:',wins(),'| a mesma:',[h for h,_ in old]==[h for h,_ in wins()],'| com janela própria:',api('/api/state')['windowed'],flush=True)
for h,_ in wins(): u.PostMessageW(h,0x10,0,0)
time.sleep(16)
try: api('/api/state'); print('FALHOU: fechei a janela e o app continuou aberto')
except OSError: print('fechei a janela, e o app fechou junto')
print('FIM')
