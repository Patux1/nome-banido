"""Nome antigo do app. Fica aqui só para quem ainda tem o atalho velho na área de trabalho."""
import os
import runpy

runpy.run_path(os.path.join(os.path.dirname(os.path.abspath(__file__)), "NomeBanido.pyw"), run_name="__main__")
