"""Seu perfil e suas partidas, direto do cliente do LoL aberto no seu PC. Sem chave.

O cliente abre uma API local (a LCU) e guarda porta e senha num arquivo chamado
lockfile. A gente lê invocador, elo, maestria, histórico, linha do tempo e a seleção
de campeões. E escreve só isto: uma página de runas e um conjunto de itens, sempre com nome começando em
"Nome Banido", e, quando você clica, os feitiços, o campeão, o ban e a resposta da fila. Nunca escolhe, bane nem aceita sozinho.
A Riot tolera isso mas não dá suporte, então um patch pode mudar alguma coisa.
"""
import base64
import json
import os
import re
import ssl
import string
import sys
import time
import uuid
import urllib.error
import urllib.request
from itertools import permutations
from pathlib import Path

from . import modes
from .extract import ROLES, cs_of, frame_at
from .static import SUPPORT_FINAL
from .tracks import LANES, lane_distance

SMITE = 11
BRAND = "Nome Banido"
OURS = (BRAND, "Fita: ")                  # o segundo é o nome antigo: o que ele deixou no cliente sai na próxima build
_ctx = ssl.create_default_context()      # certificado próprio do cliente: exceção só para 127.0.0.1
_ctx.check_hostname = False
_ctx.verify_mode = ssl.CERT_NONE


class ClientError(RuntimeError):
    pass


class ClientClosed(ClientError):
    def __init__(self):
        super().__init__("O cliente do LoL está fechado. Abra o cliente e faça login: as suas partidas chegam sozinhas.")


def install_dirs(custom=""):
    """Onde o LoL pode estar instalado, do mais certo para o mais chute."""
    out = [custom] if custom else []
    if sys.platform == "win32":
        base = Path(os.environ.get("ProgramData", r"C:\ProgramData")) / "Riot Games"
        try:
            text = (base / "Metadata" / "league_of_legends.live" / "league_of_legends.live.product_settings.yaml").read_text("utf-8")
            m = re.search(r'product_install_full_path:\s*"?([^"\r\n]+)"?', text)
            if m:
                out.append(m.group(1).strip())
        except OSError:
            pass
        try:
            data = json.loads((base / "RiotClientInstalls.json").read_text("utf-8"))
            out += [p for p in data.get("associated_client", {}) if "league" in p.lower()]
        except (OSError, ValueError, AttributeError):
            pass
        out += [rf"{d}:\Riot Games\League of Legends" for d in string.ascii_uppercase[2:]]
    elif sys.platform == "darwin":
        out.append("/Applications/League of Legends.app/Contents/LoL")
    seen = []
    for p in out:
        if p not in seen:
            seen.append(p)
    return [Path(p) for p in seen]


class Client:
    pause = .25                              # folga entre pedidos

    def __init__(self, get_dir=lambda: ""):
        self.get_dir = get_dir

    def _lock(self):
        for d in install_dirs(self.get_dir()):
            try:
                # formato: LeagueClient:PID:PORTA:SENHA:https
                parts = (d / "lockfile").read_text("utf-8").strip().split(":")
                if len(parts) == 5:
                    return parts[4], int(parts[2]), parts[3]
            except (OSError, ValueError):
                continue
        raise ClientClosed()

    def request(self, method, path, body=None):
        proto, port, token = self._lock()
        head = {"Accept": "application/json", "Authorization": "Basic " + base64.b64encode(f"riot:{token}".encode()).decode()}
        data = None
        if body is not None:
            data, head["Content-Type"] = json.dumps(body).encode(), "application/json"
        req = urllib.request.Request(f"{proto}://127.0.0.1:{port}{path}", data, head, method=method)
        op = urllib.request.build_opener(urllib.request.ProxyHandler({}), urllib.request.HTTPSHandler(context=_ctx))
        try:
            with op.open(req, timeout=20) as r:
                raw = r.read()
                return json.loads(raw) if raw.strip() else None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise ClientError("not-found") from None
            raise ClientError(f"O cliente do LoL respondeu com erro {e.code}. Se você acabou de abrir, espere carregar e tente de novo.") from None
        except (urllib.error.URLError, OSError, ValueError):
            raise ClientClosed() from None      # lockfile velho de um cliente que já fechou

    def get(self, path):
        return self.request("GET", path)

    seen = None                                 # quem estava na conta na última olhada: {puuid, icon}

    @staticmethod
    def face(s):
        """O número do ícone da conta. Conta sem ícone vem como -1."""
        i = s.get("profileIconId")
        return i if isinstance(i, int) and i >= 0 else None

    def is_open(self):
        try:
            s = self.get("/lol-summoner/v1/current-summoner")
            self.seen = {"puuid": s.get("puuid"), "icon": self.face(s)}
            return True
        except ClientError:
            return False

    def me(self):
        try:
            s = self.get("/lol-summoner/v1/current-summoner")
        except ClientClosed:
            raise
        except ClientError:
            raise ClientError("O cliente do LoL está aberto, mas sem login. Entre na sua conta.") from None
        return {"puuid": s["puuid"], "id": s.get("summonerId"), "riot_id": f"{s.get('gameName') or s.get('displayName')}#{s.get('tagLine', '')}", "icon": self.face(s)}

    def ranks(self):
        q = self.get("/lol-ranked/v1/current-ranked-stats").get("queueMap") or {}
        return [{"queueType": k, "tier": v.get("tier"), "rank": v.get("division"), "leaguePoints": v.get("leaguePoints"),
                 "wins": v.get("wins"), "losses": v.get("losses")} for k, v in q.items()
                if k in ("RANKED_SOLO_5x5", "RANKED_FLEX_SR") and v.get("tier") not in (None, "", "NONE")]

    def masteries(self):
        return {m["championId"]: m["championPoints"] for m in self.get("/lol-champion-mastery/v1/local-player/champion-mastery")}

    def blocks(self, most=10):
        """O histórico do cliente em blocos, da partida mais nova para a mais velha, até acabar ou até `most` blocos.

        Pede um bloco grande de cara; se o cliente não aceitar, ou só soltar 20, segue de 20 em 20."""
        seen, size = set(), 200
        while most:
            a = len(seen)
            try:
                data = self.get(f"/lol-match-history/v1/products/lol/current-summoner/matches?begIndex={a}&endIndex={a + size - 1}")
            except ClientClosed:
                raise
            except ClientError:
                if size > 20:
                    size = 20
                    continue
                if a:
                    return
                raise
            fresh = [g for g in ((data or {}).get("games") or {}).get("games") or [] if g["gameId"] not in seen]
            if not fresh:
                return
            if len(fresh) <= 20:
                size = 20
            seen |= {g["gameId"] for g in fresh}
            most -= 1
            yield fresh
            time.sleep(self.pause)

    def history(self, want, queues, each=lambda block: None, last=()):
        """Ids das partidas das filas pedidas, da mais nova para a mais velha. `each` recebe cada bloco do jeito que o cliente mandou.
        `last` são os números das partidas que acabaram de acabar: às vezes o cliente só põe uma delas na lista quando a próxima termina, mas pelo número ela já está pronta."""
        out, seen = [], set()

        def add(block):
            each(block)
            seen.update(g["gameId"] for g in block)
            out.extend(g for g in block if g.get("queueId") in queues and g.get("mapId", 11) == 11)
        for block in self.blocks():
            add(block)
            if len(out) >= want:
                break
        for n in last:
            if n in seen:
                continue
            try:
                g = self.get(f"/lol-match-history/v1/games/{n}") or {}
            except ClientClosed:
                raise
            except ClientError:                              # ainda não chegou, ou é treino, que não vai para o histórico
                g = {}
            if g.get("gameId") and g.get("gameCreation") and g.get("participants"):
                add([g])
        out.sort(key=lambda g: -g["gameCreation"])
        return [(f"{g.get('platformId', 'LOL')}_{g['gameId']}", g["gameId"]) for g in out[:want]]

    def game(self, gid):
        """Partida e linha do tempo, já no formato que o resto do app entende."""
        return convert(self.get(f"/lol-match-history/v1/games/{gid}"), self.get(f"/lol-match-history/v1/game-timelines/{gid}"))


    def playing(self):
        """O número da partida que está aberta. 0 se o cliente não disser."""
        try:
            return int(((self.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}).get("gameId") or 0)
        except (ClientError, TypeError, ValueError):
            return 0

    # --- seleção de campeões --------------------------------------------------
    def phase(self):
        """'ChampSelect', 'InProgress', 'Lobby', 'None'... ou None com o cliente fechado."""
        try:
            return self.get("/lol-gameflow/v1/gameflow-phase")
        except ClientError:
            return None

    def mode(self):
        """O modo da seleção ou da partida que está aberta (modes.py). None se o cliente não disser."""
        try:
            s = self.get("/lol-gameflow/v1/session") or {}
        except ClientError:
            return None
        place, queue = s.get("map") or {}, (s.get("gameData") or {}).get("queue") or {}
        key, where = queue.get("gameMode") or place.get("gameMode"), place.get("id") or queue.get("mapId")
        return modes.of(key, where, queue.get("description") or queue.get("name") or place.get("gameModeName")) if key or where else None

    def lineup(self):
        """Os dois times da partida que está carregando, com o que a tela de carregamento mostra: [{campeão: (rota da fila ou None, {feitiços})}, ...], o seu primeiro.
        Vazio se o cliente não disser."""
        try:
            g = (self.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}
        except ClientError:
            return []
        teams = [[p for p in g.get(k) or [] if isinstance(p, dict) and p.get("championId")] for k in ("teamOne", "teamTwo")]
        spells = {p.get("championId"): {p.get("spell1Id"), p.get("spell2Id")} for p in g.get("playerChampionSelections") or [] if isinstance(p, dict)}
        if not all(teams):
            return []
        me = (self.seen or {}).get("puuid")
        if any(p.get("puuid") == me for p in teams[1]) and me:
            teams.reverse()
        both = {p["championId"] for p in teams[0]} & {p["championId"] for p in teams[1]}                 # o mesmo campeão dos dois lados: não dá para saber de quem é o feitiço
        role = lambda p: {"MID": "MIDDLE", "BOT": "BOTTOM", "ADC": "BOTTOM", "SUPPORT": "UTILITY"}.get(str(p.get("selectedPosition") or "").upper(), str(p.get("selectedPosition") or "").upper())
        return [{p["championId"]: (role(p) if role(p) in ROLES else None, set() if p["championId"] in both else spells.get(p["championId"], set()) - {None}) for p in t} for t in teams]

    def champ_select(self):
        try:
            return self.get("/lol-champ-select/v1/session")
        except ClientClosed:
            raise
        except ClientError:
            return None

    def pickable(self):
        """Os campeões que a sua conta pode usar nesta seleção. None se o cliente não disser."""
        try:
            return {int(c) for c in self.get("/lol-champ-select/v1/pickable-champion-ids") or []} or None
        except ClientClosed:
            raise
        except (ClientError, TypeError, ValueError):
            return None

    # --- o que a gente escreve no cliente ----------------------------------------
    def choose(self, action, champ, lock=False):
        """Mostra o campeão na sua escolha aberta. Com `lock`, confirma. É o mesmo que clicar no cliente, e só acontece no seu clique."""
        self.request("PATCH", f"/lol-champ-select/v1/session/actions/{int(action)}", dict({"championId": champ}, **({"completed": True} if lock else {})))

    def finish(self, action):
        self.request("POST", f"/lol-champ-select/v1/session/actions/{int(action)}/complete", {})

    def subset(self):
        """Os campeões que o ARAM te deu para escolher, nos modos em que ele começa assim. Vazio se não for o caso."""
        try:
            got = self.get("/lol-lobby-team-builder/champ-select/v1/subset-champion-list")
        except ClientClosed:
            raise
        except ClientError:
            return []
        return [c for c in got if isinstance(c, int) and c > 0] if isinstance(got, list) else []

    def from_bench(self, champ):
        """Pega um campeão do banco do ARAM, e o seu vai para lá."""
        self.request("POST", f"/lol-champ-select/v1/session/bench/swap/{int(champ)}")

    def reroll(self):
        self.request("POST", "/lol-champ-select/v1/session/my-selection/reroll")

    def answer(self, yes):
        """Aceita ou recusa a partida encontrada."""
        self.request("POST", f"/lol-matchmaking/v1/ready-check/{'accept' if yes else 'decline'}")

    def search(self, on):
        """Entra na fila do saguão que está aberto, ou sai dela."""
        self.request("POST" if on else "DELETE", "/lol-lobby/v2/lobby/matchmaking/search")

    def send_runes(self, name, page, shards):
        """Troca a página do app por uma nova e deixa ela ativa. As suas páginas ficam como estão."""
        for p in self.get("/lol-perks/v1/pages") or []:
            if str(p.get("name", "")).startswith(OURS) and p.get("isDeletable", True):
                self.request("DELETE", f"/lol-perks/v1/pages/{p['id']}")
        if not (self.get("/lol-perks/v1/inventory") or {}).get("canAddCustomPage", True):
            raise ClientError("Suas páginas de runas estão cheias. Apague uma no cliente e envie de novo.")
        (main, *first), (sub, *second) = page
        self.request("POST", "/lol-perks/v1/pages", {"name": name if len(name) <= 40 else name.split(" contra ")[0][:40], "primaryStyleId": main, "subStyleId": sub,
                                                     "selectedPerkIds": first + second + list(shards), "current": True})

    def set_spells(self, d, f):
        """Troca os feitiços da seleção aberta: o primeiro fica no D, o segundo no F."""
        self.request("PATCH", "/lol-champ-select/v1/session/my-selection", {"spell1Id": d, "spell2Id": f})

    def slots(self):
        """[(campeão, rota)] que você deixou escolhidos no saguão. Só o Jogo Dinâmico e o Jogo Rápido são assim: neles não existe seleção de campeões."""
        try:
            lobby = self.get("/lol-lobby/v2/lobby") or {}
        except ClientError:
            return []
        if (lobby.get("gameConfig") or {}).get("queueId") not in (480, 490):
            return []
        rows = [(x.get("championId") or 0, str(x.get("positionPreference") or "").upper()) for x in (lobby.get("localMember") or {}).get("playerSlots") or [] if isinstance(x, dict)]
        return [(c, r if r in ROLES else None) for c, r in rows if c > 0]

    def drawn(self):
        """O campeão que está com você na partida que carrega. Quem confirma a Bravura na Arena só descobre aí: na seleção inteira o cliente mostra um número que não é de ninguém. 0 enquanto ele não disser."""
        try:
            g, me = (self.get("/lol-gameflow/v1/session") or {}).get("gameData") or {}, self.me()
        except ClientClosed:
            raise
        except ClientError:
            return 0
        rows = [p for k in ("playerChampionSelections", "teamOne", "teamTwo") for p in g.get(k) or [] if isinstance(p, dict)]
        mine = lambda p: p.get("puuid") == me["puuid"] or bool(me["id"]) and p.get("summonerId") == me["id"]
        return next((int(p["championId"]) for p in rows if (p.get("championId") or 0) > 0 and mine(p)), 0)

    def send_items(self, title, champ, blocks, backup, where=11):
        self.send_sets([(title, champ, blocks)], backup, where)

    def send_sets(self, rows, backup, where=11):
        """Põe na lista os conjuntos do app, [(título, campeão, blocos)], sem tocar nos seus. Campeão negativo é a Bravura: o conjunto vale para quem cair. `backup` recebe a lista original."""
        path = f"/lol-item-sets/v1/item-sets/{self.me()['id']}/sets"
        data = self.get(path) or {}
        backup(data)
        mine = [s for s in data.get("itemSets") or [] if not str(s.get("title", "")).startswith(OURS)]
        data["itemSets"] = mine + [{
            "uid": str(uuid.uuid4()), "title": title[:70], "mode": "any", "map": "any", "type": "custom", "sortrank": 0, "startedFrom": "blank",
            "associatedChampions": [champ] if champ > 0 else [], "associatedMaps": [where], "preferredItemSlots": [],
            "blocks": [{"type": t, "hideIfSummonerSpell": "", "showIfSummonerSpell": "", "items": [{"id": str(i), "count": n} for i, n in items]}
                       for t, items in blocks if items]} for title, champ, blocks in rows]
        self.request("PUT", path, data)


# --- tradução do formato do cliente --------------------------------------------
def guess_roles(game, tl):
    """O cliente não diz a rota de verdade. Deduz: Golpear é selva, o resto sai de onde
    cada um ficou entre os minutos 2 e 10 e, no bot, de quem farmou."""
    frames = [f for f in tl["frames"] if 110_000 <= f["timestamp"] <= 620_000] or tl["frames"][:1]
    late = frame_at({"info": tl}, 600_000 + 5000)
    roles = {}
    for team in (100, 200):
        ps = [p for p in game["participants"] if p["teamId"] == team]
        smiters = [p for p in ps if SMITE in (p["spell1Id"], p["spell2Id"])]
        cost = {}
        for p in ps:
            pid, st = p["participantId"], p["stats"]
            pos = [(f["participantFrames"][str(pid)].get("position") or {}) for f in frames if str(pid) in f["participantFrames"]]
            pos = [(q["x"], q["y"]) for q in pos if "x" in q]
            far = {ln: sorted(lane_distance(q, ln) for q in pos)[len(pos) // 2] / 3000 if pos else 1 for ln in LANES}
            cs = cs_of(late["participantFrames"][str(pid)]) if str(pid) in late["participantFrames"] else 0
            sup = any(st.get(f"item{i}") in SUPPORT_FINAL for i in range(7)) or st.get("roleBoundItem") in SUPPORT_FINAL
            hint = (p.get("timeline") or {}).get("role", "")
            smite = p in smiters
            cost[pid] = {
                "TOP": far["TOP"], "MIDDLE": far["MIDDLE"],
                "BOTTOM": far["BOTTOM"] + (1 if sup else 0) + max(0, 40 - cs) / 40 + (.3 if "SUPPORT" in hint else 0),
                "UTILITY": far["BOTTOM"] * .6 + (-1 if sup else .3) + min(cs, 80) / 40 - (.3 if "SUPPORT" in hint else 0),
                "JUNGLE": (-3 if len(smiters) == 1 else -1) if smite else 2.5}
        ids = [p["participantId"] for p in ps]
        if len(ids) == 5:
            best = min(permutations(ROLES), key=lambda r: sum(cost[i][x] for i, x in zip(ids, r)))
            roles.update(zip(ids, best))
    return roles


def convert(game, tl):
    roles = guess_roles(game, tl)
    who = {i["participantId"]: i.get("player") or {} for i in game.get("participantIdentities") or []}
    parts = []
    for p in game["participants"]:
        s, pid = p["stats"], p["participantId"]
        tower = s.get("damageDealtToTurrets", 0)
        parts.append({
            **{k: v for k, v in s.items() if not k.startswith(("perk", "playerScore", "playerAugment"))},
            "participantId": pid, "teamId": p["teamId"], "championId": p["championId"], "teamPosition": roles.get(pid, ""),
            "puuid": who.get(pid, {}).get("puuid", ""), "summoner1Id": p["spell1Id"], "summoner2Id": p["spell2Id"],
            "damageDealtToBuildings": tower, "damageDealtToEpicMonsters": max(0, s.get("damageDealtToObjectives", 0) - tower),
            "magicDamageTaken": s.get("magicalDamageTaken", 0),
            "perks": {"styles": [{"style": s.get("perkPrimaryStyle"), "selections": [{"perk": s.get(f"perk{i}")} for i in range(4)]},
                                 {"style": s.get("perkSubStyle"), "selections": [{"perk": s.get(f"perk{i}")} for i in (4, 5)]}]}})
    keep = ("gameCreation", "gameDuration", "gameVersion", "gameMode", "mapId", "queueId", "platformId")
    info = {k: game.get(k) for k in keep}
    info.update(participants=parts, gameEndTimestamp=game["gameCreation"] + game["gameDuration"] * 1000)
    mid = f"{game.get('platformId', 'LOL')}_{game['gameId']}"
    return {"metadata": {"matchId": mid}, "info": info}, {"metadata": {"matchId": mid}, "info": {"frames": tl["frames"]}}
