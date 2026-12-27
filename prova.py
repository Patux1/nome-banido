import json, os, re, urllib.request, gzip, time
from collections import Counter
os.makedirs('saida', exist_ok=True)
def get(u):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=90) as r:
                b = r.read(); b = gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
                return json.loads(b)
        except Exception as e:
            print('!', u.split('/latest/')[-1], repr(e)[:100]); time.sleep(2)
            if '404' in repr(e): return None
L = "https://raw.communitydragon.org/json/latest/"; G = "https://raw.communitydragon.org/latest/"
def walk(p, deep=2):
    l = get(L + p) or []
    print(p, [(x["name"], x.get("size")) for x in l][:80])
    return l
for p in ("game/", "game/maps/", "game/data/maps/", "game/maps/modespecificdata/", "game/data/maps/modespecificdata/", "game/maps/shipping/", "game/maps/shipping/common/", "game/data/maps/shipping/common/"):
    walk(p)
for p in ("game/maps/modespecificdata/cherry.bin.json", "game/data/maps/modespecificdata/cherry.bin.json", "game/maps/modespecificdata/kiwi.bin.json", "game/maps/modespecificdata/augments.bin.json"):
    x = get(G + p)
    if x:
        json.dump(x, open('saida/' + p.split('/')[-1], 'w')); print(p, len(x), Counter(v.get("__type") for v in x.values() if isinstance(v, dict)).most_common(12))
