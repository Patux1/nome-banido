import json, os, re, urllib.request, gzip, time
from concurrent.futures import ThreadPoolExecutor
os.makedirs('saida', exist_ok=True)
def raw(u):
    for n in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "NomeBanido", "Accept-Encoding": "gzip"}), timeout=120) as r:
                b = r.read(); return gzip.decompress(b) if r.headers.get("Content-Encoding") == "gzip" else b
        except Exception as e:
            if n == 2: print('!', u[-90:], repr(e)[:80])
            time.sleep(1)
L = "https://raw.communitydragon.org/json/latest/"; G = "https://raw.communitydragon.org/latest/"
def ls(p):
    b = raw(L + p); return json.loads(b) if b else []
tree = []
def walk(p, deep=0):
    for x in ls(p):
        if x["type"] == "directory":
            if deep < 7 and not re.search(r"tft|cherry|jade|strawberry|kiwi|brawl|armory", x["name"], re.I):
                walk(p + x["name"] + "/", deep + 1)
        else:
            tree.append((p + x["name"], x.get("size")))
walk("game/clientstates/")
json.dump(tree, open("saida/arvore.json", "w"))
print(len(tree))
want = [p for p, s in tree if re.search(r"scoreboard|loadingscreen|playerframe|abilit|inventor|spell|item|gold|hud|frame", p, re.I) and p.endswith(".json")]
print(len(want), want[:60])
os.makedirs("saida/ui", exist_ok=True)
def get(p):
    b = raw(G + p)
    if b:
        open("saida/ui/" + p.replace("game/clientstates/", "").replace("/", "__"), "wb").write(b)
        return len(b)
    return 0
with ThreadPoolExecutor(8) as ex:
    print(sum(ex.map(get, want)))
for p, s in tree[:400]:
    print(p, s)
