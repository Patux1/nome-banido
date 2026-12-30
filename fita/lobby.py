"""A fila: o saguão, a procura e a partida encontrada. É para o celular, quando você não está na frente do PC.

Ler, o app lê. Aceitar, recusar, entrar e sair da fila só acontecem no seu toque: nada aqui se chama sozinho, porque a Riot não aprova aplicativo que aceita partida por você.
"""
import time

from .client import ClientClosed, ClientError

ANSWER = {"Accepted": "sim", "Declined": "nao"}
WAITING = ("Lobby", "Matchmaking", "ReadyCheck")


class Lobby:
    def __init__(self, svc):
        self.svc, self.last = svc, (0., None)                # (quando olhou, o que viu)

    def view(self, phase):
        """O que dizer e o que dá para apertar agora. None fora da fila. `phase` é a que o app viu na última volta: daqui para a frente quem diz é o cliente, porque a partida
        encontrada só espera uns segundos."""
        if phase not in WAITING:
            return None
        if time.monotonic() - self.last[0] < .6:             # dois aparelhos olhando não viram o dobro de perguntas ao cliente
            return self.last[1]
        now = self.svc.client.phase() or phase
        if now != phase:                                     # andou: o resto do app olha de novo já
            self.svc.draft.hurry()
        try:
            v = self.look(now) if now in WAITING else None
        except ClientError:
            v = {"state": now, "error": True}
        self.last = (time.monotonic(), v)
        return v

    def look(self, phase):
        c, soft = self.svc.client, self.soft
        queue = ((soft("/lol-gameflow/v1/session").get("gameData") or {}).get("queue")) or {}
        out = {"state": phase, "queue": queue.get("description") or queue.get("name") or ""}
        if phase == "Lobby":
            room = c.get("/lol-lobby/v2/lobby") or {}
            conf, me = room.get("gameConfig") or {}, room.get("localMember") or {}
            return dict(out, n=len(room.get("members") or []), leader=bool(me.get("isLeader")), able=bool(room.get("canStartActivity")) and bool(me.get("isLeader")) and not conf.get("isCustom"),
                        custom=bool(conf.get("isCustom")))
        s = soft("/lol-matchmaking/v1/search")
        if phase == "Matchmaking":
            return dict(out, time=round(s.get("timeInQueue") or 0), eta=round(s.get("estimatedQueueTime") or 0))
        r = soft("/lol-matchmaking/v1/ready-check") or s.get("readyCheck") or {}
        return dict(out, answer=ANSWER.get(r.get("playerResponse")), time=round(float(r.get("timer") or 0), 1))

    def soft(self, path):
        """O que o cliente não souber responder não derruba o resto."""
        try:
            got = self.svc.client.get(path)
        except ClientClosed:
            raise
        except ClientError:
            return {}
        return got if isinstance(got, dict) else {}

    def act(self, what):
        """O seu toque. Confere a fase na hora, porque entre a tela e o dedo ela pode ter mudado."""
        c = self.svc.client
        phase, need = c.phase(), {"aceitar": "ReadyCheck", "recusar": "ReadyCheck", "sair": "Matchmaking", "entrar": "Lobby"}
        if what not in need:
            raise ValueError("Não conheço esse comando.")
        if phase is None:
            raise ClientClosed()
        if phase != need[what]:
            raise ClientError({"ReadyCheck": "A partida encontrada já passou.", "Matchmaking": "Você não está mais na fila.", "Lobby": "Só dá para entrar na fila com o saguão aberto no PC."}[need[what]])
        try:
            if need[what] == "ReadyCheck":
                c.answer(what == "aceitar")
            else:
                c.search(what == "entrar")
        except ClientClosed:
            raise
        except ClientError:
            raise ClientError({"aceitar": "O LoL não recebeu o aceite. Tente de novo.", "recusar": "O LoL não recebeu a recusa.", "sair": "O LoL não deixou sair da fila agora.",
                               "entrar": "O LoL não deixou entrar na fila. Confira no PC se falta escolher rota, ou se alguém do grupo não está pronto."}[what]) from None
        self.last = (0., None)
        self.svc.draft.hurry()
        return {"ok": True}
