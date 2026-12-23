"""Finge ser o jogo: janela com o nome do LoL que pisca e apita no começo de cada segundo. Com 'outro', é só um programa apitando em outro tom, como o Discord."""
import math,struct,sys,tempfile,os,time,wave,winsound,ctypes
def tone(hz):
    f=os.path.join(tempfile.mkdtemp(),'t.wav')
    with wave.open(f,'wb') as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b''.join(struct.pack('<hh',*(int(9000*math.sin(2*math.pi*hz*i/48000)),)*2) for i in range(12000)))
    return f
if sys.argv[1]=='outro':
    f=tone(440)
    while True: time.sleep((1.5-time.time()%1)%1 or 1); winsound.PlaySound(f,winsound.SND_FILENAME|winsound.SND_ASYNC); time.sleep(.3)
try: ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception: pass
import tkinter as tk
f=tone(1000); r=tk.Tk(); r.title('League of Legends (TM) Client'); r.geometry('960x540+20+20'); c=tk.Canvas(r,bg='#303848',highlightthickness=0); c.pack(fill='both',expand=True)
def tick():
    on=time.time()%1<.25; now=int(time.time())
    if on and tick.last!=now: tick.last=now; winsound.PlaySound(f,winsound.SND_FILENAME|winsound.SND_ASYNC)
    c.config(bg='white' if on else '#303848'); r.after(4,tick)
def front(): r.attributes('-topmost',True); r.lift(); r.focus_force(); r.after(1500,front)
front(); tick.last=0; tick(); r.mainloop()
