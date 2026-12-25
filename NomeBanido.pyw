"""Abre o Nome Banido sem janela preta. É o arquivo que o atalho usa."""
import os
import sys

here = os.path.dirname(os.path.abspath(__file__))
os.chdir(os.path.dirname(here))          # fora desta pasta: com alguém parado dentro dela, o Windows não deixa a atualização trocar
sys.path.insert(0, here)

try:
    if sys.argv[1:3] == ["--sound", "olho"]:     # o que lê as cartas do ARAM. Entra pela porta do som, que é a que o lançador já conhece
        from fita.eye import main
        main(sys.argv[3])
    elif sys.argv[1:2] == ["--sound"]:   # o processo que só grava o som não precisa do resto do app
        from fita.sound import main
        main(*sys.argv[2:5])
    else:
        from app import main
        main()
except SystemExit:
    raise
except Exception:
    import traceback
    say, home = traceback.format_exc(), os.path.dirname(here)
    if os.path.exists(os.path.join(home, "app.prova")):          # versão recém-chegada que não abriu: deixa um bilhete, e o executável volta para a anterior
        with open(os.path.join(home, "app.caiu"), "w", encoding="utf-8") as f:
            f.write(say)
    else:
        from fita.window import alert
        alert("O Nome Banido não abriu.\n\n" + say[-900:])
