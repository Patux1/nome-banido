import json, os, re, urllib.request, gzip, time
os.makedirs('saida', exist_ok=True)
def get(u):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=120) as r:
                b = r.read(); b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
                return json.loads(b)
        except Exception as e:
            print('!', u[-70:], repr(e)[:100]); time.sleep(2)
G = "https://raw.communitydragon.org/latest/game/"
for lang in ("pt_br", "en_us"):
    for p in (f"{lang}/data/menu/{lang}/lol.stringtable.json", f"data/menu/{lang}/lol.stringtable.json", f"{lang}/data/menu/main_{lang}.stringtable.json"):
        x = get(G + p)
        if x:
            e = x.get("entries") or x
            keep = {k: v for k, v in e.items() if re.search(r"cherry|augment|item_4[34]\d{4}|item_2[26]\d{4}|anvil|guest|goh|arena|statshard|bravery|kiwi", k, re.I)}
            print(p, len(e), len(keep)); json.dump(keep, open(f"saida/textos_{lang}.json", "w"), ensure_ascii=False); break
x = get(G + "maps/modespecificdata/statanvils.bin.json")
if x: json.dump(x, open("saida/statanvils.json", "w"))
