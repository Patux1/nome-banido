"""Monta o executável do Windows, o instalador, a versão portátil e o que a atualização de dentro do app baixa. Roda no Linux:

    apt install gcc-mingw-w64-x86-64 nsis
    python3.13 windows/montar.py --python PASTA_DO_PYTHON_DO_WINDOWS --ffmpeg CAMINHO_DO_FFMPEG.EXE --repo DONO/NOME --saida PASTA

Quem faz isso a cada versão é o GitHub, em .github/workflows/publicar.yml. O --repo é de onde o app instalado procura versão nova.

O Python do Windows é o "standalone" da Astral (python-build-standalone), a mesma distribuição que o uv instala.
O Python que roda este arquivo precisa ser da mesma versão (3.13), porque é ele que compila a biblioteca padrão.
O FFmpeg é o "essentials" do gyan.dev, sem mudança nenhuma. É ele que grava a partida e corta os clipes. Precisa ser da versão 8 em diante, por causa do gfxcapture.
"""
import argparse
import compileall
import hashlib
import json
import py_compile
import re
import shutil
import subprocess
import sys
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
# o que o app usa de código nativo, com as bibliotecas de que cada um depende
NATIVE = ("_ctypes _hashlib _socket _sqlite3 _ssl _tkinter select unicodedata _bz2 _lzma _queue _uuid _wmi".split(),
          "libcrypto-3-x64 libffi-8 libssl-3-x64 sqlite3 tcl86t tk86t".split())
# pedaços da biblioteca padrão que o app não usa: ferramenta de quem programa, e-mail, XML, asyncio
SKIP = set("""test tests unittest idlelib ensurepip lib2to3 pydoc_data turtledemo venv site-packages __pycache__ _pyrepl asyncio multiprocessing xml xmlrpc
    curses wsgiref dbm tomllib turtle.py pydoc.py pdb.py doctest.py optparse.py pickletools.py _pyio.py mailbox.py imaplib.py smtplib.py poplib.py ftplib.py
    decimal.py _pydecimal.py statistics.py fractions.py plistlib.py cProfile.py profile.py pstats.py trace.py modulefinder.py zipapp.py wave.py""".split())
README = """Nome Banido {v}

Abra o NomeBanido.exe. Não precisa instalar o Python nem mais nada.

Deixe o cliente do LoL aberto e conectado: o app encontra a sua conta sozinho.
O seu histórico e os seus ajustes ficam em %LOCALAPPDATA%\\Fita, fora desta pasta. Atualizar ou apagar o app não mexe neles.
Quando sai versão nova, o app avisa e se atualiza com um clique.

Nome Banido não é endossado pela Riot Games e não reflete as visões ou opiniões da Riot Games nem de ninguém oficialmente envolvido na
produção ou no gerenciamento das propriedades da Riot Games. Riot Games e todas as propriedades associadas são marcas comerciais ou
marcas registradas da Riot Games, Inc.

O arquivo não tem assinatura digital paga, então na primeira vez o Windows pode avisar que não conhece o programa.
Em "Mais informações" aparece o botão "Executar assim mesmo".

Dados inventados, sem abrir o jogo:  NomeBanido.exe --demo
"""


NOTES = """{news}

**Já tem o Nome Banido 1.1.0 ou mais novo?** Não baixe nada: o app avisa e se atualiza com um clique.

**Primeira vez?** Baixe o `NomeBanido-Instalador-{v}.exe` e abra. Se preferir sem instalar, o `NomeBanido-portatil-{v}.zip` é a mesma coisa em uma pasta. O programa não tem assinatura digital paga, então o Windows pode dizer que não conhece ele: clique em **Mais informações** e em **Executar assim mesmo**.

Os arquivos `app-{v}.zip` e `versao.json` são os que o próprio app baixa para se atualizar.
"""
FFMPEG = """Este aplicativo leva junto o FFmpeg, que grava a partida e corta os clipes.

Programa: ffmpeg.exe, versão {v}
O que é: compilação "essentials" do gyan.dev, sem nenhuma mudança
Licença: GNU General Public License, versão 3, copiada abaixo
Código-fonte: https://ffmpeg.org/download.html e https://www.gyan.dev/ffmpeg/builds/

O FFmpeg é um programa separado, que o app só executa. Dá para trocar este arquivo por outra compilação do FFmpeg quando quiser.

"""


def run(*cmd, cwd=None):
    subprocess.run([str(c) for c in cmd], check=True, cwd=cwd)


def stdlib(src, out):
    """Biblioteca padrão compilada dentro de um .zip, que o Python lê direto. Sem compressão aqui: abre mais rápido, e o instalador comprime melhor."""
    n = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for f in sorted(src.rglob("*.py")):
            rel = f.relative_to(src)
            if SKIP & set(rel.parts):
                continue
            pyc = out.with_name("tmp.pyc")
            py_compile.compile(str(f), str(pyc), dfile=str(rel), doraise=True, invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
            z.writestr(zipfile.ZipInfo(rel.with_suffix(".pyc").as_posix(), (2026, 1, 1, 0, 0, 0)), pyc.read_bytes())
            n += 1
        out.with_name("tmp.pyc").unlink()
    return n


def news(ver):
    """As novidades desta versão, uma por item, tiradas de NOVIDADES.md."""
    m = re.search(rf"(?ms)^## {re.escape(ver)}\s*$(.*?)(?=^## |\Z)", (ROOT / "NOVIDADES.md").read_text("utf-8"))
    return re.findall(r"(?m)^- (.+)$", m.group(1)) if m else []


def pack(folder, root, out):
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for f in sorted(folder.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(root))
    return {"arquivo": out.name, "bytes": out.stat().st_size, "sha256": hashlib.sha256(out.read_bytes()).hexdigest()}


def main():
    a = argparse.ArgumentParser()
    a.add_argument("--python", required=True, type=Path)
    a.add_argument("--ffmpeg", required=True, type=Path)
    a.add_argument("--gpl", type=Path, default=Path("/usr/share/common-licenses/GPL-3"), help="o texto da licença do FFmpeg")
    a.add_argument("--repo", default="", help="dono/nome do repositório de onde o app procura versão nova")
    a.add_argument("--saida", required=True, type=Path)
    a = a.parse_args()
    a.saida, a.python, a.ffmpeg = a.saida.resolve(), a.python.resolve(), a.ffmpeg.resolve()      # os comandos rodam em outra pasta
    ver = re.search(r'__version__ = "([\d.]+)"', (ROOT / "fita" / "__init__.py").read_text("utf-8")).group(1)
    if sys.version_info[:2] != (3, 13):
        sys.exit("Roda com o Python 3.13, o mesmo que vai dentro do executável.")
    a.saida.mkdir(parents=True, exist_ok=True)
    out = a.saida / "Nome Banido"
    shutil.rmtree(out, ignore_errors=True)
    rt, app = out / "runtime", out / "app"
    rt.mkdir(parents=True)

    # o executável
    num = ",".join((ver.split(".") + ["0"] * 4)[:4])
    res = a.saida / "lancador.res"
    run("x86_64-w64-mingw32-windres", "-O", "coff", f"-DVERSAO_NUM={num}", f'-DVERSAO=\\"{ver}\\"', "lancador.rc", res, cwd=HERE)
    run("x86_64-w64-mingw32-gcc", "-municode", "-mwindows", "-O2", "-Wall", "-Wextra", "-s", "-o", out / "NomeBanido.exe", HERE / "lancador.c", res)
    res.unlink()

    # o Python que vai junto
    for f in ("python313.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        shutil.copy2(a.python / f, rt / f)
    for n in NATIVE[0]:
        shutil.copy2(a.python / "DLLs" / f"{n}.pyd", rt)
    for n in NATIVE[1]:
        shutil.copy2(a.python / "DLLs" / f"{n}.dll", rt)
    count = stdlib(a.python / "Lib", rt / "python313.zip")
    # com este arquivo o Python fica isolado: só enxerga estas três pastas, e ignora variáveis e pacotes do PC
    (rt / "python313._pth").write_text("python313.zip\n.\n..\\app\n", "ascii")
    lazy = shutil.ignore_patterns("tzdata", "msgs", "demos", "images", "*.sh", "nmake")
    for n in ("tcl8.6", "tk8.6", "tcl8"):
        shutil.copytree(a.python / "tcl" / n, rt / "tcl" / n, ignore=lazy)
    shutil.copy2(a.python / "LICENSE.txt", rt / "LICENCA-Python.txt")

    # quem grava as partidas
    shutil.copy2(a.ffmpeg, rt / "ffmpeg.exe")
    num = re.search(rb"ffmpeg version ([\w.-]+)|(\d+\.\d+(?:\.\d+)?-essentials_build-www\.gyan\.dev)", a.ffmpeg.read_bytes())
    num = (num.group(1) or num.group(2)).decode() if num else "do gyan.dev"
    # tudo que não é o app. Se isto não mudou de uma versão para a outra, a atualização baixa só o app. Conta o que entra, não os bytes de saída, que mudam a cada montagem
    py = (a.python / "python313.dll").read_bytes()
    parts = [num.encode(), hashlib.sha256(py).digest(), repr((NATIVE, sorted(SKIP))).encode(), *((HERE / f).read_bytes().replace(b"\r\n", b"\n") for f in ("lancador.c", "lancador.rc", "lancador.manifest"))]
    base = hashlib.sha256(b"|".join(hashlib.sha256(p).digest() for p in parts)).hexdigest()[:16]
    (rt / "base.txt").write_text(base, "ascii")
    (rt / "LICENCA-FFmpeg.txt").write_text(FFMPEG.format(v=num) + a.gpl.read_text("utf-8"), "utf-8", newline="\r\n")

    # o app
    app.mkdir()
    for f in ("app.py", "NomeBanido.pyw"):
        shutil.copy2(ROOT / f, app / f)
    for d in ("fita", "web"):
        shutil.copytree(ROOT / d, app / d, ignore=shutil.ignore_patterns("__pycache__", "fita.ico"))
    if a.repo:
        (app / "fita" / "origem.txt").write_text(a.repo, "ascii")
    compileall.compile_dir(str(app), quiet=1, ddir="app", invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    (out / "LEIA-ME.txt").write_text(README.format(v=ver), "utf-8-sig", newline="\r\n")

    # instalador e portátil
    setup = a.saida / f"NomeBanido-Instalador-{ver}.exe"
    run("makensis", "-V2", "-INPUTCHARSET", "UTF8", f"-DVERSAO={ver}", f"-DPASTA={out}", f"-DSAIDA={setup}", HERE / "instalador.nsi", cwd=HERE)
    port = a.saida / f"NomeBanido-portatil-{ver}.zip"
    pack(out, a.saida, port)

    # o que o app instalado lê e baixa para se atualizar
    raw = setup.read_bytes()
    light, l = pack(app, app, a.saida / f"app-{ver}.zip"), news(ver)
    (a.saida / "versao.json").write_text(json.dumps({"versao": ver, "data": time.strftime("%Y-%m-%d"), "novidades": l, "base": base, "app": light,
                                                     "completo": {"arquivo": setup.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}}, ensure_ascii=False, indent=1), "utf-8")
    (a.saida / "notas.md").write_text(NOTES.format(v=ver, news="\n".join(f"- {x}" for x in l)), "utf-8")
    size = lambda p: f"{sum(x.stat().st_size for x in p.rglob('*') if x.is_file()) / 1e6:.1f} MB" if p.is_dir() else f"{p.stat().st_size / 1e6:.1f} MB"
    print(f"{ver}: {count} módulos da biblioteca padrão; pasta {size(out)}, instalador {size(setup)}, portátil {size(port)}, só o app {light['bytes'] / 1e6:.1f} MB; base {base}; {len(l)} novidades")


if __name__ == "__main__":
    main()
