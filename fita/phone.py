"""O Nome Banido no celular: as mesmas telas, no navegador do aparelho, pela rede da sua casa.

Vem desligado. Ligado em Ajustes, abre uma segunda porta, à parte da que a janela do app usa: aquela continua só dentro do PC. Nesta, todo pedido precisa do código de um
aparelho que você autorizou lendo o QR, ou digitando os seis números, com o PC na sua frente. E mesmo autorizado o celular só faz o que está em READ e WRITE: ver as telas,
anotar e mexer na seleção. Ajustes, chaves, pastas e atualização ficam no PC. Nada disso passa por servidor de fora.
"""
import hashlib
import ipaddress
import re
import secrets
import socket
import subprocess
import sys
import threading
import time

from .window import EXE, NO_CONSOLE

PORTS = range(8430, 8440)
LIFE, TRIES, MOST = 300, 5, 8               # quantos segundos vale o convite, quantos erros os seis números aguentam e quantos aparelhos cabem
RULE = "Nome Banido no celular"             # o nome da regra no firewall do Windows

# o que um celular autorizado pode pedir. O que não está aqui não existe para ele
READ = {"/api/" + k for k in ("state now static recommend card elo spots builds mains pros ranks tiers table pool aram arena macro sevens duels trust year matches board board/game "
                              "clips highlights match style").split()}
WRITE = {"/api/" + k for k in ("pick ban bench reroll spells send follow lanes queue duels advise ai rest roast picks sim pros focus ask coach summary sync settings demo").split()}
TUNE = {"elo", "coach_level", "auto_pick", "pool", "weights", "min_pick", "prefs"}                     # os ajustes que moram nas telas que ele abre
SHOWN = (*sorted(TUNE), "queues", "auto_build", "send_spells", "open_review", "meta_hours", "tier_look", "film_told", "ai", "has_claude_key", "has_gemini_key")


def home(ip):
    """Endereço de rede de casa, que a internet não alcança."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.version == 4 and a.is_private


def addresses():
    """Os endereços deste PC na rede, o mais provável primeiro. Quem tem VPN ou máquina virtual tem mais de um."""
    out = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))      # não manda nada: só pergunta ao sistema por qual placa ele sairia
            out.append(s.getsockname()[0])
    except OSError:
        pass
    try:
        out += sorted((x[4][0] for x in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET, socket.SOCK_STREAM)), key=lambda ip: not ip.startswith("192.168."))
    except OSError:
        pass
    return [ip for ip in dict.fromkeys(out) if home(ip) and not ip.startswith(("127.", "169.254."))]


def named(agent):
    """Como chamar o aparelho na lista, pelo que o navegador dele conta."""
    for mark, name in (("iPhone", "iPhone"), ("iPad", "iPad")):
        if mark in agent:
            return name
    m = re.search(r"Android[^;)]*;\s*([^;)]+?)(?: Build/[^;)]*)?[;)]", agent)
    if m:
        return m.group(1).strip()[:30] if len(m.group(1).strip()) > 2 else "Android"       # o Chrome de hoje esconde o modelo e manda só um K
    return "Celular" if "Mobile" in agent else "Outro aparelho"


def slim(s):
    """O estado do app sem o que é só do PC: ajustes, pastas, outras contas e atualização."""
    s = {k: v for k, v in s.items() if k not in ("away", "together", "overlay")}
    s["config"] = {k: s["config"].get(k) for k in SHOWN}
    s["update"], s["windowed"] = {"able": False, "state": "", "version": "", "notes": [], "note": None}, False
    return s


def loading(svc, hud):
    """A partida está carregando: o seu rival, o resumo da rota e o que você já anotou. É a hora de ler, e no PC a tela inteira é do jogo."""
    d, now = svc.draft, svc.draft.now or {}
    me = now.get("locked") or now.get("champ") or now.get("hover")
    if hud or d.phase not in ("GameStart", "InProgress", "Reconnect") or not me or now.get("arena"):
        return None
    s = svc.seats.now if d.kind == "rift" else {"me": None, "theirs": {}}
    foe = s["theirs"].get(s["me"])
    return {"champ": me, "role": s["me"], "foe": foe, "theirs": list(s["theirs"].values()), "brief": svc.matchup.last, "duel": svc.diary.against(foe) if foe else None}


class Phone:
    def __init__(self, app, serve):
        """`serve(porta)` abre o servidor do celular, já com quem atende."""
        self.app, self.cfg, self.db, self.serve = app, app.cfg, app.db, serve
        self.srv, self.port, self.why, self.door, self.joined = None, 0, None, None, None        # door: o convite aberto. joined: quem acabou de entrar
        self.lock, self.list, self.saved, self.lines = threading.RLock(), None, 0, set()                 # lines: as conexões abertas agora

    on = property(lambda self: bool(self.srv))

    # --- ligar e desligar -----------------------------------------------------------
    def begin(self):
        """O app abriu: se estava ligado, volta na mesma porta, porque é ela que está no ícone do celular."""
        if self.cfg["phone"] and not self.cfg.demo:
            threading.Thread(target=self.open, args=([self.cfg["phone_port"]], 25), daemon=True).start()

    def open(self, ports, insist=0):
        """Abre na primeira porta livre. `insist`: por quantos segundos esperar, porque a versão que está saindo ainda pode estar nela."""
        for left in range(insist * 2, -1, -1):
            for p in ports:
                with self.lock:
                    if self.srv:
                        return True
                    try:
                        srv = self.serve(p)
                    except OSError:
                        continue
                    srv.daemon_threads = True
                    self.srv, self.port, self.why = srv, p, None
                    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": .5}, daemon=True).start()
                    return True
            if left and self.app.stop.wait(.5):
                return False
        self.why = f"A porta {ports[0]} está ocupada por outro programa." if len(ports) == 1 else "Não achei uma porta livre para o celular."
        return False

    def close(self):
        with self.lock:
            srv, self.srv, self.door = self.srv, None, None
        if srv:
            srv.shutdown()
            srv.server_close()
            for c in list(self.lines):                   # quem já estava conectado também cai: desligou, desligou. E o Windows só devolve a porta com elas fechadas
                try:
                    c.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def turn(self, on, fresh=False):
        """O seu clique em Ajustes. `fresh`: procurar outra porta, porque a de sempre está ocupada."""
        if not on:
            self.close()
            self.why = None
        else:
            old = self.cfg["phone_port"]
            if fresh:
                self.close()
            self.open([p for p in PORTS if p != old] if fresh else [old, *(p for p in PORTS if p != old and not self.devices())], 4)      # com aparelho na lista, a porta não muda sozinha
        if not self.cfg.demo and (not on or self.on):
            self.cfg.update({"phone": bool(on), "phone_port": self.port or self.cfg["phone_port"]})

    # --- quem pode entrar -------------------------------------------------------------
    def devices(self):
        with self.lock:
            if self.list is None:
                self.list = self.db.get("phones") or []
            return self.list

    def save(self, rows):
        with self.lock:
            self.list, self.saved = rows, time.time()
            self.db.set("phones", rows)

    def invite(self):
        """Um convite novo: vale uma vez, por cinco minutos. O longo vai dentro do QR, e os seis números são para digitar."""
        if not self.on:
            raise ValueError("Ligue o celular primeiro.")
        with self.lock:
            self.door, self.joined = {"code": secrets.token_urlsafe(12), "pin": f"{secrets.randbelow(10 ** 6):06d}", "until": time.time() + LIFE, "tries": 0}, None

    def enter(self, b, agent=""):
        """O celular trouxe o convite. Devolve o código dele, que é o que vale daqui em diante."""
        with self.lock:
            d = self.door
            if not d or time.time() > d["until"]:
                self.door = None
                raise ValueError("Esse convite já venceu ou já foi usado. No PC, abra Ajustes, No celular, e clique em Conectar um celular.")
            code, pin = str(b.get("code") or ""), re.sub(r"\D", "", str(b.get("pin") or ""))
            if not secrets.compare_digest(*((code.encode(), d["code"].encode()) if code else (pin.encode(), d["pin"].encode()))):
                d["tries"] += 1
                if d["tries"] >= TRIES:
                    self.door = None
                    raise ValueError("Foram cinco tentativas erradas. Por segurança, clique em Conectar um celular de novo no PC.")
                raise ValueError("Não é esse. Confira os seis números que estão no PC.")
            self.door, token, now = None, secrets.token_urlsafe(18), int(time.time())
            rows, name = [x for x in self.devices() if not b.get("old") or x["key"] != self.key(b["old"])], named(agent)
            same = sum(x["name"].split(" (")[0] == name for x in rows)
            self.joined = {"id": secrets.token_hex(4), "key": self.key(token), "name": f"{name} ({same + 1})" if same else name, "since": now, "seen": now}
            self.save([*rows, self.joined][-MOST:])
            return token

    @staticmethod
    def key(token):
        """No PC fica só o resumo do código: quem copiar o banco não entra."""
        return hashlib.sha256(str(token).encode()).hexdigest()

    def known(self, token):
        """O aparelho dono deste código. None se ele não está na lista."""
        key = self.key(token)
        with self.lock:
            d = next((x for x in self.devices() if secrets.compare_digest(x["key"], key)), None)
            if d:
                d["seen"] = int(time.time())
                if d["seen"] - self.saved > 300:
                    self.save(self.list)
            return d

    def forget(self, id):
        self.save([x for x in self.devices() if x["id"] != id])

    def leave(self, token):
        """O próprio celular pediu para sair."""
        d = self.known(token)
        if d:
            self.forget(d["id"])

    # --- o firewall do Windows ----------------------------------------------------------
    def wall(self):
        """A porta está liberada por uma regra do app? None fora do Windows, onde quem cuida disso é você."""
        if sys.platform != "win32" or not self.port:
            return None
        try:
            r = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={RULE}"], capture_output=True, creationflags=NO_CONSOLE, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return None
        return r.returncode == 0 and str(self.port).encode() in r.stdout

    def rules(self):
        """Os comandos que liberam a porta, só para quem está na mesma rede. A primeira linha tira o bloqueio que o Windows cria quando alguém recusa a pergunta dele."""
        out = [f'netsh advfirewall firewall delete rule name=all dir=in program="{EXE}"'] if EXE else []
        return [*out, f'netsh advfirewall firewall delete rule name="{RULE}"',
                f'netsh advfirewall firewall add rule name="{RULE}" dir=in action=allow protocol=TCP localport={self.port} remoteip=localsubnet profile=any']

    def release(self):
        """Libera a porta no firewall. Quem autoriza é você, na pergunta do próprio Windows."""
        if sys.platform != "win32":
            raise ValueError("Isso é só no Windows.")
        if not self.port:
            raise ValueError("Ligue o celular primeiro.")
        import ctypes
        run = ctypes.windll.shell32.ShellExecuteW
        run.argtypes, run.restype = [ctypes.c_void_p, *[ctypes.c_wchar_p] * 4, ctypes.c_int], ctypes.c_ssize_t
        if run(None, "runas", "cmd.exe", f'/d /c "{" & ".join(self.rules())}"', None, 0) <= 32:
            raise ValueError("O Windows não liberou. Ele pergunta se pode, e precisa do seu Sim.")
        for _ in range(20):
            if self.app.stop.wait(.4) or self.wall():
                break
        return self.wall()

    # --- para a tela de Ajustes ------------------------------------------------------------
    def view(self, wall=False):
        now = time.time()
        with self.lock:
            d = self.door if self.door and self.door["until"] > now else None
            rows = [{"id": x["id"], "name": x["name"], "since": x["since"], "seen": x["seen"], "here": now - x["seen"] < 15} for x in self.devices()]
            return {"on": self.on, "port": self.port, "why": self.why, "ips": addresses() if self.on else [], "list": rows, "joined": self.joined and self.joined["name"],
                    "door": {"code": d["code"], "pin": d["pin"], "left": round(d["until"] - now)} if d else None, **({"wall": self.wall()} if wall else {}), "windows": sys.platform == "win32"}
