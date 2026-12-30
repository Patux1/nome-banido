"""Cola tudo: puxa suas partidas do cliente do LoL, o meta do OP.GG e refaz análises."""
import json
import threading
import time
import traceback

from . import board, coach, extract, graves, ladder, macro, modes, sevens, stage
from .ai import Ai
from .aram import Aram
from .arena import Arena
from .builds import Builds
from .cards import Cards
from .client import Client, ClientClosed
from .clips import Clips
from .db import pack, unpack
from .diary import Diary
from .draft import Draft
from .drill import Drill
from .eye import Eye
from .fight import Fight
from .film import Film
from .foes import Foes
from .game import Game
from .hud import Hud
from .lobby import Lobby
from .matchup import Matchup
from .opgg import ELOS, Opgg
from .pace import Pace
from .picks import Picks
from .pros import Pros
from .radar import Radar
from .reader import DYING, SEAT
from .rest import Rest
from .review import analyze
from .scout import Scout
from .seats import Seats
from .static import Static
from .stats import DIM_NAMES, DIMS, Engine
from .tailor import Tailor
from .teams import Teams
from .xray import Xray
from .year import Year, missing

REPORT_VERSION = 9


class Job:
    """Estado de uma tarefa de fundo, para a tela mostrar."""
    def __init__(self):
        self.running, self.text, self.error, self.done, self.total, self.ended = False, "", None, 0, 0, None

    def view(self):
        return dict(vars(self))


class Service:
    def __init__(self, cfg, db, client=None, opgg_send=None, static_source=None):
        self.cfg, self.db = cfg, db
        self.client = client or Client(lambda: cfg["lol_dir"])
        self.st = Static(db, static_source)
        self.thin = bool(db.get("thin"))                 # começo de temporada: quase ninguém de Esmeralda para cima ainda
        self.gg = Opgg(db, lambda: cfg["meta_hours"], opgg_send, self.elo)
        self.engine = Engine(db, self.st, cfg, self.gg)
        self.seats = Seats(self)
        self.draft, self.lobby = Draft(self), Lobby(self)
        self.hud = Hud(self.st, cfg, self.farm_curve, self.seats.spots)
        self.aram, self.arena = Aram(self.engine), Arena(self)
        self.builds, self.foes, self.tailor, self.pros, self.ai = Builds(self), Foes(self), Tailor(self), Pros(self), Ai(self)
        self.picks, self.teams, self.matchup, self.fight, self.drill = Picks(self), Teams(self), Matchup(self), Fight(self), Drill(self)
        self.hud.mix = self.teams.mix
        self.game, self.scout, self.clips, self.film = Game(self), Scout(self), Clips(self), Film(self)
        self.radar, self.rest, self.cards, self.eye = Radar(self), Rest(self), Cards(self), Eye(self)
        self.xray, self.pace = Xray(self), Pace(self)
        self.hud.pace = self.pace.view
        self.jobs = {"sync": Job(), "meta": Job(), "elo": Job(), "reread": Job(), "climb": Job(), "crew": Job()}
        self.lock, self.reading = threading.Lock(), threading.Lock()
        self.client_open = False
        self.diary = Diary(self)
        self.year = Year(self)
        self.odd = set()                                 # os erros de leitura ao vivo que já foram para o fita.log
        self.done = None                                 # a última partida que chegou ao histórico com o app aberto: {id, at, champ, win}

    def elo(self):
        """O filtro de elo que está valendo. Sem filtro é de Esmeralda para cima, a não ser no começo da temporada: quase ninguém chegou lá, e aí valem todos."""
        return self.cfg["elo"] or ("all" if self.thin else "")

    # --- tarefas de fundo ----------------------------------------------------
    def start(self, name):
        job, fn = self.jobs[name], {"sync": self._sync, "meta": self._meta, "elo": self._elo, "climb": self._climb, "crew": self._crew}[name]
        with self.lock:
            if job.running:
                return False
            job.running, job.error, job.done, job.total, job.text = True, None, 0, 0, "Começando"

        def run():
            try:
                fn(job)
            except RuntimeError as e:            # ClientError e OpggError já vêm com texto para a tela
                job.error = str(e)
            except Exception as e:
                traceback.print_exc()
                job.error = f"Algo deu errado aqui: {e}"
            finally:
                job.running, job.ended = False, int(time.time())
                self.db.close()
        threading.Thread(target=run, daemon=True, name=name).start()
        return True

    def run_now(self, name):
        """Roda e espera terminar. Devolve o erro, se teve."""
        self.start(name)
        while self.jobs[name].running:
            time.sleep(.05)
        return self.jobs[name].error

    def _static(self, job):
        job.text = "Atualizando campeões e itens"
        try:
            self.st.refresh()
        except Exception as e:
            if not self.st.ready:
                raise RuntimeError(f"Não consegui baixar a lista de campeões e itens: {e}") from None

    # --- suas partidas ----------------------------------------------------------
    def _sync(self, job):
        job.text = "Procurando o cliente do LoL"
        try:
            me = self.client.me()
        except ClientClosed:
            self.client_open = False
            raise
        self.client_open = True
        self._static(job)
        if self.db.get("owner") != me["puuid"]:
            self.swap_account(me)
        self.db.set("riot_id", me["riot_id"])
        self.db.set("icon", me.get("icon"))
        ranks = self.client.ranks()
        self.db.set("rank", ranks)
        ladder.note(self.db, me["puuid"], ranks)
        self.db.set("mastery", self.client.masteries())
        job.text = "Lendo seu histórico"
        have = {r["match_id"] for r in self.db.all("SELECT match_id FROM mine")} | set(self.db.get("skipped") or [])
        todo = [x for x in self.client.history(self.cfg["my_matches"], self.cfg["queues"], lambda l: ladder.keep(self.db, me["puuid"], l), self.unseen()) if x[0] not in have]
        job.total, new, skipped = len(todo), 0, []
        for n, (mid, gid) in enumerate(todo):
            job.done, job.text = n, f"Buscando suas partidas ({n + 1} de {len(todo)})"
            try:
                match, tl = self.client.game(gid)
                usable = extract.usable(match) and len(tl["info"]["frames"]) > 9
                mine = next((p for p in match["info"]["participants"] if p["puuid"] == me["puuid"]), None)
                rows = extract.rows(match, tl, self.st) if usable and mine else None
            except ClientClosed:
                raise
            except (RuntimeError, KeyError, IndexError, TypeError) as e:
                print(f"! partida {mid} não abriu, pulei: {e!r}")
                continue
            if not rows:
                skipped.append(mid)
                continue
            info = match["info"]
            self.db.add_parts(rows, "mine", mine["participantId"])
            self.db.run("INSERT OR REPLACE INTO mine(match_id,ts,pid,champ,role,win,queue,duration,raw,tl) VALUES(?,?,?,?,?,?,?,?,?,?)",
                        mid, info["gameCreation"], mine["participantId"], mine["championId"], mine["teamPosition"], int(mine["win"]),
                        info["queueId"], round(extract.duration_s(info)), pack(match), pack(tl))
            new += 1
            time.sleep(self.client.pause)            # devagar: é o cliente que você está usando
        if skipped:
            self.db.set("skipped", ((self.db.get("skipped") or []) + skipped)[-300:])
        board.learn(self)
        self.link_live()
        self.diary.settle()
        self.clips.claim()
        job.text = "Analisando as partidas"
        self.reanalyze()
        self.film.harvest()
        job.done = job.total
        job.text = f"{new} {'partida nova' if new == 1 else 'partidas novas'}" if new else "Tudo em dia"

    def swap_account(self, me):
        """Outra conta logou. O que é da que saiu fica guardado, e o que já existia da que entrou volta para a tela. O treino também é de cada uma."""
        old, focus = self.db.get("owner"), self.cfg["focus"]
        with self.reading:                               # ninguém refaz análise no meio da troca
            back = self.db.change(old, me["puuid"], me["riot_id"], {"focus": focus})
        hers = (back.get("more") or {}).get("focus") or {}
        if old and hers != focus:
            self.cfg.update({"focus": hers})
        self.hud.reset()

    def link_live(self):
        """Casa gravação ao vivo com a partida: mesmo campeão, início com até 5 min de diferença."""
        for s in self.db.all("SELECT id, started, champ_key FROM live WHERE match_id IS NULL"):
            row = self.db.one("SELECT match_id FROM mine WHERE champ=? AND ABS(ts/1000-?)<300 ORDER BY ABS(ts/1000-?) LIMIT 1",
                              self.st.by_id.get(s["champ_key"]), s["started"], s["started"])
            if row:
                self.db.run("UPDATE live SET match_id=? WHERE id=?", row["match_id"], s["id"])
                self.db.run("UPDATE mine SET report=NULL WHERE match_id=?", row["match_id"])

    def rebuild(self):
        """Refaz os números a partir das partidas guardadas quando a leitura delas muda de versão."""
        if self.db.get("rows_version") == REPORT_VERSION or not self.st.ready:
            return
        for r in self.db.all("SELECT match_id,pid,raw,tl FROM mine"):
            self.db.add_parts(extract.rows(unpack(r["raw"]), unpack(r["tl"]), self.st), "mine", r["pid"])
        self.db.set("rows_version", REPORT_VERSION)

    def upgrade(self):
        """Ao abrir uma versão nova, refaz os números das partidas guardadas sem precisar do cliente do LoL aberto."""
        job = self.jobs["reread"]

        def run():
            try:
                if self.st.ready:
                    job.running, job.text = self.db.get("rows_version") != REPORT_VERSION, "Refazendo as contas das suas partidas"
                    self.reanalyze()
            except Exception:
                traceback.print_exc()
            finally:
                job.running, job.ended = False, int(time.time())
                self.db.close()
        threading.Thread(target=run, daemon=True).start()

    def reanalyze(self, everything=False):
        """Refaz o que falta. A média de comparação muda com partida nova, então de tempos em tempos refaz tudo."""
        with self.reading:
            self._reanalyze(everything)

    def _reanalyze(self, everything):
        self.rebuild()
        stamp = [REPORT_VERSION, self.db.one("SELECT COUNT(*) c FROM mine")["c"] // 5]
        if everything or self.db.get("report_stamp") != stamp:
            self.db.run("UPDATE mine SET report=NULL")
        for r in self.db.all("SELECT match_id FROM mine WHERE report IS NULL"):
            self.report(r["match_id"])
        self.db.set("report_stamp", stamp)

    def report(self, mid):
        r = self.db.one("SELECT * FROM mine WHERE match_id=?", mid)
        if not r:
            return None
        if r["report"]:
            return json.loads(r["report"])
        lv = self.db.one("SELECT data FROM live WHERE match_id=?", mid)
        rep = analyze(unpack(r["raw"]), unpack(r["tl"]), r["pid"], self.st, self.engine.data()["base"], unpack(lv["data"]) if lv else None)
        self.db.run("UPDATE mine SET report=? WHERE match_id=?", json.dumps(rep, separators=(",", ":")), mid)
        return rep

    def farm_curve(self, role):
        return self.engine.farm_curve(json.loads(r["report"]) for r in self.db.all("SELECT report FROM mine WHERE role=? AND report IS NOT NULL", role))

    def on_read(self, g, x):
        """Cada leitura da partida ao vivo também alimenta os painéis."""
        if self.draft.now and self.draft.now.get("role"):
            self.hud.hint = self.draft.now["role"]
        for part in (self.hud, self.rest, self.xray, self.eye, self.game, self.scout, self.film):
            try:
                part.feed(g, x)
            except Exception as e:                       # um painel com problema não derruba os outros, nem a gravação
                key = type(part).__name__, repr(e)
                if key not in self.odd:
                    self.odd.add(key)
                    print(f"! {key[0]}: não entendi esta leitura da partida")
                    traceback.print_exc()

    # --- o que se conta de uma partida ------------------------------------------------
    def deep(self, mid):
        """As fases da partida lado a lado com o rival, as notas por área e o foco do treino."""
        rows = [r for r in self.engine.data()["rows"] if r["match_id"] == mid]
        me = next((r for r in rows if r["me"]), None)
        if not me:
            return {}
        foe = next((r for r in rows if not r["me"] and r["role"] == me["role"]), None)
        p, q = me["data"].get("p") or {}, foe["data"].get("p") or {} if foe else {}
        phases = [{"key": k, "label": s.label, "phase": s.phase, "me": p[k], "foe": q.get(k), "d": s.d, "pct": s.pct, "up": s.up} for k, s in macro.STATS.items() if k in p]
        z = dict(zip(DIMS, me["z"]))
        mark = lambda v: round(max(5, min(98, 50 + 24 * v)))
        marks = [["Farm", mark(z["farm"])]] if me["role"] != "UTILITY" else []
        marks += [["Luta", mark((z["luta"] + z["dano"]) / 2)], ["Objetivos", mark(z["mapa"])], ["Visão", mark(z["visao"])], ["Sobreviver", mark(z["cautela"])]]
        f = self.cfg["focus"]
        return {"phases": phases, "phase_names": macro.PHASE, "marks": marks, "focus": sevens.check(me["data"], f) if f.get("key") and me["ts"] / 1000 > f["since"] else None}

    def graves(self, role):
        """As mortes das últimas partidas nesta rota, juntas num mapa. Só entra a que já foi lida: logo depois de uma versão nova, a tela não espera a releitura de todas."""
        rows = self.db.all("SELECT match_id, report FROM mine WHERE role=? AND report IS NOT NULL ORDER BY ts DESC LIMIT ?", role, graves.LAST)
        return dict(graves.view([json.loads(r["report"]) for r in rows]), ids=[r["match_id"] for r in rows], role=role)

    def highlights(self, last=0):
        """As melhores jogadas das partidas guardadas (ou só das `last` mais novas), de todos os modos. As das que o coach analisou vêm com o pedaço do mapa que as anima."""
        out, deep = [], {r["match_id"]: r for r in self.db.all("SELECT match_id,ts,queue FROM mine")}
        rows = [(r["ts"], r, None) for r in deep.values()] + [(p["ts"], p, p["data"]) for p in self.db.all("SELECT match_id,ts,data FROM plays WHERE who=?", self.db.get("owner")) if p["match_id"] not in deep]
        for ts, r, data in sorted(rows, key=lambda x: -x[0])[:last or None]:
            mid = r["match_id"]
            if data:
                d = json.loads(data)
                if modes.quiet(d["name"], d["kind"]):
                    continue
                more = dict(ts=ts, match=mid, champ=d["champ"], opp=None, role=None, win=d["win"], kda=d["kda"], patch="", place=d.get("place"), mode=d["kind"], mode_name=d["name"], deep=False)
                out += [dict(h, id=f"{mid}:{n}", **more) for n, h in enumerate(d["high"])]
                continue
            rep, k = self.report(mid), board.kind(r["queue"], "CLASSIC")
            more = dict(ts=ts, match=mid, champ=rep["champ"], opp=rep["opp"], role=rep["role"], win=rep["win"], kda=rep["kda"], patch=rep["patch"], place=None, mode=k, mode_name=board.title(r["queue"], "CLASSIC"), deep=True)
            out += [dict(h, id=f"{mid}:{n}", stage=stage.cut(rep["map"], h["cuts"]), **more) for n, h in enumerate(rep.get("high") or [])]
        return sorted(out, key=lambda h: (-h["score"], -h["ts"]))

    def recap(self, mid):
        """O resumo da partida em texto: é o que a IA lê, e o que o botão de copiar leva."""
        rep = self.report(mid)
        if not rep:
            raise KeyError("Essa partida não está no banco.")
        v = self.engine.my_vector(rep["role"])
        return coach.summary(rep, self.st, {DIM_NAMES[d]: x for d, x in zip(DIMS, v["observed"])}, self.deep(mid), self.cfg["coach_level"])

    def ask(self, mid, q, log=(), names=None, role=None):
        """Uma pergunta para a IA, sobre uma partida ou, sem partida, sobre as últimas. `log` são as trocas anteriores dessa conversa."""
        q = str(q or "").strip()[:400]
        if not q:
            raise ValueError("Escreva a pergunta.")
        if not self.ai.who:
            raise ValueError("Falta uma chave de IA em Ajustes.")
        level = self.cfg["coach_level"]
        text = self.recap(mid) if mid else self.season(names or {}, role)
        past = "".join(f"\nPergunta: {str(x.get('q'))[:400]}\nSua resposta: {str(x.get('a'))[:2500]}\n" for x in list(log)[-5:] if isinstance(x, dict))
        return self.ai.talk(self.cfg, coach.ask_system(level, not mid), f"{text}\n" + (f"\nO QUE JÁ CONVERSAMOS:{past}" if past else "") + f"\nPERGUNTA: {q}", 5000)[0]

    def season(self, names, role=None):
        reps, errs = self.repeats(role)
        if not reps:
            raise ValueError("Ainda não há partidas suas para eu ler.")
        return coach.season(self.coach(role), self.st, reps, errs, names)

    def write_coach(self, mid, text=None):
        out = self.ai.talk(self.cfg, coach.system(self.cfg["coach_level"]), text or self.recap(mid), 9000)[0]
        self.db.run("UPDATE mine SET coach=? WHERE match_id=?", out, mid)
        return out

    def auto_coach(self):
        """A IA comenta sozinha a partida que acabou de entrar. Só a última, só se é recente, e só uma vez."""
        r = self.db.one("SELECT match_id,ts,duration,coach FROM mine ORDER BY ts DESC LIMIT 1")
        if not self.ai.auto or not r or r["coach"] or time.time() - r["ts"] / 1000 - r["duration"] > 3 * 3600:
            return False
        try:
            self.write_coach(r["match_id"])
            return True
        except (RuntimeError, ValueError) as e:            # sem cota ou lotado: o botão continua lá na partida
            print(f"! o coach da IA não saiu: {e}")
            return False

    # --- coach de macro -----------------------------------------------------------
    def repeats(self, role=None, limit=20):
        """Erros que se repetem nas últimas partidas, do mais caro para o mais barato: [{code, hits, weight, cost...}]."""
        reps = [self.report(r["match_id"]) for r in self.db.all("SELECT match_id FROM mine ORDER BY ts DESC LIMIT ?", limit)]
        reps = [r for r in reps if not role or r["role"] == role]
        errs = {}
        for i, r in enumerate(reps):
            for f in r["findings"]:
                e = errs.setdefault(f["code"], {"code": f["code"], "title": f["title"], "drill": f["drill"], "hits": [], "weight": 0, "cost": 0})
                e["hits"].append(i)
                e["weight"] += f["weight"]
                e["cost"] += f.get("cost") or 0
        l = sorted(errs.values(), key=lambda e: (len(e["hits"]) < 2, -e["weight"]))
        dying = [e for e in l if e["code"] in DYING]       # no topo, no máximo metade é "você morreu": o resto da lista também ensina
        top = [e for e in l if e not in dying[3:]][:6]
        return reps, top + [e for e in l if e not in top]

    def focus(self):
        """O treino que você escolheu, pronto para mostrar: {title, aim, line}. None quando não tem nenhum."""
        f = self.cfg["focus"]
        s = sevens.spec(f.get("key"))
        if not s or not s.act:
            return None
        goal = f"{f['goal']:.{0 if s.whole or s.pct else s.d}f}".replace(".", ",") + ("%" if s.pct else "")
        aim = f"{'pelo menos' if s.up else 'no máximo'} {goal}"
        return {"title": s.act, "aim": f"{aim} por minuto" if "por minuto" in s.label else aim, "line": f"{s.label} {sevens.when(s.phase)}: {aim}"}

    def coach(self, role=None, champ=None):
        d = self.engine.data()
        reps, errs = self.repeats(role)
        out = dict(macro.report(d["rows"], d["me"], role, champ, errs), **self._map_habits([r for r in reps if r.get("map") and (not champ or r["champ"] == champ)]))
        f = self.cfg["focus"]
        if f.get("key"):
            after = [r for r in d["me"] if r["ts"] / 1000 > f["since"]]
            done, s = [c for c in (sevens.check(r["data"], f) for r in reversed(after)) if c], sevens.spec(f["key"])
            if s and s.act:
                out["focus"] = dict(f, title=s.act, label=s.label, when=sevens.when(s.phase), d=s.d, pct=s.pct, up=s.up, games=[[c["value"], c["ok"]] for c in done][-10:])
        return out

    def sevens(self, role=None, queue=None):
        """A aba Fase a fase do Coach: a partida em pedaços de sete minutos, comparada com o seu elo."""
        d = self.engine.data()
        games = {r["match_id"]: (r["queue"], r["duration"]) for r in self.db.all("SELECT match_id,queue,duration FROM mine")}
        return sevens.report(d["rows"], d["me"], games, role, queue, self.cfg["focus"])

    @staticmethod
    def _map_habits(reps):
        """O que se repete no mapa: onde você estava em cada objetivo e o que mais pesou nos seus times."""
        seen = {k: dict.fromkeys(("la", "talvez", "longe", "morto"), 0) for k in ("lost", "won")}
        mates = {}
        for r in reps:
            m = r["map"]
            for o in m["objs"]:
                s = next((s for i, s in o["us"] if i == m["me"]), "talvez")
                seen["won" if o["ours"] else "lost"][{"perto": "la", "voltando": "morto"}.get(s, s)] += 1
            for who, f in {(x["role"], f["code"]): f for x in m["roles"] if not x["me"] for f in x["notes"] if f["lvl"] <= 2}.items():
                mates.setdefault(who, [f, 0])[1] += 1
            for f in m["team"]:
                if f["lvl"] <= 2:
                    mates.setdefault(("TIME", f["code"]), [f, 0])[1] += 1
        top = sorted(((n, role, f) for (role, _), (f, n) in mates.items() if n >= 3), key=lambda x: -x[0])[:5]
        return {"presence": dict(seen, games=len(reps)) if any(sum(v.values()) for v in seen.values()) else None,
                "mates": [{"role": role, "who": SEAT.get(role, "time"), "code": f["code"], "title": f["title"], "n": n} for n, role, f in top]}

    def _climb(self, job):
        job.text = "Lendo o resto do seu histórico no cliente do LoL"
        ladder.climb(self, job)
        board.learn(self)

    def _crew(self, job):
        """Quem jogou com você em cada partida, para o Início dizer com quem você ganha."""
        if self.db.get("crew_ver") != 2:                 # a 1.1.27 desistia na primeira falha: o que ela deixou vazio volta para a fila
            for r in self.db.all("SELECT who, match_id, more FROM board WHERE more IS NOT NULL"):
                if not unpack(r["more"]):
                    self.db.run("UPDATE board SET more=NULL WHERE who=? AND match_id=?", r["who"], r["match_id"])
            self.db.set("crew_ver", 2)
        board.fill(self, job, missing(self.db, self.db.get("owner")))

    # --- meta ---------------------------------------------------------------------
    def _meta(self, job):
        self._static(job)
        self.gg.fresh_after = int(time.time())
        job.text = "Lendo o meta de cada rota no OP.GG"
        self.thin = self.gg.thin()
        self.db.set("thin", self.thin)
        if not self.thin:
            self.db.set("spots", self.gg.spots())
        self.gg.lanes()
        self.db.set("meta_at", int(time.time()))
        role = self.engine.main_role()               # deixa prontas as builds que você mais deve abrir
        mine = [c for c, _ in self.engine.lab.usual(role)]
        top = [c["champ"] for c in self.engine.recommend(role)["list"][:6]]
        foes = [c for c, _ in self.engine.lab.field(role, top=12)[0]]
        job.total = len(mine) + len(top) + len(foes)
        for n, c in enumerate(top + mine):
            job.done, job.text = n + 1, f"Guardando builds do OP.GG ({n + 1} de {job.total})"
            if n < len(top):
                self.engine.card(c, role)
            else:                                    # dos seus campeões vem tudo: confrontos para sugestão de ban e as opções de build
                self.engine.lab.table(role, c)
                self.builds.stats(c, role)
        for n, c in enumerate(foes):                 # e os rivais mais comuns da sua rota: é com eles que os picks contam quem ainda pode cair
            job.done, job.text = len(top) + len(mine) + n + 1, f"Guardando os confrontos da sua rota ({n + 1} de {len(foes)})"
            self.engine.lab.table(role, c)
        self.db.run("DELETE FROM cache WHERE ts<?", int(time.time()) - 45 * 86400)      # o que ninguém abre há mês e meio
        job.text = "Meta atualizado"

    def _elo(self, job):
        """Baixa os números do elo que você filtrou. Se você trocar de filtro no meio, emenda no novo."""
        while True:
            elo = self.elo()
            if not elo:
                break
            name = ELOS[elo][2]

            def tell(n, total):
                job.done, job.total, job.text = n, total, f"Baixando os números {name} ({n} de {total})"
            job.text = f"Baixando os números {name}"
            self.gg.load(elo, tell)
            self.db.set("elo_ver", self.st.version)
            if self.elo() == elo:
                break
        job.text = "Números do elo prontos"
        self.draft.hurry()

    def filter(self):
        """O filtro de elo mudou: o que já foi baixado vale na hora, o resto começa a baixar."""
        if self.elo() and self.stale_elo():
            self.start("elo")
        self.draft.hurry()

    def stale_elo(self):
        return self.gg.age(self.elo()) > 24 or self.db.get("elo_ver") != self.st.version

    def scheduler(self, stop):
        """Enquanto o app está aberto: meta de tempos em tempos e suas partidas assim que o cliente aparece."""
        wait = 2
        while not stop.wait(wait):
            wait = 40
            try:
                meta, sync, now = self.jobs["meta"], self.jobs["sync"], time.time()
                was, self.client_open = self.client_open, self.client.is_open()
                who = self.client.seen if self.client_open else None
                if who and who["puuid"] == self.db.get("owner") and who["icon"] != self.db.get("icon"):          # trocou o ícone com o cliente aberto
                    self.db.set("icon", who["icon"])
                if self.client_open and not sync.running and (not was or not sync.ended or now - sync.ended > 900):
                    self.start("sync")
                stale = self.st.outdated or now - (self.db.get("meta_at") or 0) > self.cfg["meta_hours"] * 3600
                if stale and not meta.running and not (meta.error and now - (meta.ended or 0) < 900):
                    self.start("meta")
                climb = self.jobs["climb"]
                if self.client_open and sync.ended and not sync.running and not sync.error and not self.cfg.demo and not climb.running and self.free() \
                        and not ladder.read(self.db, self.db.get("owner"), near=True) and not (climb.ended and now - climb.ended < 1800):
                    self.start("climb")
                crew = self.jobs["crew"]
                if self.client_open and sync.ended and not sync.running and not self.cfg.demo and not climb.running and not crew.running and self.free() and not (crew.ended and now - crew.ended < (900 if crew.error else 120)) \
                        and missing(self.db, self.db.get("owner")):
                    self.start("crew")
                elo = self.jobs["elo"]
                if self.elo() and self.db.get("meta_at") and self.stale_elo() and not elo.running and not (elo.error and now - (elo.ended or 0) < 900):
                    self.start("elo")
                if not sync.running and self.film.ripe():
                    self.film.harvest()
                if self.client_open and not self.resumed and sync.ended and not sync.running:
                    self.resumed = True
                    if self.free() and not (self.after and self.after.is_alive()):
                        self.resume()
            except Exception:
                traceback.print_exc()

    after = None                                     # quem está esperando a última partida aparecer no histórico
    resumed = False                                  # já conferiu, ao abrir, se ficou uma partida para trás

    def opened(self):
        """[número, quando, de que conta] das últimas partidas que você abriu, da mais nova para a mais velha."""
        l = self.db.get("playing") or []
        return l if not l or isinstance(l[0], list) else [[*l, self.db.get("owner")]]           # até a 1.1.23, guardava só a última

    def note_game(self):
        """Guarda o número da partida que está aberta, para buscar por ele quando ela acabar. Devolve True quando deu.
        Fica mais de uma: na Arena dá para cair, sair e já entrar em outra, com a anterior ainda rolando para os outros."""
        mode = self.client.mode()
        if mode and mode.kind == "fora":                 # TFT e os modos em que o app fica quieto: essa partida nunca vai entrar na lista
            return True
        gid, was = self.client.playing(), self.opened()
        if gid and gid not in [g for g, *_ in was]:
            self.db.set("playing", [[gid, int(time.time()), self.db.get("owner")], *was][:5])
        return bool(gid)

    def unseen(self):
        """Os números das últimas partidas desta conta de que o app ainda não tem tudo."""
        me = self.db.get("owner")

        def whole(gid):
            r = self.db.one("SELECT match_id, queue FROM board WHERE who=? AND substr(match_id, instr(match_id, '_') + 1)=?", me, str(gid))
            return r and (r["queue"] not in self.cfg["queues"] or r["match_id"] in (self.db.get("skipped") or []) or self.db.one("SELECT 1 FROM mine WHERE match_id=?", r["match_id"]))
        return [gid for gid, at, who in self.opened() if who == me and time.time() - at < 4 * 3600 and not whole(gid)]

    BUSY = ("Matchmaking", "ReadyCheck", "ChampSelect", "GameStart", "InProgress", "Reconnect")

    def free(self):
        """Dá para mostrar uma tela por conta própria? Nunca na fila, na seleção nem na partida."""
        return self.draft.phase not in self.BUSY and not self.hud.view()

    def occupied(self):
        """O que está acontecendo agora que uma reabertura estragaria. None quando está tudo parado."""
        if self.draft.phase in ("ReadyCheck", "ChampSelect", "GameStart", "InProgress", "Reconnect") or self.film.now or self.hud.view():
            return "partida"
        if self.after and self.after.is_alive() or self.film.cutting or self.film.probing or self.clips.busy:
            return "clipes"
        return "histórico" if self.jobs["sync"].running else None

    def after_game(self):
        """A partida leva um tempinho para aparecer no histórico: tenta por alguns minutos."""
        def run():
            last = lambda: self.db.one("SELECT match_id, ts, duration, champ, win FROM mine ORDER BY ts DESC LIMIT 1")
            before, r = last(), board.newest(self.db, self.db.get("owner"))
            known = r["ts"] if r else 0
            for wait in (15, 20, 25, 35, 50, 70, 90, 120):
                time.sleep(wait)
                self.run_now("sync")
                r = last()
                if r and (not before or r["ts"] > before["ts"]):
                    self.report(r["match_id"])             # a análise fica pronta antes de a tela abrir nela
                    self.done = {"id": r["match_id"], "at": int(time.time()), "champ": r["champ"], "win": bool(r["win"])}
                    if not self.auto_coach():              # IA lotada ou lenta: mais uma tentativa, com calma
                        time.sleep(90)
                        self.auto_coach()
                    break
                r = board.newest(self.db, self.db.get("owner"))
                if r and r["ts"] > known and (r["queue"] not in self.cfg["queues"] or r["match_id"] in (self.db.get("skipped") or [])):
                    break                                  # já está na lista, e não vai ter análise: é de outro modo, ou foi refeita
            self.db.close()
        self.after = threading.Thread(target=run, daemon=True)
        self.after.start()

    def resume(self):
        """O app acabou de abrir. Se ele fechou logo depois de uma partida, continua de onde parou: espera por ela, ou só pede o parecer da IA que faltou."""
        if self.unseen():
            return self.after_game()

        def run():
            self.auto_coach()
            self.db.close()
        if self.db.get("playing"):
            self.after = threading.Thread(target=run, daemon=True)
            self.after.start()
