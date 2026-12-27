import json, os, re, urllib.request, gzip, time
os.makedirs('saida', exist_ok=True)
def raw(u):
    for n in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=120) as r:
                b = r.read(); return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:
            print('!', u[-80:], repr(e)[:80]); time.sleep(1)
L = "https://raw.communitydragon.org/json/latest/"; G = "https://raw.communitydragon.org/latest/"
def ls(p):
    b = raw(L + p); return [x["name"] for x in json.loads(b)] if b else []
for p in ("game/pt_br/", "game/pt_br/data/", "game/pt_br/data/menu/", "game/pt_br/data/menu/pt_br/", "game/data/menu/", "game/data/menu/pt_br/"):
    print(p, ls(p)[:40])
def find(lang):
    for d in (f"game/{lang}/data/menu/{lang}/", f"game/{lang}/data/menu/en_us/", f"game/data/menu/{lang}/", f"game/{lang}/data/menu/"):
        for f in ls(d):
            if "stringtable" in f and f.endswith(".json"): return d + f
for lang in ("pt_br", "en_us"):
    p = find(lang); print(lang, p)
    if p:
        x = json.loads(raw(G + p)); e = x.get("entries") or x
        keep = {k: v for k, v in e.items() if re.search(r"cherry|augment|item_4[34]\d{4}|anvil|guest|goh|arena|statshard|bravery", k, re.I)}
        print(p, len(e), len(keep)); json.dump(keep, open(f"saida/textos_{lang}.json", "w"), ensure_ascii=False)
