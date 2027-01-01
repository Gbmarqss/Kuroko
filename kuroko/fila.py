"""Fila de tarefas da interface: uma por vez, num processo que fica ligado, e gravada em disco.

Fechar o programa no meio não perde a fila: na volta, o que não terminou aparece como "interrompido" e
continua do ponto em que parou (nada é retomado sozinho, porque pode gastar a cota da IA do usuário).
"""
import atexit, json, os, re, secrets, subprocess, sys, threading, time
from pathlib import Path

from . import andamento, config, limites
from .documento import gravar
from .operario import MARCA

OCIOSO = float(os.environ.get("KUROKO_OCIOSO", "600"))     # s parado até devolver a memória dos modelos
ATIVOS = ("na fila", "rodando")


def _num(cap):
    return float(re.sub(r"^cap", "", cap))


class Operario:
    """O processo kuroko.operario. Refeito se cair, se for cancelado ou se o ambiente (chaves, modelo) mudar."""

    def __init__(self):
        self.proc = self.env = None; self._relogio = None; self._trava = threading.Lock()
        self.vez = threading.Lock()          # um pedido por vez

    def _ligar(self, env):
        with self._trava:
            if self.proc and self.proc.poll() is None and env == self.env:
                return self.proc
        self.desligar()
        p = subprocess.Popen([config.python(), "-u", "-m", "kuroko.operario"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, env={**env, "KUROKO_ANDAMENTO": "1"},
                             cwd=str(Path(__file__).resolve().parent.parent), **config.SEM_TERMINAL)
        with self._trava:
            self.proc, self.env = p, env
        return p

    def pedir(self, fn, **kw):
        """Chama uma função de estudio.py e devolve o resultado. Erro vira RuntimeError com a última linha do registro."""
        env = config.ambiente(); reg = []
        with self.vez:
            if self.rodar(secrets.token_hex(4), None, env, reg.append, pedido={"fn": fn, "kw": kw}):
                raise RuntimeError(next((l for l in reversed(reg) if l.strip()), "o processo do editor parou"))
            return self.resposta

    def rodar(self, jid, args, env, linha, cancelado=lambda: False, pedido=None, passo=None):
        """Executa um pedido; chama linha(texto) para cada linha do registro e passo(texto) para cada aviso de andamento. Devolve o código de saída."""
        if self._relogio:
            self._relogio.cancel()
        p = self._ligar(env)
        if cancelado():
            return 1
        try:
            p.stdin.write(json.dumps({"id": jid, **(pedido or {"args": args})}) + "\n"); p.stdin.flush()
        except OSError:
            pass                                # caiu ao ligar: o motivo está na saída, lida abaixo
        cod = None
        for l in p.stdout:
            l = l.rstrip()
            if l.startswith(MARCA):
                _, i, c, r = l.split(" ", 3)
                if i == jid:
                    cod = int(c); self.resposta = json.loads(r); break
            elif l.startswith(andamento.MARCA):
                if passo:
                    passo(l)
            elif l:
                linha(l)
        if cod is None:                         # terminou sem responder: caiu ou foi cancelado
            cod = p.wait() or 1
        self._relogio = threading.Timer(OCIOSO, self.descansar); self._relogio.daemon = True; self._relogio.start()
        return cod

    def descansar(self):
        if self.vez.acquire(blocking=False):        # ninguém rodando
            try:
                self.desligar(calma=True)
            finally:
                self.vez.release()

    def desligar(self, calma=False):
        with self._trava:
            p, self.proc = self.proc, None
        if not p or p.poll() is not None:
            return
        if calma:                               # fecha a entrada: ele termina o que adiou e sai
            try:
                p.stdin.close(); p.wait(60); return
            except (OSError, subprocess.TimeoutExpired):
                pass
        p.terminate()
        try:
            p.wait(10)
        except subprocess.TimeoutExpired:
            p.kill()


JOBS: dict = {}
OPERARIO = Operario()            # traduz, um capítulo por vez: modelos pesados de CPU/GPU não brigam
ESTUDIO = Operario()             # atende o editor
_ESTADO = threading.RLock()
atexit.register(OPERARIO.desligar); atexit.register(ESTUDIO.desligar)


class Job:
    CAMPOS = ("id", "obra", "serie", "caps", "provider", "tipo", "paginas", "skip", "estado", "inicio", "fim", "feitos", "lib", "usd", "aviso")
    PADRAO = {"usd": 0.0, "aviso": ""}          # campos que as tarefas gravadas por versões antigas não têm

    def __init__(self, obra, serie, caps, provider, skip, paginas=None, tipo="traduzir"):
        self.id = secrets.token_hex(4); self.obra, self.serie = obra, serie
        self.caps = sorted(caps, key=_num); self.provider, self.skip = provider, skip
        self.tipo, self.paginas = tipo, paginas; self.log = []; self.estado = "na fila"
        self.inicio, self.fim, self.feitos = time.time(), None, 0; self.usd = 0.0; self.aviso = ""; self.anda = andamento.Andamento()
        self.lib = str(config.biblioteca())

    @classmethod
    def de_disco(cls, d):
        j = cls.__new__(cls); j.log = list(d["log"]); j.anda = andamento.Andamento()
        for c in cls.CAMPOS:
            setattr(j, c, d.get(c, cls.PADRAO[c]) if c in cls.PADRAO else d[c])
        if j.estado in ATIVOS:
            j.estado = "interrompido"; j.fim = j.fim or time.time()
        return j

    def dados(self):
        return {**{c: getattr(self, c) for c in self.CAMPOS}, "log": self.log[-60:]}

    def args(self):
        a = [*[str(Path(self.lib) / self.obra / "capitulos" / c) for c in self.caps[self.feitos:]],
             "--series", self.serie, "--lib", self.lib, "--provider", self.provider, "--ia", {"redesenhar": "nada", "caixas": "caixas"}.get(self.tipo, "tudo")]
        return a + (["--skip-extract"] if self.skip else []) + (["--paginas", ",".join(self.paginas)] if self.paginas else [])

    def info(self):
        return {"id": self.id, "obra": self.obra, "capitulos": self.caps, "provedor": self.provider, "tipo": self.tipo,
                "estado": self.estado, "feitos": self.feitos, "total": len(self.caps), "log": self.log[-60:],
                "usd": self.usd, "aviso": self.aviso, "passo": self.anda.info() if self.estado == "rodando" else None, "pct": self.pct(), "etapa": next((l for l in reversed(self.log) if l.strip()), ""),
                "segundos": round((self.fim or time.time()) - self.inicio)}

    def pct(self):
        if self.estado == "concluído":
            return 100
        return min(99, round((100 * self.feitos + (self.anda.pct() if self.estado == "rodando" else 0)) / (len(self.caps) or 1)))

    def _linha(self, l):
        self.log.append(l[:2000])
        if m := re.search(r"custou US\$ (\d+\.\d+)", l):          # linha do resumo de cada capítulo (metrics.py)
            self.usd += float(m[1])
        if l.startswith("[llm] "):                                # houve chamada à IA: o limite do plano mudou
            limites.envelhecer(self.provider)
        if l.startswith("[falta] "):                              # a IA não respondeu parte do capítulo (run.py)
            self.aviso = l[8:]
        if l.startswith("=== pronto"):
            self.feitos += 1; self.anda.p = None; salvar()

    def rodar(self):
        with _ESTADO:
            if self.estado != "na fila":
                return
            self.estado = "rodando"; self.inicio = time.time(); self.aviso = ""; self.anda.p = None
        salvar()
        env = config.aplicar_env(config.ambiente())
        try:
            cod = OPERARIO.rodar(self.id, self.args(), env, self._linha, lambda: self.estado == "cancelado", passo=self.anda.receber)
        except Exception as e:
            self.log.append(f"erro: {e}"); cod = 1
        with _ESTADO:
            if self.estado == "rodando":
                self.estado = "erro" if cod else "concluído"
            self.fim = time.time()
        salvar()


# ------------------------------------------------------------------ disco
def _arquivo():
    return config.pasta_config() / "fila.json"


def salvar():
    with _ESTADO:
        try:
            gravar(_arquivo(), json.dumps([j.dados() for j in list(JOBS.values())[-30:]], ensure_ascii=False, indent=1))
        except OSError as e:                    # disco cheio ou sem permissão não derruba a tradução
            print(f"[fila] não foi possível gravar a fila: {e}", file=sys.stderr)


def restaurar():
    """Ao abrir a interface: traz de volta as tarefas da última vez (só as desta biblioteca)."""
    try:
        velhos = json.loads(_arquivo().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    for d in velhos:
        try:
            j = Job.de_disco(d)
        except (KeyError, TypeError):
            continue
        if j.lib == str(config.biblioteca()):
            JOBS.setdefault(j.id, j)


# ------------------------------------------------------------------ operações
def enfileirar(job: Job):
    JOBS[job.id] = job; salvar()

    def vez():
        with OPERARIO.vez:
            job.rodar()
    threading.Thread(target=vez, daemon=True).start()
    return job.info()


def ocupado(obra, cap=None):
    """Tarefa em andamento nesta obra (ou neste capítulo dela), ou None."""
    return next((j for j in JOBS.values() if j.estado in ATIVOS and j.obra == obra and (cap is None or cap in j.caps[j.feitos:])), None)


def renomear(obra, nova, serie):
    """A obra mudou de nome: as tarefas dela na lista continuam apontando para o lugar certo."""
    for j in JOBS.values():
        if j.obra == obra:
            j.obra, j.serie = nova, serie
    salvar()


def cancelar(job: Job):
    with _ESTADO:
        antes = job.estado
        if antes in ATIVOS:
            job.estado = "cancelado"; job.fim = time.time()
    if antes == "rodando":
        OPERARIO.desligar()
    salvar()
    return job.info()


def retomar(job: Job):
    """Continua de onde parou: capítulos prontos ficam, e o que já foi lido ou traduzido vem do disco.
    Terminou com textos sem tradução: passa de novo pelos capítulos e pede à IA só o que falta."""
    with _ESTADO:
        if job.estado in ATIVOS or (job.estado == "concluído" and not job.aviso):
            return job.info()
        if job.estado == "concluído" or job.feitos >= len(job.caps):      # ou fechou no instante em que terminava
            job.feitos = 0
        job.estado, job.fim, job.skip = "na fila", None, True
    return enfileirar(job)
