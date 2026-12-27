"""Modos de jogo: o que o servidor MCP oficial do OP.GG aceita por modo, e o que o CommunityDragon diz dos mapas e modos. Só campeão, item e modo: nada de jogador."""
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

t = rpc("tools/list"); save("ferramentas.json", json.dumps(t, ensure_ascii=False))
G = "https://raw.communitydragon.org/latest/plugins/rcp-be-lol-game-data/global/"
for name, url in {"mapas_pt.json": G + "pt_br/v1/maps.json", "mapas.json": G + "default/v1/maps.json", "augments_kiwi.json": G + "default/v1/cherry-augments.json"}.items():
    save(name, get(url))
v = json.loads(get("https://ddragon.leagueoflegends.com/api/versions.json"))[0]; print("ddragon", v)
save("dd_mapas.json", get(f"https://ddragon.leagueoflegends.com/cdn/{v}/data/pt_BR/map.json"))
modes = ["ranked", "flex", "urf", "aram", "aram_mayhem", "mayhem", "kiwi", "nexus_blitz", "arena", "one_for_all", "normal", "quickplay", "swiftplay", "ultbook", "brawl", "classic", "jade", "league_classic"]
out = {}
for m in modes:
    out[m] = tool("lol_get_champion_analysis", champion="ANNIE", position="mid", game_mode=m, lang="en_US", desired_output_fields=["data.summary.average_stats.{play,win_rate,pick_rate}", "data.core_items.{ids[],play,win}"])[:3000]
    print(m, out[m][:160].replace("\n", " "))
save("opgg_modos.json", json.dumps(out, ensure_ascii=False))
