# o que a Arena de hoje oferece de verdade: cartas, itens das bigornas e a lista de itens do mapa, direto dos arquivos do jogo
import json, os, re, urllib.request, gzip, time
from collections import Counter
os.makedirs('saida', exist_ok=True)
CD = "https://raw.communitydragon.org/latest/"
def get(u, raw=False):
    for n in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=90) as r:
                b = r.read()
                b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
                return b if raw else json.loads(b)
        except Exception as e:
            print('!', u.split('/latest/')[-1], repr(e)[:120]); time.sleep(3)
print('versao', get(CD + "content-metadata.json"))
aug = get(CD + "cdragon/arena/pt_br.json")["augments"]; en = {x["id"]: x for x in get(CD + "cdragon/arena/en_us.json")["augments"]}
print('arena.json', len(aug), Counter(x["rarity"] for x in aug), sorted(aug[0]))
cherry = get(CD + "plugins/rcp-be-lol-game-data/global/default/v1/cherry-augments.json"); print('cherry', len(cherry), sorted(cherry[0]))
json.dump({"arena": [{k: x.get(k) for k in ("id", "apiName", "name", "rarity", "desc", "tooltip")} | {"en": (en.get(x["id"]) or {}).get("name"), "desc_en": (en.get(x["id"]) or {}).get("desc")} for x in aug], "cherry": cherry}, open('saida/cartas.json', 'w'), ensure_ascii=False, indent=0)
items = get(CD + "plugins/rcp-be-lol-game-data/global/pt_br/v1/items.json"); print('itens', len(items), sorted(items[0]))
json.dump(items, open('saida/itens_cd.json', 'w'), ensure_ascii=False)
def listing(path):
    try: return get("https://raw.communitydragon.org/json/latest/" + path)
    except Exception as e: print('lista', path, repr(e)[:80])
for p in ("game/data/maps/shipping/map30/", "game/maps/shipping/map30/", "game/data/maps/shipping/"):
    l = listing(p); print(p, [x["name"] for x in l][:60] if l else l)
m = get(CD + "game/data/maps/shipping/map30/map30.bin.json")
print('map30', type(m).__name__, len(m) if m else None)
if m:
    json.dump(m, open('saida/map30.json', 'w'))
    print(Counter(v.get("__type") for v in m.values() if isinstance(v, dict)).most_common(60))
    text = json.dumps(m)
    print('tamanho', len(text), 'Augment', len(re.findall('ugment', text)), sorted(set(re.findall(r'"[^"]*ugment[^"]*"', text)))[:80])
