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
for name, url in {"arena_zh.json": CD + "cdragon/arena/zh_cn.json", "cartas_zh.json": CD + "plugins/rcp-be-lol-game-data/global/zh_cn/v1/cherry-augments.json"}.items():
    save(name, get(url))
v = json.loads(get("https://ddragon.leagueoflegends.com/api/versions.json"))[0]; print("ddragon", v)
save("dd_zh.json", get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/zh_CN/item.json"))
save("dd_runas_pt.json", get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/pt_BR/runesReforged.json"))
