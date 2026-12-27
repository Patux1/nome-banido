"""Pergunta ao servidor MCP oficial do OP.GG o que ele tem de Arena e de ARAM: Desordem. Só dados de campeão, carta e item: nada de jogador."""
import json, os, time, urllib.error, urllib.request
URL = "https://mcp-api.op.gg/mcp"
os.makedirs("saida", exist_ok=True)

def rpc(method, params=None, n=0):
    b = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    q = urllib.request.Request(URL, b, {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": "NomeBanido"})
    try:
        with urllib.request.urlopen(q, timeout=60) as r: t = r.read().decode()
    except urllib.error.HTTPError as e:
        t = e.read().decode()[:2000]
        if e.code in (429, 502, 503) and n < 4: time.sleep(8 * (n + 1)); return rpc(method, params, n + 1)
        return {"http": e.code, "text": t}
    if t.startswith("event") or "\ndata:" in t or t.startswith("data:"): t = next(l[5:] for l in t.splitlines() if l.startswith("data:"))
    return json.loads(t)

def tool(name, **a):
    d = rpc("tools/call", {"name": name, "arguments": a}); time.sleep(.6)
    r = d.get("result") or d
    return "\n".join(c.get("text", "") for c in r.get("content", [])) if isinstance(r, dict) and "content" in r else json.dumps(r)

tools, cur = [], None
while True:
    d = rpc("tools/list", {"cursor": cur} if cur else {})
    if "result" not in d: print("lista falhou", d); break
    tools += d["result"]["tools"]; cur = d["result"].get("nextCursor")
    if not cur: break
json.dump(tools, open("saida/tools.json", "w"), ensure_ascii=False, indent=1)
print(len(tools), "ferramentas:", [t["name"] for t in tools])
for t in tools:
    s = json.dumps(t, ensure_ascii=False)
    if any(w in s.lower() for w in ("arena", "aram", "augment", "prism", "cherry", "mayhem")) and t["name"].startswith("lol"):
        print("\n=====", t["name"], "\n", t.get("description", "")[:3000], "\n", json.dumps(t.get("inputSchema"), ensure_ascii=False)[:6000])
