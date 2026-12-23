"""Abre o app instalado em modo demo, põe os painéis em modo de arrumar e mexe no menu com o mouse de verdade."""
import ctypes,json,os,subprocess,sys,time,urllib.request
exe,port=sys.argv[1],8460; u=ctypes.windll.user32; ctypes.windll.shcore.SetProcessDpiAwareness(1)
env=dict(os.environ,FITA_DATA=os.path.join(os.environ['TEMP'],'demo')); subprocess.Popen([exe,'--demo','--port',str(port)],env=env)
def api(p,b=None):
    r=urllib.request.Request(f'http://127.0.0.1:{port}{p}',json.dumps(b).encode() if b is not None else None,{'X-Fita':'1'})
    return json.loads(urllib.request.urlopen(r,timeout=20).read())
for _ in range(120):
    try: s=api('/api/state'); break
    except OSError: time.sleep(1)
print('demo aberto, versão',s['app'],flush=True); time.sleep(12)
from PIL import ImageGrab
def shot(n): ImageGrab.grab().save(f'resultado/{n}.png')
shot('1-janela'); print('tela',u.GetSystemMetrics(0),u.GetSystemMetrics(1)); api('/api/hud',{'edit':True}); time.sleep(4); shot('2-arrumar'); print('painéis rodando:',api('/api/state')['overlay'],flush=True)
W,H=u.GetSystemMetrics(0),u.GetSystemMetrics(1); x,y=W//2-20,int(H*.012)+15
def move(a,b): u.SetCursorPos(int(a),int(b)); time.sleep(.03)
def press(a,b): move(a,b); u.mouse_event(2,0,0,0,0)
def free(): u.mouse_event(4,0,0,0,0); time.sleep(.8)
press(x,y); time.sleep(.05); free(); time.sleep(1); print('clicou no botão, menu aberto:',api('/api/overlay')['menu']); shot('3-menu-aberto')
press(x,y); 
for n in range(1,31): move(x-8*n,y+9*n)
free(); print('arrastou, ficou em:',api('/api/overlay')['pos'].get('menu')); time.sleep(1); shot('4-menu-arrastado')
press(x-240,y+270); time.sleep(.05); free(); time.sleep(1); print('clicou de novo, menu aberto:',api('/api/overlay')['menu']); shot('5-menu-fechado')
for size in (150,70):
    api('/api/settings',{'hud_size':size}); time.sleep(3); shot(f'6-tamanho-{size}'); print('tamanho',api('/api/overlay')['size'])
api('/api/settings',{'hud_size':100}); api('/api/hud',{'edit':False}); time.sleep(1)
api('/api/quit',{}); time.sleep(3); subprocess.run(['taskkill','/F','/IM','msedge.exe'],capture_output=True); print('FIM')
