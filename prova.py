"""Fontes de tier: o que o servidor MCP oficial do OP.GG e o CommunityDragon têm de Arena e de ARAM: Desordem. Só campeão, carta e item: nada de jogador."""
import gzip, json, os, time, urllib.error, urllib.request
from concurrent.futures import ThreadPoolExecutor
URL = "https://mcp-api.op.gg/mcp"
os.makedirs("saida", exist_ok=True)

def get(url, n=0):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "NomeBanido"}), timeout=60) as r: return r.read()
    except (urllib.error.URLError, OSError) as e:
        if getattr(e, "code", 0) == 404 or n > 3: print("falhou", url, e); return b""
        time.sleep(3 * (n + 1)); return get(url, n + 1)

def rpc(method, params=None, n=0):
    b = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    q = urllib.request.Request(URL, b, {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": "NomeBanido"})
    try:
        with urllib.request.urlopen(q, timeout=60) as r: t = r.read().decode()
    except (urllib.error.URLError, OSError) as e:
        if n < 5: time.sleep(6 * (n + 1)); return rpc(method, params, n + 1)
        return {"erro": str(e)}
    if "data:" in t[:200] and not t.lstrip().startswith("{"): t = next(l[5:] for l in t.splitlines() if l.startswith("data:"))
    return json.loads(t)

def tool(name, **a):
    d = rpc("tools/call", {"name": name, "arguments": a}); r = d.get("result") or d
    return "\n".join(c.get("text", "") for c in r.get("content", [])) if isinstance(r, dict) and "content" in r else json.dumps(r)

def save(name, data):
    data = data if isinstance(data, bytes) else data.encode()
    open("saida/" + name + ".gz", "wb").write(gzip.compress(data, 9)); print(name, len(data), "bytes")

CD = "https://raw.communitydragon.org/latest/"
for name, url in {"arena_en.json": CD + "cdragon/arena/en_us.json", "arena_pt.json": CD + "cdragon/arena/pt_br.json", "listas.json": CD + "plugins/rcp-be-lol-game-data/global/default/v1/augment-lists.json",
                  "cartas_en.json": CD + "plugins/rcp-be-lol-game-data/global/default/v1/cherry-augments.json", "cartas_pt.json": CD + "plugins/rcp-be-lol-game-data/global/pt_br/v1/cherry-augments.json",
                  "itens_en.json": CD + "plugins/rcp-be-lol-game-data/global/default/v1/items.json", "itens_pt.json": CD + "plugins/rcp-be-lol-game-data/global/pt_br/v1/items.json",
                  "filas_pt.json": CD + "plugins/rcp-be-lol-game-data/global/pt_br/v1/queues.json", "resumo.json": CD + "plugins/rcp-be-lol-game-data/global/default/v1/champion-summary.json"}.items():
    save(name, get(url))
v = json.loads(get("https://ddragon.leagueoflegends.com/api/versions.json"))[0]; print("ddragon", v)
for lang in ("pt_BR", "en_US"): save(f"dd_{lang}.json", get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/{lang}/item.json"))
save("dd_campeoes.json", get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/en_US/championFull.json"))
save("opgg_itens_arena.txt", tool("lol_list_items", lang="pt_BR", map="ARENA_MAP_1"))
ids = sorted(int(i) for i in json.loads(get("https://raw.githubusercontent.com/czgreat/aramhex-data/main/patches/16.24/normal/heroes.json")))
F = ["champion_id", "data.augments[].{id,performance,popular,tier}"]
first = tool("lol_list_aram_augments", champion_id=104, lang="en_US", desired_output_fields=F); print("Graves:", first[:1500])
with ThreadPoolExecutor(3) as p: out = dict(zip(ids, p.map(lambda i: tool("lol_list_aram_augments", champion_id=i, lang="en_US", desired_output_fields=F), ids)))
save("opgg_cartas.json", json.dumps(out)); print(len(out), "campeões,", sum("performance" in t or "(" in t for t in out.values()), "com resposta")
