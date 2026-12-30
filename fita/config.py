"""Configuração local. Fica em data/config.json, só na sua máquina."""
import json
import os
import re
import sqlite3
import sys
import threading
from pathlib import Path

from . import modes, radar
from .opgg import ELOS

ROOT = Path(__file__).resolve().parent.parent


def data_dir():
    """Fora da pasta do app: assim atualizar não apaga seu histórico. A pasta segue com o nome antigo do app, Fita, para não mexer no que já está lá."""
    if os.environ.get("FITA_DATA"):
        return Path(os.environ["FITA_DATA"])
    if sys.platform == "win32" and os.environ.get("LOCALAPPDATA"):
        return Path(os.environ["LOCALAPPDATA"]) / "Fita"
    return ROOT / "data"


DATA = data_dir()


def adopt_old(target):
    """Primeira vez na pasta nova: traz o banco mais recente de uma versão antiga ali por perto."""
    if (target / "fita.db").exists():
        return None
    near = [ROOT / "data", *ROOT.parent.parent.glob("*/fita-lol/data"), *ROOT.parent.parent.glob("fita-lol*/data")]
    old = sorted((d for d in near if (d / "fita.db").is_file() and d != target), key=lambda d: -(d / "fita.db").stat().st_mtime)
    for d in old:
        try:
            src, dst = sqlite3.connect(f"file:{d / 'fita.db'}?mode=ro", uri=True), sqlite3.connect(target / "fita.db")
            with dst:
                src.backup(dst)
            src.close()
            dst.close()
            if (d / "config.json").is_file() and not (target / "config.json").exists():
                (target / "config.json").write_bytes((d / "config.json").read_bytes())
            return d
        except (sqlite3.Error, OSError) as e:
            print(f"! não consegui trazer os dados de {d}: {e}")
    return None

DEFAULTS = {
    "queues": [420, 440],                # 420 solo/duo, 440 flex, 400 normal
    "my_matches": 40,                    # quantas partidas suas puxar
    "meta_hours": 12,                    # de quantas em quantas horas atualizar o meta
    "lol_dir": "",                       # pasta do LoL, só se ele não achar sozinho
    "claude_key": "",
    "claude_model": "claude-sonnet-5-6",
    "gemini_key": "",                    # alternativa ao Claude, com cota grátis
    "ai_auto": None,                     # a IA entra sozinha? None: sim com o Gemini, não com o Claude, que é cobrado por uso
    "prefs": {},                         # ajustes manuais de estilo, -2 a +2
    "elo": "",                           # de que elo vêm os números de builds e picks: vazio é de Esmeralda para cima, o padrão do OP.GG
    "auto_build": True,                  # mandar runas e itens quando você trava o campeão
    "auto_pick": "medida",               # qual build vai sozinha: medida, ia, popular, vence, elo ou mestre. Sem inimigo na mesa, a medida vira a popular
    "send_spells": False,                # trocar também os feitiços, sem tirar o Flash da tecla dele
    # cada painel da partida: sempre, auto (só quando sai do normal), tab (só com Tab apertado) ou nao
    "hud_farm": "auto",                  # farm: aparece quando você está acima ou abaixo da meta
    "hud_gold": "auto",                  # ouro em itens: aparece quando a diferença conta
    "hud_lane": "tab",                   # você contra o rival da rota
    "hud_picks": True,                   # painel de picks na seleção
    "hud_builds": True,                  # painel para escolher a build por cima do cliente
    "farm_goal": 0,                      # meta de farm por minuto; 0 = seu normal ou o dos rivais, o maior
    "hud_plan": "tab",                   # próxima habilidade e próximo item, os dois juntos: soltos, eles ficam encaixados na barra do jogo
    "hud_kit": "tab",                    # a build inteira e as respostas prontas
    "hud_objs": "sempre",                # relógio de objetivos e quem está com o Barão
    "hud_rows": "nao",                   # ouro em itens, rota por rota, num painel à parte: o placar do Tab já mostra
    "hud_dmg": "tab",                    # de que tipo é o dano deles
    "hud_foes": "tab",                   # recarga de tabela dos feitiços e ultimates deles
    "hud_focus": "tab",                  # o que você está treinando e a meta
    "hud_pace": "tab",                   # o seu ritmo do lado da média do elo
    "hud_heal": "tab",                   # quem se cura do lado de lá e quem tem corta-cura do seu
    # as peças encaixadas na tela do jogo: sempre ou nao. Cada uma só existe na hora dela
    "hud_up": "sempre",                  # o botão da habilidade para subir, quando você tem ponto sobrando
    "hud_goal": "sempre",                # quanto falta para o próximo item, em cima do seu ouro
    "hud_board": "sempre",               # a diferença de ouro de cada rota, dentro do placar do Tab
    "hud_xray": "sempre",                # o raio-x de cada jogador, na carta dele na tela de carregamento
    "hud_brief": "auto",                 # o resumo da rota: aparece no carregamento e até os 3 minutos
    "hud_cards": "sempre",               # o tier em cima de cada carta, no ARAM: Desordem
    "tier_look": "misto",                # o desenho do tier: misto é losango nas cartas do jogo e anel nas listas; losango ou anel põem o mesmo em tudo
    "hud_tilt": "auto",                  # o aviso de tilt: aparece quando você morre, se estiver morrendo demais
    "rest": "sempre",                    # o aviso de pausa no fim da partida: sempre, ruim (só se perdeu ou ficou 1/todos) ou nao
    "map_blink": 30,                     # de quantos em quantos segundos o minimapa pisca. Zero ou menos é desligado: o negativo guarda o intervalo de antes
    "map_place": None,                   # [x, y, lado] do minimapa, se você acertou na mão
    "pool": {},                          # seu conjunto por rota: {"JUNGLE": [102, 141]}
    "weights": {"estilo": 20, "forca": 40, "mao": 40},   # peso de cada coisa na nota do draft
    "min_pick": 0.5,                     # não sugere campeão com menos escolha que isso, em %
    "scout": True,                       # raio-x dos jogadores quando a partida abre
    "focus": {},                         # o que você escolheu treinar
    "coach_level": 2,                    # quão minucioso é o coach: 1 só o que decidiu, 2 equilibrado, 3 detalhado, 4 não perdoa nada
    "film": True,                        # gravar a janela do LoL durante a partida, para tirar os clipes sozinho
    "film_quality": "boa",               # leve, boa ou alta
    "film_sound": "jogo",                # som dos clipes: só o do jogo, tudo que toca no PC, ou nao
    "film_space": 10,                    # quanto os clipes podem ocupar, em GB
    "film_how": "", "film_sure": False,                      # o jeito de gravar que funcionou neste PC
    "film_off": [],                      # os modos que você não quer filmar (modes.KINDS). Vazio é filmar todos, e modo novo já entra sozinho
    "film_told": False,                  # você já viu o aviso de que a partida é gravada
    "hud_glass": 34,                     # transparência do fundo dos painéis, em %: 0 tampa o jogo, 90 é praticamente só o texto
    "hud_size": 100,                     # tamanho dos painéis, em %
    "hud_pos": {},                       # onde você arrastou cada painel, e o menu deles
    "hud_menu": False,                   # o menu dos painéis fica aberto? Fechado é só um botão
    "hud_was": {},                       # como estava cada painel antes de você tirar, para voltar igual
    "open_review": True,                 # abrir a análise sozinha quando a partida entra no histórico
    "update": "avisar",                  # saiu versão nova: avisar e esperar o seu clique, atualizar sozinho fora de partida, ou nao procurar
    "phone": False,                      # o app também abre no celular, pela rede de casa (phone.py)
    "phone_port": 8430,                  # em que porta: fica guardada, porque é ela que está no ícone do celular
    "ver": 5,                            # formato deste arquivo
}
DOCKS = ("up", "goal", "board", "xray")                              # as peças encaixadas na tela do jogo: não se arrastam, só se ligam e desligam
IN_GAME = ("brief", "tilt", "cards", "farm", "gold", "lane", "plan", "kit", "objs", "rows", "dmg", "foes", "focus", "pace", "heal", *DOCKS)      # os painéis da partida, que dá para tirar e pôr segurando Tab
PANELS = (*IN_GAME, "picks", "builds")
WHOLE = {"my_matches": (5, 100), "meta_hours": (1, 168), "coach_level": (1, 4), "hud_glass": (0, 90), "hud_size": (70, 150), "film_space": (1, 500), "phone_port": (1024, 65535)}        # números inteiros e o limite de cada um
PANELS_WHEN = tuple("hud_" + k for k in IN_GAME)
BY_ITSELF = ("hud_brief", "hud_tilt", "hud_farm", "hud_gold")                                          # os que sabem se esconder sozinhos
SECRETS = ("claude_key", "gemini_key")


def usual(k):
    """Como um painel volta quando você põe ele de novo sem nunca ter tirado: do jeito que veio, ou com o Tab se ele veio desligado."""
    return DEFAULTS["hud_" + k] if DEFAULTS["hud_" + k] != "nao" else "tab"


AUTO = ("medida", "ia", "popular", "vence", "elo", "mestre")
QUEUES = (420, 440, 400)
_lock = threading.RLock()


class Config:
    def __init__(self, demo=False):
        self.demo = demo
        DATA.mkdir(parents=True, exist_ok=True)
        if not demo:
            old = adopt_old(DATA)
            if old:
                print(f"Trouxe seus dados da versão anterior ({old})")
        self.path = DATA / ("config-demo.json" if demo else "config.json")
        self.values = dict(DEFAULTS)
        if self.path.exists():
            try:
                old = json.loads(self.path.read_text("utf-8"))
                if not isinstance(old, dict):
                    raise ValueError
                self.values.update({k: v for k, v in self.renew(old).items() if k in DEFAULTS})
            except (ValueError, OSError):
                print("! config.json ilegível, usando o padrão")
        if not self.values["claude_key"] and os.environ.get("ANTHROPIC_API_KEY"):
            self.values["claude_key"] = os.environ["ANTHROPIC_API_KEY"].strip()

    @staticmethod
    def renew(old):
        """Ajustes de versão antiga no formato de agora."""
        if old.get("ver", 1) < 2:                # farm era liga e desliga, e ouro não sabia aparecer só quando conta
            if "hud_farm" in old:
                old["hud_farm"] = "auto" if old["hud_farm"] else "nao"
            if old.get("hud_gold") == "sempre":
                old["hud_gold"] = "auto"
            if old.get("auto_pick") == "popular":            # era o padrão antes de a sob medida saber pensar inimigo por inimigo
                old["auto_pick"] = "medida"
        if old.get("ver", 1) < 4:                # quem topou gravar topou só o Rift, e antes disso sem som: o aviso aparece de novo, dizendo o que é filmado agora
            old["film_told"] = False
        if old.get("ver", 1) < 5:                # a próxima habilidade, o próximo item e o ouro por rota foram morar na tela do jogo: o painel de cada um sai da frente, se estava como veio
            for k, was, now in (("hud_plan", "sempre", "tab"), ("hud_rows", "tab", "nao")):
                if old.get(k) == was:
                    old[k] = now
        return dict(old, ver=DEFAULTS["ver"])

    def __getitem__(self, key):
        return self.values[key]

    @property
    def db_path(self):
        return DATA / ("demo.db" if self.demo else "fita.db")

    def update(self, new):
        """Valida e grava. Levanta ValueError com mensagem para o usuário."""
        try:
            self._update(new)
        except TypeError:
            raise ValueError("Esse ajuste veio em um formato que não entendo.") from None

    def _update(self, new):
        with _lock:
            v = dict(self.values)
            for key, val in new.items():
                if key not in DEFAULTS or key == "ver":
                    continue
                if key in SECRETS:
                    if val is None:      # você pediu para apagar
                        val = ""
                    elif not str(val).strip():      # campo vazio = mantém a chave atual
                        continue
                    val = str(val).strip()
                elif key in WHOLE:
                    lo, hi = WHOLE[key]
                    val = max(lo, min(hi, int(val)))
                elif key == "queues":
                    val = [q for q in QUEUES if q in [int(x) for x in val]]
                    if not val:
                        raise ValueError("Escolha pelo menos uma fila.")
                elif key == "elo":
                    val = val or ""
                    if val not in ELOS:
                        raise ValueError("Esse filtro de elo não existe.")
                elif key == "auto_pick":
                    if val not in AUTO:
                        raise ValueError("Essa build não pode ser enviada sozinha.")
                elif key == "update":
                    if val not in ("avisar", "sozinho", "nao"):
                        raise ValueError("Opção desconhecida para a atualização.")
                elif key == "rest":
                    if val not in ("sempre", "ruim", "nao"):
                        raise ValueError("Opção desconhecida para o aviso de pausa.")
                elif key == "tier_look":
                    if val not in ("misto", "losango", "anel"):
                        raise ValueError("Não conheço esse desenho de tier.")
                elif key == "film_sound":
                    if val not in ("jogo", "tudo", "nao"):
                        raise ValueError("Opção de som desconhecida.")
                elif key == "film_quality":
                    if val not in ("leve", "boa", "alta"):
                        raise ValueError("Qualidade de vídeo desconhecida.")
                elif key in ("auto_build", "hud_picks", "hud_builds", "scout", "send_spells", "film", "film_told", "film_sure", "hud_menu", "open_review", "phone"):
                    val = bool(val)
                elif key == "film_off":
                    val = [k for k in modes.KINDS if k in {str(x) for x in val or ()}]
                elif key == "film_how":                 # quem escolhe é o teste de gravação, nunca a tela
                    val = val if isinstance(val, str) and re.fullmatch(r"(janela|tela|gdi)/[a-z-]{2,9}", val) else ""
                elif key == "ai_auto":
                    val = None if val is None else bool(val)
                elif key in PANELS_WHEN:
                    if val not in (("nao",) if key == "hud_tilt" else ("sempre", "nao") if key == "hud_cards" or key[4:] in DOCKS else ("sempre", "tab", "nao")) and not (val == "auto" and key in BY_ITSELF):
                        raise ValueError("Opção desconhecida para o painel.")
                elif key == "hud_was":
                    val = {k: x for k, x in dict(val).items() if k in IN_GAME and x in ("sempre", "auto", "tab")}
                elif key == "pool":
                    val = {r: [int(c) for c in l][:6] for r, l in dict(val).items() if r in ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY") and l}
                elif key == "weights":
                    val = {k: max(0, min(100, int(float(dict(val).get(k, 0))))) for k in DEFAULTS["weights"]}
                    if not sum(val.values()):
                        raise ValueError("Pelo menos um dos pesos precisa ser maior que zero.")
                elif key == "min_pick":
                    val = max(0., min(5., float(str(val or 0).replace(",", "."))))
                elif key == "focus":
                    val = {k: dict(val)[k] for k in ("key", "since", "base", "goal") if k in dict(val)}
                elif key == "farm_goal":
                    val = max(0., min(12., float(str(val or 0).replace(",", "."))))
                elif key == "map_blink":
                    val = int(float(str(val or 0)))
                    if abs(val) not in radar.EVERY:
                        raise ValueError("O minimapa não pisca nesse intervalo.")
                elif key == "map_place":
                    val = radar.sane(val) if val else None
                elif key == "hud_pos":
                    val = {k: [int(xy[0]), int(xy[1])] for k, xy in dict(val).items() if k in (*PANELS, "menu", "rest")}
                elif key == "lol_dir":
                    val = str(val).strip().strip('"')
                    if val and not Path(val).is_dir():
                        raise ValueError("Essa pasta não existe. Copie o caminho de onde está o LeagueClient.exe.")
                elif key == "prefs":
                    val = {str(k): max(-2.0, min(2.0, float(x))) for k, x in dict(val).items()}
                elif key == "claude_model":
                    val = str(val).strip() or DEFAULTS["claude_model"]
                v[key] = val
            self.values = v
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(v, ensure_ascii=False, indent=2), "utf-8")
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            tmp.replace(self.path)

    def public(self):
        """Versão para a tela: nunca devolve chave, só diz se existe."""
        out = {k: v for k, v in self.values.items() if k not in SECRETS}
        out["has_claude_key"], out["has_gemini_key"] = bool(self.values["claude_key"]), bool(self.values["gemini_key"])
        out["ai"] = "demo" if self.demo else "Claude" if out["has_claude_key"] else "Gemini" if out["has_gemini_key"] else None
        return out
