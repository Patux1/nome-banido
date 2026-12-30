#!/usr/bin/env python3
"""Nome Banido: coach pessoal de LoL. Roda com `python app.py` e abre na janela dele."""
import argparse
import importlib.util
import json
import mimetypes
import os
import re
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

if sys.version_info < (3, 9):
    sys.exit("Precisa de Python 3.9 ou mais novo. Baixe em https://www.python.org/downloads/")

from fita import __version__, board, cards, coach, config, ladder, live, panels, phone, pix, roast, service, sevens, sound, together, update, window
from fita.config import Config
from fita.db import DB
from fita.extract import ROLES
from fita.opgg import ELOS
from fita.service import Service
from fita.stats import DIM_NAMES, DIMS

WEB = Path(__file__).resolve().parent / "web"


FREE_IN_DEMO = {"prefs", "elo", "coach_level", "hud_picks", "hud_builds", "hud_glass", "hud_size", "film", "film_quality", "film_sound", "film_space", "film_off", "film_told", "farm_goal", "auto_build", "auto_pick", "send_spells", "scout", "open_review", "pool", "weights", "min_pick", "focus", "map_blink", "rest", *config.PANELS_WHEN}


def to_int(v):
    """Um número inteiro que veio num pedido. O que não dá para entender é erro de quem pediu, e não do app."""
    try:
        return int(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("O pedido veio com um número que não entendi.") from None


class Overlay:
    """Cuida do processo dos painéis: abre, reabre se cair e fecha junto."""
    def __init__(self):
        self.proc, self.seen, self.edit, self.tab, self.tries, self.born = None, 0, False, False, 0, 0.
        self.ok = importlib.util.find_spec("tkinter") is not None and (sys.platform == "win32" or bool(os.environ.get("FITA_OVERLAY")))

    def start(self, url):
        self.url = url
        exe = Path(sys.executable).with_name("pythonw.exe")
        cmd = [str(window.EXE), "--overlay", url] if window.EXE else [str(exe if exe.exists() else sys.executable), str(WEB.parent / "fita" / "overlay.py"), url]
        try:
            out = sys.stdout.fileno()                  # se os painéis tiverem do que reclamar, fica no mesmo arquivo de mensagens
        except (AttributeError, OSError, ValueError):
            out = subprocess.DEVNULL
        self.proc, self.born = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=out, stderr=out), time.monotonic()

    def watch(self, stop):
        """Três quedas seguidas e ele desiste. Uma queda depois de muito tempo de pé não conta: o app fica dias aberto."""
        while self.ok and not stop.wait(5):
            if self.proc and self.proc.poll() is not None:
                self.tries = 1 if time.monotonic() - self.born > 600 else self.tries + 1
                if self.tries <= 3:
                    self.start(self.url)
                else:
                    self.proc = None

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

    def view(self):
        return {"supported": self.ok, "running": time.time() - self.seen < 5, "edit": self.edit}


class App:
    def __init__(self, demo):
        self.cfg = Config(demo)
        self.db = DB(self.cfg.db_path)
        if demo:
            from fita import demo as d
            self.svc = Service(self.cfg, self.db, d.FakeClient(), d.fake_opgg, d.static)
            self.svc.pros.source, self.svc.ai.talk, self.svc.cards.get, d.WAIT = d.fake_wiki, d.fake_ai, d.fake_cards, 4
        else:
            self.svc = Service(self.cfg, self.db)
        self.icons = pix.Icons(self.svc.st, d.fake_icon if demo else None)
        self.rec = live.Recorder(self.db, self.svc.after_game, on_read=self.svc.on_read)
        self.rec.quick = lambda: ((self.svc.hud.view() or {}).get("skill") or {}).get("free")
        self.overlay = Overlay()
        self.window = None
        self.quit = lambda: None
        self.stop = threading.Event()
        self.update = update.Update(self.cfg, self.svc.occupied, lambda: self.quit())
        self.phone = phone.Phone(self, lambda port: Server(("0.0.0.0", port), phone_handler(self)))

    def begin(self):
        if self.cfg.demo:
            self._demo()
            threading.Thread(target=self.svc.draft.run, args=(self.stop,), daemon=True).start()
            return
        together.wake()
        self.svc.upgrade()
        threading.Thread(target=self.svc.draft.run, args=(self.stop,), daemon=True).start()
        threading.Thread(target=self.rec.run, args=(self.stop,), daemon=True).start()
        threading.Thread(target=self.svc.scheduler, args=(self.stop,), daemon=True).start()
        threading.Thread(target=self.update.run, args=(self.stop,), daemon=True).start()

    scene = "picks"

    def play(self):
        """Alimenta os painéis com a partida de mentira enquanto a cena for de jogo."""
        from fita import demo as d
        def step():
            t = self.clock[1] + time.time() - self.clock[0]
            g = d.arena_packet(t) if self.scene.startswith("arena") else d.drill_packet(t) if self.scene.startswith("treino") else d.live_packet(t, self.scene.startswith("aram"))
            self.svc.on_read(g, live.sample(g))
        def run():
            mine = self.clock
            while not self.stop.wait(2) and self.scene.endswith("jogo") and self.clock is mine:
                step()
            self.db.close()
        step()
        threading.Thread(target=run, daemon=True).start()

    def _demo(self):
        """Monta o banco de mentira uma vez só, passando pelo caminho real."""
        from fita import demo as d
        from fita.db import pack, unpack
        self.svc.st.refresh()
        if self.db.get("meta_at") and self.db.get("rows_version") == service.REPORT_VERSION:
            if not self.db.one("SELECT 1 FROM games LIMIT 1"):
                d.fake_elo(self.db, self.db.get("owner"))
            if not self.db.one("SELECT 1 FROM guesses LIMIT 1"):
                d.fake_diary(self.db)
            if not self.db.one("SELECT 1 FROM board LIMIT 1"):
                d.fake_board(self.svc)
                d.fake_year(self.svc)
            if not self.db.one("SELECT 1 FROM plays LIMIT 1"):
                d.fake_plays(self.svc)
            return
        print("Montando os dados de demonstração (uns segundos)...")
        for t in ("live", "mine", "parts", "cache", "kv", "board", "plays"):       # sobrou de uma versão antiga: começa do zero
            self.db.run(f"DELETE FROM {t}")
        for job in ("sync", "meta"):
            err = self.svc.run_now(job)
            if err:
                sys.exit(err)
        r = self.db.one("SELECT * FROM mine ORDER BY ts DESC LIMIT 1")
        self.db.run("INSERT INTO live(id,started,riot_id,champ_key,match_id,data) VALUES(1,?,?,?,NULL,?)", r["ts"] // 1000, "Demo#BAN",
                    self.svc.st.champs[r["champ"]]["id"].lower(), pack(d.live_tape(unpack(r["raw"]), unpack(r["tl"]), r["pid"])))
        self.svc.link_live()
        self.svc.reanalyze(True)
        d.fake_elo(self.db, self.db.get("owner"))
        d.fake_diary(self.db)
        d.fake_board(self.svc)
        d.fake_year(self.svc)
        d.fake_plays(self.svc)

    # --- rotas -------------------------------------------------------------------
    def watched(self):
        """O que está sendo acompanhado, com o nome do campeão do jeito que ele aparece na tela."""
        v, st = self.rec.view(), self.svc.st
        if v["last"]:
            v["last"] = dict(v["last"], champ=st.champ_name(st.by_id.get(v["last"]["champ"])))
        return v

    def get(self, path, q, far=False):
        """`far`: quem pergunta é o celular. Ele olhando não quer dizer que a janela do PC está aberta."""
        svc, eng = self.svc, self.svc.engine
        one = lambda k, d=None: q.get(k, [d])[0]
        num = lambda k: int(one(k)) if (one(k) or "").isdigit() else None
        role = one("role") if one("role") in ROLES else None
        if path in ("/api/state", "/api/now") and self.window and not far:
            self.window.seen = time.time()
        if path == "/api/state":
            if not far:
                self.update.awake.set()
            return {"update": self.update.view(), "config": self.cfg.public(), "demo": self.cfg.demo, "jobs": {k: j.view() for k, j in svc.jobs.items()},
                    "live": self.watched(), "client_open": svc.client_open, "meta_at": self.db.get("meta_at"), "riot_id": self.db.get("riot_id"), "icon": self.db.get("icon"),
                    "rank": self.db.get("rank") or [], "mine": self.db.one("SELECT COUNT(*) n FROM mine")["n"], "board": self.db.one("SELECT COUNT(*) n FROM board WHERE who=?", self.db.get("owner"))["n"],
                    "role": eng.main_role(), "version": svc.st.version, "app": __version__, "windowed": bool(self.window), "away": self.db.away(), "together": together.state(), "film": svc.film.view(), "phase": svc.draft.phase, "overlay": self.overlay.view(), "elo_on": svc.gg.on, "elo_now": svc.elo(), "tilt": svc.diary.tilt(), "rest": svc.rest.view(), "done": svc.done}
        if path == "/api/now":
            hud = svc.hud.view()
            game = svc.game.info if hud else None
            if game and game.get("foe"):
                game = dict(game, duel=svc.diary.against(game["foe"]))
            if game and game.get("aram") and hud.get("mode") == cards.MODE:             # as cartas só existem no ARAM: Desordem
                game = dict(game, aram=dict(game["aram"], cards=svc.cards.view(game["champ"])))
            return dict(svc.draft.view(), ai=svc.ai.view(), hud=hud, game=game, scout=svc.scout.view() if hud else None, scene=self.scene if self.cfg.demo else None, focus=svc.focus())
        if path == "/api/phone":                     # o celular, em Ajustes. A regra do firewall é uma pergunta demorada, então só vem quando pedida
            return self.phone.view(bool(one("wall")))
        if path == "/api/overlay":
            self.overlay.seen = time.time()
            return dict(panels.view(svc, self.overlay.edit), tab=self.overlay.tab)
        if path == "/api/static":
            return dict(svc.st.public(), dims=DIM_NAMES, elos=[[k, v[1], v[2]] for k, v in ELOS.items()])
        if path == "/api/recommend":
            self.need_static()
            return eng.recommend(role or eng.main_role(), num("enemy"), one("mode", "equilibrado"))
        many = lambda k: [int(x) for x in (one(k) or "").split(",") if x.isdigit()]
        if path == "/api/card":
            self.need_static()
            return eng.card(num("champ") or 0, role or eng.spot(num("champ")), num("enemy"))
        if path == "/api/elo":                       # a trajetória; com past=1, também o que o OP.GG tem das temporadas passadas
            past = ladder.fetch(svc) if one("past") else None
            return dict(ladder.path(svc, one("queue") if one("queue") in ladder.QUEUES else "RANKED_SOLO_5x5"), **(past or {}))
        if path == "/api/spots":                     # as rotas de um campeão ou, sem campeão, os que você mais joga e onde
            self.need_static()
            if num("champ"):
                return {"champ": num("champ"), "spots": eng.spots(num("champ"))}
            own = [{"champ": c, "role": r, "n": n, "w": w} for c, x in eng.data()["own"].items() for r, (n, w) in x.items()]
            return {"mine": sorted(own, key=lambda x: -x["n"])[:8]}
        if path == "/api/builds":                    # as opções com taxa; pros e mains vêm à parte, porque demoram mais
            self.need_static()
            live = dict(live=svc.hud.seen, have=svc.hud.bag) if one("live") and svc.hud.view() else {}
            return svc.builds.view(num("champ") or 0, role or eng.spot(num("champ")), num("enemy"), many("foes"), how=one("how"), **live)
        if path == "/api/mains":
            self.need_static()
            return {"list": svc.pros.mains(num("champ") or 0, role or eng.spot(num("champ")))}
        if path == "/api/pros":
            self.need_static()
            return svc.pros.pros(num("champ") or 0, role or eng.spot(num("champ")))
        if path == "/api/ranks":                     # o elo dos pros, depois da lista e em levas: são alguns pedidos por jogador
            self.need_static()
            return svc.pros.ranks(num("champ") or 0, role or eng.spot(num("champ")))
        if path == "/api/tiers":
            self.need_static()
            return eng.lab.tiers()
        if path == "/api/table":
            self.need_static()
            return {"role": role or eng.main_role(), "list": eng.lab.everyone(role or eng.main_role())}
        if path == "/api/pool":
            self.need_static()
            r = role or eng.main_role()
            return dict(eng.lab.pool(r, num("size") or 3, many("keep"), many("avoid")), saved=self.cfg["pool"].get(r, []))
        if path == "/api/bans":
            self.need_static()
            r = role or eng.main_role()
            return {"role": r, "from": [c for c, _ in eng.lab.usual(r)], "list": eng.lab.bans(r, eng.lab.usual(r), limit=10)}
        if path == "/api/aram":
            self.need_static()
            return dict(svc.aram.build(num("champ") or 0), cards=svc.cards.view(num("champ") or 0))
        if path == "/api/arena":
            self.need_static()
            svc.cards.refresh()
            return svc.arena.view(num("champ") or 0)
        if path == "/api/macro":
            out = svc.coach(role, num("champ"))
            out["mates"] = [dict(x, title=GENERIC.get(x["code"], x["title"])) for x in out["mates"]]
            return out
        if path == "/api/sevens":                    # o Coach fase a fase
            return svc.sevens(role, num("queue"))
        if path == "/api/duels":                     # o caderno de confrontos
            return svc.diary.book()
        if path == "/api/trust":                     # a previsão do draft contra o resultado
            return svc.diary.trust()
        if path == "/api/year":                      # o calendário, a hora e as duplas do Início
            return svc.year.view()
        if path == "/api/matches":
            out = []
            for r in self.db.all("SELECT match_id,ts,queue FROM mine ORDER BY ts DESC"):
                rep = svc.report(r["match_id"])
                out.append({"id": r["match_id"], "ts": r["ts"], "queue": r["queue"], "live": rep["live"],
                            **{k: rep[k] for k in ("champ", "opp", "role", "win", "kda", "cs", "duration", "items")},
                            **({k: me[k] for k in ("note", "place", "best")} if (me := next((p for p in rep.get("ten") or [] if p["me"]), None)) else {}),
                            "top": rep["findings"][0]["title"] if rep["findings"] else None, "high": next((h["title"] for h in rep.get("high") or [] if h["score"] >= 45), None)})
            return out
        if path == "/api/board":                     # todas as partidas, de qualquer modo
            return board.view(svc, one("kind", ""), max(10, min(2000, num("n") or 40)))
        if path == "/api/board/game":                # o placar inteiro de uma delas
            return board.game(svc, one("id", ""))
        if path == "/api/clips":
            return svc.clips.view()
        if path == "/api/film":
            return svc.film.view()
        if path == "/api/highlights":
            return svc.highlights(num("last") or 0)
        if path == "/api/match":
            rep = svc.report(one("id", ""))
            if not rep:
                raise KeyError("Essa partida não está no banco.")
            row = self.db.one("SELECT ts,coach FROM mine WHERE match_id=?", one("id"))
            return dict(rep, id=one("id"), ts=row["ts"], coach=row["coach"], said=svc.diary.said(one("id")), tilt=svc.diary.tilt(one("id")), duel=svc.diary.against(rep["opp"]), graves=svc.graves(rep["role"]), roast=self.db.get(f"roast:{one('id')}"), **svc.deep(one("id")))
        if path == "/api/style":
            return self.style(role)
        raise KeyError("Rota desconhecida.")

    def need_static(self):
        if not self.svc.st.ready:
            self.svc.st.refresh()
        elif self.svc.st.outdated:
            try:
                self.svc.st.refresh()
            except (OSError, ValueError, KeyError):
                pass                                     # sem internet: segue com o que tem

    def style(self, role):
        eng = self.svc.engine
        v = eng.my_vector(role)
        reps, errs = self.svc.repeats(role)
        errs = [dict(e, title=GENERIC.get(e["code"], e["title"])) for e in errs]
        pool = {}
        for r in eng.data()["me"]:
            if role and r["role"] != role:
                continue
            p = pool.setdefault(r["champ"], [0, 0])
            p[0] += 1
            p[1] += r["win"]
        return {"role": v["role"], "asked": role, "games": v["games"], "vec": dict(zip(DIMS, v["observed"])), "prefs": self.cfg["prefs"],
                "reviewed": len(reps), "wins": [int(r["win"]) for r in reps],
                "errors": errs[:8],
                "pool": sorted(({"champ": c, "n": n, "w": w} for c, (n, w) in pool.items()), key=lambda x: -x["n"])}

    def sim(self, b):
        """Simulador: qualquer draft, meio cheio ou completo, com a mesma conta da partida de verdade."""
        eng, lab = self.svc.engine, self.svc.engine.lab
        role = b.get("role") if b.get("role") in ROLES else eng.main_role()
        side = lambda k: {r: to_int(c) for r, c in (b.get(k) if isinstance(b.get(k), dict) else {}).items() if r in ROLES and c}
        ours, theirs, banned = side("ours"), side("theirs"), {to_int(c) for c in b.get("bans") or []}
        mates = {r: c for r, c in ours.items() if r != role}
        taken = set(mates.values()) | set(theirs.values()) | banned              # o que você já escolheu segue na lista, para comparar
        anyone = bool(b.get("anyone"))
        table, how = (role, theirs.get(role), mates, theirs, taken), dict(anyone=anyone, limit=8)
        res, whole = self.svc.picks.fast(*table, **how) if b.get("fast") else (self.svc.picks.best(*table, **how), True)
        picks = [dict(c, chance=lab.estimate(dict(mates, **{role: c["champ"]}), theirs, None if anyone else role, fresh=c["champ"])["p"] if theirs else None) for c in res["list"]]
        full = len(ours) == 5 and len(theirs) == 5
        return {"role": role, "chance": lab.estimate(ours, theirs, role) if ours and theirs else None, "picks": picks, "whole": whole, "from_pool": res["from_pool"],
                "notes": lab.notes(ours.values(), theirs.values()), "curve": lab.curve(ours, theirs) if full else None, "teams": self.svc.teams.view(ours, theirs) if ours or theirs else None,
                "bans": lab.bans(role, lab.usual(role), skip=taken | set(ours.values()))}

    def post(self, path, b):
        svc = self.svc
        if path == "/api/settings":
            if self.cfg.demo and set(b) - FREE_IN_DEMO:
                raise ValueError("No modo demo só dá para mexer no estilo e nos painéis. Feche e abra o Nome Banido normal para usar a sua conta.")
            before, elo = [self.cfg[k] for k in ("my_matches", "queues", "lol_dir")], self.cfg["elo"]
            self.cfg.update(b)
            if elo != self.cfg["elo"]:
                svc.filter()
            if before != [self.cfg[k] for k in ("my_matches", "queues", "lol_dir")]:
                svc.start("sync")
            return self.cfg.public()
        if path in ("/api/sync", "/api/meta"):
            return {"started": svc.start("sync" if path == "/api/sync" else "meta")}
        if path == "/api/demo" and self.cfg.demo:        # troca a cena do modo demo
            self.scene = str(b.get("scene"))
            c, svc.hud.at = svc.client, 0
            c.aram, c.arena, c.to_ban, c.locked, c.hover = self.scene.startswith("aram"), self.scene.startswith("arena"), self.scene == "ban", 103 if self.scene in ("travado", "arena", "urf") else 0, 0
            c.special = ("URF", 11, "Ultra Rápido e Furioso") if self.scene == "urf" else None
            c.one, c.bench, c.rolls, c.given = 103, [61, 32, 22, 114, 412], 1, [202, 22, 134] if self.scene == "aramcartas" else []
            c.since, c.said, c.marked = time.time(), None, 0
            svc.draft.play(c.mode())
            c.stage = "InProgress" if self.scene.endswith("jogo") else {"saguao": "Lobby", "fila": "Matchmaking", "achou": "ReadyCheck"}.get(self.scene, "ChampSelect")
            if c.stage == "InProgress":
                self.clock = [time.time(), float(b.get("t") or 1330)]
                self.play()
            return {"ok": True}
        if path == "/api/sim":
            self.need_static()
            return self.sim(b)
        if path == "/api/picks":                     # os melhores picks de uma mesa montada na mão, joguem eles com quem jogarem
            self.need_static()
            role = b["role"] if b.get("role") in ROLES else svc.engine.main_role()
            ours, theirs = ([to_int(c) for c in b.get(k) or [] if c] for k in ("ours", "theirs"))
            foe = to_int(b.get("foe") or 0) or None
            table, how = (role, foe, ours, theirs, {*ours, *theirs, foe}), dict(anyone=bool(b.get("anyone", True)), limit=max(1, min(30, to_int(b.get("limit") or 12))))
            res, whole = svc.picks.fast(*table, **how) if b.get("fast") else (svc.picks.best(*table, **how), True)      # a tela pede a rápida primeiro, e a inteira em seguida se precisar
            return dict(res, role=role, whole=whole)
        if path == "/api/advise":                    # a opinião da IA sobre o campeão: na seleção que está aberta, ou em uma mesa montada na mão
            self.need_static()
            if b.get("here"):
                return {"ok": svc.ai.eye(svc.draft.now or {}, (svc.draft.now or {}).get("firm") or (), ask=True)}
            role = b["role"] if b.get("role") in ROLES else svc.engine.main_role()
            ours, theirs = ([to_int(c) for c in b.get(k) or [] if c] for k in ("ours", "theirs"))
            foe = to_int(b.get("foe") or 0) or None
            table = (role, foe, ours, theirs, {*ours, *theirs, foe})
            mine, others = (svc.picks.best(*table, anyone=x, limit=8)["list"] for x in (False, True))
            return svc.ai.advise(role, foe, ours, [*([foe] if foe else []), *(c for c in theirs if c != foe)], (), mine, others)
        if path == "/api/olho":                      # o que o leitor de tela viu no ARAM: Desordem
            return svc.eye.hear(b)
        if path == "/api/rest":                      # você dispensou o aviso de pausa
            svc.rest.close()
            return {"ok": True}
        if path == "/api/roast":                     # Me xinga e Me elogia
            return roast.write(svc, str(b.get("id") or ""), str(b.get("how") or ""))
        if path == "/api/duels":                     # a sua anotação sobre um campeão
            return svc.diary.write(to_int(b.get("champ") or 0), b.get("text"))
        if path == "/api/front":                     # a análise acabou de abrir: a janela aparece, sem tirar o teclado de ninguém
            return {"ok": bool(self.window and svc.free() and self.window.front())}
        if path == "/api/focus":
            if not b.get("key"):
                self.cfg.update({"focus": {}})
                return {"focus": None}
            if str(b["key"])[:1] in sevens.SPANS:                    # um número da aba Fase a fase
                base, goal = sevens.aim(svc.sevens(b.get("role") or None, to_int(b.get("queue") or 0) or None), b["key"])
                self.cfg.update({"focus": {"key": b["key"], "since": int(time.time()), "base": round(base, 2), "goal": goal}})
                return {"focus": self.cfg["focus"]}
            now = svc.coach(b.get("role") or None, b.get("champ") or None)
            top = next((t for t in now["top"] if t["key"] == b["key"]), None)
            if not top:
                raise ValueError("Esse treino não está mais entre os três. Atualize a tela.")
            base = next(x["me"] for x in now["stats"] if x["key"] == b["key"])
            self.cfg.update({"focus": {"key": b["key"], "since": int(time.time()), "base": round(base, 2), "goal": top["goal"]}})
            return {"focus": self.cfg["focus"]}
        if path == "/api/send":
            self.need_static()
            role = b.get("role") if b.get("role") in (*ROLES, "ARAM", "ARENA") else svc.engine.spot(to_int(b["champ"]))
            svc.draft.send(to_int(b["champ"]), role, to_int(b["enemy"]) if b.get("enemy") else None, str(b["id"]) if b.get("id") else None, b.get("parts"),
                           [to_int(c) for c in b["foes"]] if b.get("foes") else None, by_hand=True)
            return svc.draft.view()["sent"]
        if path == "/api/follow":                    # no meio da partida: o painel de próximo item passa a seguir outra build
            champ = to_int(b["champ"])
            role = b["role"] if b.get("role") in ROLES else svc.engine.spot(champ)
            o = svc.builds.pick(champ, role, to_int(b["enemy"]) if b.get("enemy") else None, str(b.get("id")))
            if not o:
                raise ValueError("Essa build não está mais na lista. Atualize a tela e escolha de novo.")
            svc.draft.used, svc.hud.build = {"champ": champ, "option": o}, svc.builds.follow(o)
            return {"ok": True}
        if path == "/api/pick":                      # o seu clique em Escolher ou Confirmar
            self.need_static()
            return svc.draft.take(to_int(b["champ"]), bool(b.get("lock")))
        if path == "/api/ban":                       # o seu clique em Banir. Sem lock, só mostra para o time
            self.need_static()
            return svc.draft.veto(to_int(b["champ"]), bool(b.get("lock")))
        if path == "/api/bench":                     # pega um campeão do banco do ARAM
            self.need_static()
            return svc.draft.grab(to_int(b["champ"]))
        if path == "/api/reroll":
            return svc.draft.reroll()
        if path == "/api/queue":                     # aceitar, recusar, entrar e sair da fila: sempre um toque seu
            return svc.lobby.act(str(b.get("do") or ""))
        if path == "/api/phone":                     # ligar, conectar e tirar celulares. Só pela janela do PC
            p = self.phone
            if "on" in b:
                p.turn(bool(b["on"]), bool(b.get("fresh")))
            if b.get("invite"):
                p.invite()
            if b.get("forget"):
                p.forget(str(b["forget"]))
            if b.get("wall"):
                p.release()
            return p.view(bool(b.get("wall")))
        if path == "/api/spells":                    # troca o D pelo F, ou põe os dois pedidos
            ids = [to_int(x) for x in b.get("ids") or []]
            return svc.draft.wear(ids) if len(ids) == 2 else svc.draft.swap()
        if path == "/api/pros":                      # a janela consultou a Leaguepedia e trouxe as linhas
            self.need_static()
            if b.get("error"):
                svc.pros.slow_down()
                return {"ok": True}
            champ = to_int(b["champ"])
            role = b["role"] if b.get("role") in ROLES else svc.engine.spot(champ)
            out = svc.pros.take(champ, role, b.get("rows") or [])
            svc.draft.relist(champ, role)
            return out
        if path == "/api/ai":
            self.need_static()
            role = b["role"] if b.get("role") in ROLES else svc.engine.spot(to_int(b["champ"]))
            now = svc.draft.now if svc.draft.phase == "ChampSelect" else svc.game.info if svc.hud.view() else None
            ours = (now or {}).get("mates") or (now or {}).get("ours") if (now or {}).get("role") == role else None
            return svc.ai.build(to_int(b["champ"]), role, to_int(b["enemy"]) if b.get("enemy") else None, [to_int(c) for c in b.get("foes") or []], ours)
        if path == "/api/lanes":                     # troca dois do mesmo time de rota, ou desfaz as trocas
            if b.get("reset"):
                svc.seats.auto()
            else:
                svc.seats.swap(b.get("side"), b.get("a"), b.get("b"))
            if svc.hud.view():
                svc.game.redo()
            svc.draft.hurry()
            return {"ok": True}
        if path == "/api/hud":
            c = self.cfg
            if "edit" in b:
                self.overlay.edit = bool(b["edit"])
            if "menu" in b:
                c.update({"hud_menu": bool(b["menu"])})
            if "tab" in b and self.cfg.demo:         # nos testes não tem tecla de verdade para segurar
                self.overlay.tab = bool(b["tab"])
            if b.get("reset"):
                c.update({"hud_pos": {}, "map_place": None})
            elif b.get("pos"):
                c.update({"hud_pos": {**c["hud_pos"], **b["pos"]}})
            if "map" in b:                               # o minimapa que você ajeitou na mão, ou None para voltar à conta
                c.update({"map_place": b["map"]})
            if "map" in (b.get("show") or {}):
                c.update({"map_blink": (abs(c["map_blink"]) or config.DEFAULTS["map_blink"]) * (1 if b["show"]["map"] else -1)})
            for k, on in (b.get("show") or {}).items():       # o x do painel e a barra de arrumar
                if k in config.IN_GAME and on != (c["hud_" + k] != "nao"):
                    c.update({"hud_" + k: c["hud_was"].get(k, config.usual(k))} if on else {"hud_was": {**c["hud_was"], k: c["hud_" + k]}, "hud_" + k: "nao"})
            return self.overlay.view()
        if path == "/api/update":                    # o aviso de versão nova: procurar agora, atualizar, ou "já vi"
            up = self.update
            if b.get("seen"):
                up.seen()
            elif not up.able:
                raise ValueError("Só o aplicativo instalado no Windows se atualiza sozinho. Rodando pelo código, use o git.")
            elif b.get("go"):
                return up.go()
            else:
                up.check()
            return up.view()
        if path == "/api/bye":                       # a janela avisou que está fechando (ou só recarregando)
            if self.window:
                self.window.bye = time.time()
            return {"ok": True}
        if path == "/api/show":                      # abriram o app de novo: mostra a janela em vez de duplicar
            return {"shown": bool(self.window and self.window.open())}
        if path == "/api/together":
            (together.enable if b.get("on") else together.disable)()
            return {"together": together.state()}
        if path == "/api/shortcut":
            window.make_shortcut()
            return {"ok": True}
        if path == "/api/quit":
            threading.Timer(.3, self.quit).start()
            return {"ok": True}
        if path == "/api/replay":
            svc.clips.watch(b.get("id", ""), b.get("t", 0))
            return {"ok": True}
        if path == "/api/clips":
            svc.clips.record(b.get("id", ""), b.get("moments") or [])
            return {"ok": True}
        if path == "/api/film/test":
            return svc.film.test()
        if path in ("/api/clips/enable", "/api/clips/stop", "/api/clips/folder"):
            {"enable": svc.clips.enable, "stop": svc.clips.halt.set, "folder": svc.clips.open_folder}[path.rsplit("/", 1)[1]]()
            return {"ok": True}
        if path == "/api/ask":
            return {"text": svc.ask(str(b.get("id") or ""), b.get("q"), b.get("log") or [], GENERIC, b.get("role") if b.get("role") in ROLES else None)}
        if path in ("/api/coach", "/api/summary"):
            text = svc.recap(str(b.get("id", "")))
            if path == "/api/summary":
                return {"text": coach.system(self.cfg["coach_level"]) + "\n\nDOSSIÊ\n" + text}
            if not svc.ai.who:
                raise ValueError("Falta uma chave de IA em Ajustes. Sem ela, use o botão de copiar o resumo.")
            return {"text": svc.write_coach(b["id"], text)}
        raise KeyError("Rota desconhecida.")


GENERIC = {
    "gank": "Morrer para ganks na rota", "solo": "Perder o mano a mano na rota", "pego": "Ser pego longe do time",
    "objetivo": "Morrer logo antes de um objetivo", "tilt": "Renascer e morrer de novo", "ouro": "Morrer com ouro sem gastar",
    "cs10": "Ficar atrás no farm até os 10 minutos", "farm": "Farm abaixo da média da rota", "cslate": "Parar de farmar depois da fase de rotas",
    "visao": "Pouca visão", "kp": "Ficar longe das lutas do time", "morto_obj": "Estar morto na hora do objetivo", "throw": "Desperdiçar a vantagem",
    "recompensa": "Morrer depois de emendar abates", "defesa": "Não comprar defesa contra quem mais causa dano", "vida": "Ficar em campo quase sem vida",
    "inferior": "Lutar em desvantagem numérica", "item": "Primeiro item atrasado",
    "ausente": "Estar longe na hora do objetivo", "atrasado": "Chegar em cima da hora no objetivo", "viagem": "Sair da rota e voltar sem nada", "preso": "Não sair da rota para ajudar", "fora_luta": "Deixar o time lutar com um a menos",
    "converter": "Ganhar a luta e não levar nada", "esquecida": "Esquecer uma rota inteira", "sem_resposta": "Não responder às jogadas do caçador deles", "selva_lenta": "Farm da selva atrás do rival", "invadido": "Selva invadida",
    "golpear": "Perder a disputa do objetivo", "rota": "Sair da fase de rotas atrás", "primeiro": "Ser o primeiro a cair nas lutas", "parado": "Minutos sem render nada", "de_graca": "Morrer de graça", "ganancia": "Ficar tempo demais depois da jogada",
    "bolso": "Segurar ouro por minutos", "sem_gastar": "Ir para o objetivo com o item no bolso", "plateia": "Aliado cair do lado sem ajuda", "insistiu": "Insistir na rota que já virou", "um_lado": "Jogar só para um lado do mapa",
    "escapou": "Deixar a rota escapar", "laterais": "Largar as ondas das laterais", "demora": "Deixar o objetivo esperando com vantagem", "pouca_pressao": "Aparecer pouco nas rotas", "lateral_vazia": "Ficar na lateral sem derrubar torre",
    "risco": "Andar sozinho do lado deles", "em_menor": "Aceitar luta com menos gente", "abriu": "Morrer logo antes de um objetivo", "pego_ali": "Ser pego sozinho", "visao_time": "Pouca visão",
    "aproveitar": "Ganhar lutas e não levar nada", "torre_gratis": "Torres que caem sem defesa e sem troca", "picado": "Entrar um de cada vez nas lutas", "aram": "Todo mundo parado no meio", "fechar": "Não fechar partida ganha"}


def handler(app):
    class H(BaseHTTPRequestHandler):
        protocol_version, extra = "HTTP/1.1", ()

        def log_message(self, *a):
            pass

        def finish(self):
            super().finish()
            app.db.close()

        def reply(self, code, body, ctype="application/json; charset=utf-8"):
            if not isinstance(body, bytes):
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            for k, v in self.extra:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def allowed(self):
            """Barra site malicioso tentando falar com o app local (DNS rebinding)."""
            return (self.headers.get("Host") or "").rsplit(":", 1)[0] in ("127.0.0.1", "localhost")

        def guard(self, fn):
            try:
                with app.svc.gg.rush("frente"):          # a tela que você abriu não espera o que o app adianta por conta própria
                    out = fn()
                self.reply(200, out)
            except KeyError as e:
                self.reply(404, {"error": str(e.args[0])})
            except (ValueError, RuntimeError) as e:
                self.reply(400, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:
                import traceback
                traceback.print_exc()
                self.reply(500, {"error": f"Erro interno: {e}"})

        def icon(self, path):
            """/img/champ/103/40.png: os ícones dos painéis, já no tamanho."""
            try:
                _, kind, key, size = path.strip("/").split("/")
                self.reply(200, app.icons.get(kind, int(key), int(size.split(".")[0])), "image/png")
            except (KeyError, ValueError, OSError):
                self.reply(404, b"404", "text/plain")

        def video(self, key):
            """/clip/c12.webm: um vídeo da lista, em pedaços, que é como o player pede para poder avançar."""
            f = app.svc.clips.file(key)
            return self.stream(f) if f else self.reply(404, b"404", "text/plain")

        def stream(self, f):
            size, m = f.stat().st_size, re.fullmatch(r"bytes=(\d*)-(\d*)", (self.headers.get("Range") or "").strip())
            a, b = 0, size - 1
            if m and (m.group(1) or m.group(2)):
                a, b = (int(m.group(1)), min(size - 1, int(m.group(2) or size - 1))) if m.group(1) else (max(0, size - int(m.group(2))), size - 1)
                if a > b:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    return self.end_headers()
            self.send_response(206 if m else 200)
            for k, v in (("Content-Type", "video/mp4" if f.suffix == ".mp4" else "video/webm"), ("Content-Length", str(b - a + 1)), ("Accept-Ranges", "bytes"), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"), *([("Content-Range", f"bytes {a}-{b}/{size}")] if m else [])):
                self.send_header(k, v)
            self.end_headers()
            try:
                with open(f, "rb") as h:
                    h.seek(a)
                    left = b - a + 1
                    while left > 0:
                        part = h.read(min(left, 262144))
                        if not part:
                            break
                        self.wfile.write(part)
                        left -= len(part)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                self.close_connection = True               # o player desistiu desse pedaço para pedir outro

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {"error": "Host não permitido."})
            u = urlsplit(self.path)
            if u.path.startswith("/clip/"):
                return self.video(u.path[6:])
            if u.path.startswith("/img/"):
                return self.icon(u.path)
            if u.path.startswith("/api/"):
                return self.guard(lambda: app.get(u.path, parse_qs(u.query)))
            self.file(u.path.lstrip("/") or "index.html")

        def file(self, name):
            f = (WEB / name).resolve()
            if WEB not in f.parents or not f.is_file():
                return self.reply(404, b"404", "text/plain")
            if f.suffix == ".mp4":                       # o iPhone só toca vídeo que venha em pedaços
                return self.stream(f)
            # o registro do Windows às vezes diz outra coisa, então os que importam ficam fixos
            ctype = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".woff2": "font/woff2"}.get(f.suffix) or mimetypes.guess_type(f.name)[0] or "application/octet-stream"
            self.reply(200, f.read_bytes(), ctype + ("; charset=utf-8" if ctype.startswith("text/") else ""))

        def body(self):
            """O que veio no pedido. None se ele não serve, e aí a resposta já foi."""
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(min(n, 1_000_000))
            # o header próprio força preflight: outro site não consegue mandar comando para o app
            if not self.allowed() or self.headers.get("X-Fita") != "1":
                return self.reply(403, {"error": "Pedido bloqueado."})
            try:
                body = json.loads(raw or b"{}")
            except ValueError:
                return self.reply(400, {"error": "JSON inválido."})
            if not isinstance(body, dict):
                return self.reply(400, {"error": "O pedido precisa ser um objeto."})
            return body

        def do_POST(self):
            b = self.body()
            if b is not None:
                self.guard(lambda: app.post(urlsplit(self.path).path, b))
    return H


def phone_handler(app):
    """Quem atende o celular (phone.py). O endereço de cada aparelho é /c/<código dele>/, e sem um código que esteja na lista só saem a página de entrada e os arquivos dela."""
    class P(handler(app)):
        timeout = 60                                         # celular que dormiu não segura uma conexão para sempre
        extra = (("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "DENY"))         # o código está no endereço: ele não vai junto para site nenhum

        def setup(self):
            super().setup()
            app.phone.lines.add(self.connection)

        def finish(self):
            app.phone.lines.discard(self.connection)
            super().finish()

        def allowed(self):
            """Só a rede de casa, e só pelo número dela: um site de fora que aponte para cá chega com o nome dele."""
            return app.phone.on and phone.home(self.client_address[0]) and phone.home((self.headers.get("Host") or "").rsplit(":", 1)[0])

        def split(self):
            """(código, caminho) do pedido."""
            path = urlsplit(self.path).path
            m = re.fullmatch(r"/c/([\w-]{10,60})(/.*)?", path)
            return (m.group(1), m.group(2) or "") if m else (None, path)

        def out(self):
            return self.reply(401, {"error": "Este celular não está mais na lista. No PC, abra Ajustes, No celular, e leia o código de novo.", "out": True})

        def do_GET(self):
            if not self.allowed():
                return self.reply(403, {"error": "Só na rede de casa."})
            token, path = self.split()
            if path.startswith(("/api/", "/clip/")):
                if not token or not app.phone.known(token):
                    return self.out()
                if path.startswith("/clip/"):
                    return self.video(path[6:])
                if path not in phone.READ:
                    return self.reply(404, {"error": "Isso só abre no PC."})
                return self.guard(lambda: self.trim(path, app.get(path, parse_qs(urlsplit(self.path).query), far=True)))
            if token and not path:                           # sem a barra no fim, os endereços da página não fecham
                self.send_response(302)
                self.send_header("Location", f"/c/{token}/")
                self.send_header("Content-Length", "0")
                return self.end_headers()
            if path == "/" or path.startswith("/p/"):
                return self.file("celular.html")
            return self.file(path.lstrip("/")) if not token else self.reply(404, b"404", "text/plain")

        @staticmethod
        def trim(path, v):
            """O que é só do PC não sai dele."""
            if path == "/api/state":
                return phone.slim(v)
            if path == "/api/now":                           # com a hora do PC, porque o relógio do celular pode estar uns segundos fora
                q = app.svc.lobby.view(v["phase"])
                return dict(v, at=time.time(), lobby=q, load=phone.loading(app.svc, v["hud"]), phase=q["state"] if q else v["phase"])
            if path == "/api/clips":
                return {k: x for k, x in v.items() if k != "folder"}
            return v

        def do_POST(self):
            token, path = self.split()
            b = self.body()
            if b is None:
                return
            if path == "/entrar" and not token:
                return self.guard(lambda: {"token": app.phone.enter(b, self.headers.get("User-Agent") or "")})
            if not token or not app.phone.known(token):
                return self.out()
            if path == "/sair":
                return self.guard(lambda: app.phone.leave(token) or {"ok": True})
            if path not in phone.WRITE:
                return self.reply(404, {"error": "Isso só dá para fazer no PC."})
            if path == "/api/settings":
                if set(b) - phone.TUNE:
                    return self.reply(403, {"error": "Esse ajuste só muda no PC."})
                return self.guard(lambda: app.post(path, b) and {"ok": True})
            self.guard(lambda: app.post(path, b))
    return P


def ask(port, path, body=None):
    """Conversa com uma cópia do app que já esteja aberta nessa porta."""
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", json.dumps(body).encode() if body is not None else None, {"X-Fita": "1"})
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=3) as r:
        return json.loads(r.read())


def open_port(host, port, make, demo=False, insist=0):
    """Um por vez. Se já tem um igual aberto, mostra a janela dele; se é outra versão, pede para ela fechar.
    `insist`: por quantos segundos esperar só a primeira porta, que é onde a janela já aberta está olhando."""
    for _ in range(insist * 4):
        try:
            return Server((host, port), make), port
        except OSError:
            time.sleep(.25)
    for p in range(port, port + 6):
        try:
            return Server((host, p), make), p
        except OSError:
            try:
                other = ask(p, "/api/state")
            except (OSError, ValueError):
                continue
            if "jobs" not in other:
                continue
            try:
                if other.get("app") == __version__ and other.get("demo") == demo and ask(p, "/api/show", {}).get("shown"):
                    sys.exit(0)
                ask(p, "/api/quit", {})
                for _ in range(24):
                    time.sleep(.25)
                    try:
                        return Server((host, p), make), p
                    except OSError:
                        pass
            except (OSError, ValueError):
                print("! Há uma versão antiga aberta em outra janela preta. Feche quando puder.")
    window.alert(f"Não achei uma porta livre entre {port} e {port + 5}. Feche as outras janelas do app e tente de novo.")
    sys.exit(1)


def close_open(port):
    """Pede para qualquer cópia aberta fechar e espera ela sair. O instalador chama isto antes de trocar os arquivos."""
    busy = []
    for p in range(port, port + 6):
        try:
            if "jobs" in ask(p, "/api/state"):
                ask(p, "/api/quit", {})
                busy.append(p)
        except (OSError, ValueError):
            pass
    for _ in range(40):
        if not busy:
            return
        time.sleep(.25)
        for p in list(busy):
            try:
                ask(p, "/api/now")
            except (OSError, ValueError):
                busy.remove(p)


class Server(ThreadingHTTPServer):
    """No Windows, o reuso de endereço padrão deixa DOIS programas na mesma porta e o navegador cai no antigo."""
    allow_reuse_address = sys.platform != "win32"

    def handle_error(self, request, client_address):
        """A janela fecha a conexão no meio quando troca de tela. Isso não é erro e não precisa encher o arquivo de mensagens."""
        if not isinstance(sys.exc_info()[1], ConnectionError):
            super().handle_error(request, client_address)

    def server_bind(self):
        if sys.platform == "win32":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def draw_panels(url):
    """Roda só os painéis por cima do jogo."""
    if window.EXE:
        for name, folder in (("TCL_LIBRARY", "tcl8.6"), ("TK_LIBRARY", "tk8.6")):
            os.environ[name] = str(window.EXE.parent / "runtime" / "tcl" / folder)
    from fita import overlay
    overlay.Overlay(url).root.mainloop()


def main():
    ap = argparse.ArgumentParser(description="Nome Banido: coach pessoal de League of Legends")
    ap.add_argument("--demo", action="store_true", help="abre com dados inventados, sem precisar do jogo")
    ap.add_argument("--port", type=int, default=8420)
    ap.add_argument("--browser", action="store_true", help="abre no navegador em vez da janela própria")
    ap.add_argument("--no-browser", action="store_true", help="não abre nada, só o servidor")
    ap.add_argument("--overlay", metavar="URL", help=argparse.SUPPRESS)      # o executável chama a si mesmo para desenhar os painéis
    ap.add_argument("--sound", nargs=3, help=argparse.SUPPRESS)              # e para gravar o som da partida
    ap.add_argument("--janela", metavar="N:PORTA", help=argparse.SUPPRESS)   # a versão que saiu deixa a janela dela aberta para esta. N zero: não tinha janela
    ap.add_argument("--depois", type=int, help=argparse.SUPPRESS)            # quem espera é o executável
    ap.add_argument("--quit", action="store_true", help="fecha a cópia que estiver aberta")
    a = ap.parse_args()
    if a.overlay:
        return draw_panels(a.overlay)
    if a.sound:
        return sound.main(*a.sound)
    if a.quit:
        return close_open(a.port)
    if sys.stdout is None:                             # aberto sem janela preta: as mensagens vão para um arquivo
        config.DATA.mkdir(parents=True, exist_ok=True)
        f = config.DATA / "fita.log"
        sys.stdout = sys.stderr = open(f, "a" if f.exists() and f.stat().st_size < 1_000_000 else "w", encoding="utf-8", buffering=1)
        print(time.strftime("\n--- %d/%m/%Y %H:%M"))
    late = {}                                          # a porta vem antes do app: só uma cópia mexe no banco por vez
    heir = [int(x) if x.isdigit() else 0 for x in f"{a.janela or ''}:{a.port}".split(":")[:2]] if a.janela else None
    if heir:
        a.port, a.no_browser = heir[1] or a.port, not heir[0]
    srv, port = open_port("127.0.0.1", a.port, lambda *x: late["make"](*x), a.demo, 25 if heir else 0)
    app = App(a.demo)
    late["make"] = handler(app)
    srv.daemon_threads = True
    app.quit = srv.shutdown
    app.update.spot = lambda: f"{app.window.proc.pid if app.window and app.window.proc else 0}:{port}"
    app.begin()
    url = f"http://127.0.0.1:{port}"
    print(f"Nome Banido {__version__} rodando em {url}  (Ctrl+C para fechar)")
    app.phone.begin()
    if app.overlay.ok:
        app.overlay.start(url)
        app.svc.eye.url = url
        threading.Thread(target=app.overlay.watch, args=(app.stop,), daemon=True).start()
    if a.browser:
        threading.Timer(.6, webbrowser.open, (url,)).start()
    elif not a.no_browser:
        app.window = window.Window(url)
        if heir:
            app.window.adopt(heir[0])
        if heir or app.window.open():
            threading.Thread(target=app.window.watch, args=(app.stop, lambda: bool(app.rec.session), app.quit), daemon=True).start()
        else:
            app.window = None
            print("Não achei o Edge nem o Chrome para fazer a janela, então abri no navegador padrão.")
            webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    print("\nFechando.")
    app.stop.set()
    app.phone.close()                                  # solta a porta do celular para a versão que vai entrar
    app.svc.film.close()
    app.overlay.stop()
    srv.server_close()
    app.update.approve()                               # fechou por bem: esta versão funciona
    app.update.launch()                                # se está de saída para uma versão nova, é aqui que ela abre


if __name__ == "__main__":
    main()
