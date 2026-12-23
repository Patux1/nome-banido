"""Uma janela qualquer em que a pessoa está digitando, do tamanho da tela."""
import sys, tkinter as tk
r = tk.Tk(); r.title('Digitando'); r.configure(bg='#224466'); e = tk.Entry(r, font=('Segoe UI', 40)); e.pack(pady=60, padx=60, fill='x'); r.state('zoomed'); r.lift(); r.focus_force(); e.focus_set()
def save():
    open(sys.argv[1], 'w', encoding='utf-8').write(e.get()); r.after(150, save)
save(); r.after(120000, r.destroy); r.mainloop()
