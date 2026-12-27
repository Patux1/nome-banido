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

import re
L = tool("lol_list_lane_meta_champions", position="all", lang="en_US", desired_output_fields=[f"data.positions.{k}[].{{champion,play}}" for k in ("top", "jungle", "mid", "adc", "support")])
print(L[:600])
D = json.loads(get(f"https://ddragon.leagueoflegends.com/cdn/{json.loads(get('https://ddragon.leagueoflegends.com/api/versions.json'))[0]}/data/en_US/champion.json"))["data"]
slug = lambda n: re.sub(r"[^A-Z0-9]+", "_", n.upper().replace("'", "").replace(".", "")).strip("_")
def one(c):
    tags = c["tags"]; order = {"Marksman": ("adc", "mid", "jungle"), "Support": ("support", "mid"), "Mage": ("mid", "support", "top"), "Assassin": ("mid", "jungle", "top"), "Fighter": ("top", "jungle", "mid"), "Tank": ("top", "support", "jungle")}[tags[0]]
    for pos in (*order, "top", "jungle", "mid", "adc", "support"):
        r = tool("lol_get_champion_analysis", champion=slug(c["name"]), position=pos, game_mode="ranked", lang="en_US", desired_output_fields=["data.skill_combos[].{name,video_url}"])
        l = re.findall(r'SkillCombo\("((?:[^"\\\\]|\\\\.)*)",\s*"?([^")]*)', r)
        if l: return c["id"], l
    return c["id"], r[:200]
with ThreadPoolExecutor(3) as ex: out = dict(ex.map(one, D.values()))
print(sum(isinstance(v, list) for v in out.values()), "com combos de", len(out))
save("combos.json", json.dumps(out, ensure_ascii=False))
