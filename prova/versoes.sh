# monta versões de mentira só do app, a partir da 1.1.0: 1.1.1 boa, 1.1.2 que não abre, 1.1.3 que morre seco
set -e; mkdir -p prova/rel
python3 - <<'P'
import sys,shutil,json,compileall,py_compile,hashlib; from pathlib import Path; sys.path.insert(0,'windows'); import montar
R=Path('prova/rel'); src=Path('saida/Nome Banido/app'); base=(src.parent/'runtime'/'base.txt').read_text()
for v,bad in (('1.1.1',None),('1.1.2','raise RuntimeError("versao quebrada de proposito")\n'),('1.1.3','import os; os._exit(3)\n')):
    d=R/v/'app'; shutil.copytree(src,d,ignore=shutil.ignore_patterns('__pycache__')); f=d/'fita'/'__init__.py'; f.write_text(f.read_text().replace('"1.1.0"',f'"{v}"'))
    if bad: a=d/'app.py'; a.write_text(a.read_text('utf-8').replace('def main():\n','def main():\n    '+bad,1),'utf-8')
    compileall.compile_dir(str(d),quiet=1,ddir='app',invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
    light=montar.pack(d,d,R/v/f'app-{v}.zip'); shutil.rmtree(d)
    (R/v/'versao.json').write_text(json.dumps({'versao':v,'novidades':[f'Novidade um da {v}.','Novidade dois.'],'base':base,'app':light,'completo':{'arquivo':'nada.exe','bytes':1,'sha256':'0'*64}}),'utf-8')
    print(v,light)
P
