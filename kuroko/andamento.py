"""Em que pé está a tradução, para a interface mostrar. Quem roda pelo terminal só vê o registro de sempre."""
import json, os, time

MARCA = "\x1eandamento "
FASES = {"ler": (0, 45), "ia": (45, 30), "letrear": (75, 20), "arquivos": (95, 5)}      # onde começa e quanto vale na barra (%)


def passo(fase, feito=0, total=0, texto=""):
    """fase vazia: só um recado na fase atual (ex.: baixando um modelo)."""
    if os.environ.get("KUROKO_ANDAMENTO"):
        print(MARCA + json.dumps({"fase": fase, "feito": feito, "total": total, "texto": texto}), flush=True)


class Andamento:
    """O lado da interface: junta os avisos e calcula porcentagem e tempo que falta."""

    def __init__(self):
        self.p = None

    def receber(self, linha):
        d = json.loads(linha[len(MARCA):]); agora = time.time(); p = self.p
        if not d["fase"]:
            self.p = dict(p or {"fase": "ler", "feito": 0, "total": 0, "desde": agora, "t1": 0}, texto=d["texto"], ult=agora); return
        nova = not p or p["fase"] != d["fase"]
        d["desde"] = agora if nova else p["desde"]; d["ult"] = agora
        d["t1"] = 0 if nova else p["t1"] or (agora if d["feito"] == 1 else 0)               # a 1ª página carrega os modelos: não entra na conta
        self.p = d

    def pct(self):
        if not self.p:
            return 0
        ini, vale = FASES[self.p["fase"]]
        return ini + vale * (self.p["feito"] / self.p["total"] if self.p["total"] else 0)

    def info(self):
        if not (p := self.p):
            return None
        agora = time.time(); falta = None
        if p["fase"] in ("ler", "letrear") and p["t1"] and 2 <= p["feito"] < p["total"]:
            falta = max(0, round((p["ult"] - p["t1"]) / (p["feito"] - 1) * (p["total"] - p["feito"]) - (agora - p["ult"])))
        return {**{k: p[k] for k in ("fase", "feito", "total", "texto")}, "segundos": round(agora - p["desde"]), "falta": falta}
