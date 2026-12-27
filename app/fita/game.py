"""Prepara a partida que acabou de abrir: plano, chance e a build que os painéis vão acompanhar."""
import threading
import time
import traceback

from . import modes
from .extract import ROLES
from .stats import SMITE


class Game:
    def __init__(self, svc):
        self.svc, self.key, self.info, self.args, self.turn, self.began, self.smite, self.lanes = svc, None, None, None, 0, 0, False, None

    def feed(self, g, x):
        champs = [(self.svc.st.by_id.get((p.get("rawChampionName") or "").rsplit("_", 1)[-1].lower()), p["team"], p.get("position"), p is x["me"]) for p in g["allPlayers"]]
        mode = modes.playing(g)
        key, rift = (mode.key, *((c, t) for c, t, _, _ in champs)), mode.kind == "rift"
        now = self.settled()                                     # os painéis já leram este pacote, e com ele quem está em cada rota
        if key == self.key and self.info is not None:
            if rift and now != self.lanes:                       # o jogo mostrou que alguém está em outra rota: plano, chance, build e IA são refeitos
                again, self.lanes = self.lanes is not None, now
                if again:
                    self.start()
            return
        self.key, self.info, self.svc.hud.build, self.args, self.lanes = key, {}, None, (champs, x["me"]["team"], mode), now
        self.svc.hud.spare, self.began = [], time.time() - x["s"]["t"]
        self.smite = "SummonerSmite" in str(x["me"].get("summonerSpells"))
        self.start()

    def settled(self):
        """Quem está em cada rota agora, pela última leitura dos painéis."""
        now = self.svc.seats.now
        return now["me"], tuple(sorted(now["ours"].items())), tuple(sorted(now["theirs"].items()))

    def start(self):
        self.turn += 1
        threading.Thread(target=self.prepare, args=(self.turn, *self.args), daemon=True).start()

    def redo(self):
        """Você trocou alguém de rota: refaz o plano, a chance e a build com o lugar certo de cada um."""
        if self.args:
            self.lanes = None                                    # a próxima leitura já vem com a troca, e não precisa refazer de novo
            self.start()

    def prepare(self, turn, champs, team, mode):
        svc = self.svc
        try:
            me = next(c for c, _, _, mine in champs if mine)
            foes = [c for c, t, _, _ in champs if t != team and c]
            if mode.kind == "antigo":                                 # itens, runas e habilidades de outra época, e nenhuma estatística publicada: só os números da partida valem
                self.info, foes = {"mode": "antigo", "champ": me, "name": mode.name}, []
                return
            if mode.kind == "arena":                                  # aqui não há runa nem peça de item: a build é o que comprar com o ouro de cada rodada
                foes, a = [], svc.arena.view(me)
                b, aram = a["build"] or {"boots": [], "items": [], "late": []}, svc.aram.build(me)
                build = {"cores": [{"items": [*b["boots"][:1], *b["items"]]}], "fourth": [{"id": i} for i in b["late"]], "full": b["items"], "boots": next(iter(b["boots"]), None),
                         "order": aram.get("order"), "skills": [{"id": aram.get("skills")}]}
                info = {"mode": "arena", "champ": me, "arena": a}
            elif mode.kind != "rift":
                def tell(info, build, spare=()):
                    if self.turn == turn:
                        self.info, svc.hud.build, svc.hud.spare = info, build, list(spare)
                svc.fight.sheet(me, [c for c, t, _, mine in champs if t == team and c and not mine], foes, mode, tell)
                info = None
            else:
                known = lambda same: {c: p for c, t, p, _ in champs if (t == team) == same and c and p in ROLES}
                mine = known(True)
                mine[me] = svc.seats.fix["me"] or mine.get(me) or svc.hud.hint or svc.engine.spot(me, (SMITE,) if self.smite else ())
                ours = svc.seats.sure([c for c, t, _, _ in champs if t == team], "ours", mine)
                theirs, maybe = svc.seats.place(foes, "theirs", known(False))
                role = next((r for r, c in ours.items() if c == me), mine[me])
                if len(champs) == 2 and foes:                      # um contra um: ele é o seu rival, seja qual for a rota dele
                    theirs, maybe = {role: foes[0]}, set()
                used, foe = svc.draft.used, theirs.get(role)
                option = used["option"] if used and used["champ"] == me else None
                if not option:                                      # o app abriu com a partida andando: vale a build que iria sozinha
                    ways = dict.fromkeys((svc.cfg["auto_pick"], "medida", "popular"))
                    option = next((o for k in ways for o in [svc.builds.find(me, role, foe, k, tuple(theirs.values()))] if o), None)
                if option and option["id"] == "medida":             # a sob medida acompanha: time fechado, ou rival que você corrigiu na mão
                    option = svc.builds.find(me, role, foe, "medida", tuple(theirs.values()), option.get("how")) or option
                build = svc.builds.follow(option) if option else None
                if self.turn == turn:
                    svc.hud.build = build
                brief = svc.matchup.keep(role, ours, theirs, True)
                spare = svc.tailor.spare(me, role, foe, tuple(theirs.values()), (build or {}).get("full") or ())
                if self.turn == turn:
                    svc.hud.spare = spare
                lab, d = svc.engine.lab, svc.builds.data(me, role, foe)
                plan = lab.plan(role, ours, theirs)
                chance = lab.estimate(ours, theirs, role) if theirs and not mode.drill else None
                if chance and mode.clock and self.turn == turn:      # só o Rift de verdade entra na conferência da previsão
                    svc.diary.guess(self.began, me, role, foe, chance)
                info = {"mode": "rift", "name": mode.name, "drill": mode.drill, "combos": svc.drill.combos(me, role) if mode.drill else None, "champ": me, "role": role, "foe": foe, "ours": ours, "theirs": theirs, "chance": chance, "plan": plan, "brief": brief,
                        "teams": svc.teams.view(ours, theirs), "seats": svc.seats.view(maybe), "needs": lab.needs(theirs.values()), "answers": lab.answers(me, role, d and d["guide"]), "build": build and build["option"], "spare": spare}
            if info and self.turn == turn:
                svc.hud.build, self.info = build, info
            if info and info["mode"] == "rift" and not mode.drill and self.turn == turn:       # a IA usa a sua chave: não é para gastar no treino
                svc.ai.watch(me, info["role"], info["foe"], tuple(info["theirs"].values()), info["ours"])
            for c in foes:                                    # a recarga das ultimates, para o painel de feitiços
                svc.st.kit(c)
        except (RuntimeError, OSError) as e:
            if self.turn == turn and not self.info:
                self.info = {"error": str(e), "brief": svc.matchup.last}        # o resumo da rota sai mesmo com o OP.GG fora do ar
        except Exception:
            traceback.print_exc()
        finally:
            svc.db.close()
