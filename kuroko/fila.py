"""Fila de tarefas da interface: uma por vez, num processo que fica ligado, e gravada em disco.

Fechar o programa no meio não perde a fila: na volta, o que não terminou aparece como "interrompido" e
continua do ponto em que parou (nada é retomado sozinho, porque pode gastar a cota da IA do usuário).
"""
import atexit, json, os, re, secrets, subprocess, sys, threading, time
from pathlib import Path

from . import config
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

    def _ligar(self, env):
        with self._trava:
            if self.proc and self.proc.poll() is None and env == self.env:
                return self.proc
        self.desligar()
        p = subprocess.Popen([sys.executable, "-u", "-m", "kuroko.operario"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", bufsize=1, env=env,
                             cwd=str(Path(__file__).resolve().parent.parent))
        with self._trava:
            self.proc, self.env = p, env
        return p

    def rodar(self, jid, args, env, linha, cancelado=lambda: False):
        """Executa um pedido; chama linha(texto) para cada linha do registro. Devolve o código de saída."""
        if self._relogio:
            self._relogio.cancel()
        p = self._ligar(env)
        if cancelado():
            return 1
        try:
            p.stdin.write(json.dumps({"id": jid, "args": args}) + "\n"); p.stdin.flush()
        except OSError:
            pass                                # caiu ao ligar: o motivo está na saída, lida abaixo
        cod = None
        for l in p.stdout:
            l = l.rstrip()
            if l.startswith(MARCA):
                _, i, c = l.split(" ")
                if i == jid:
                    cod = int(c); break
            elif l:
                linha(l)
        if cod is None:                         # terminou sem responder: caiu ou foi cancelado
            cod = p.wait() or 1
        self._relogio = threading.Timer(OCIOSO, self.descansar); self._relogio.daemon = True; self._relogio.start()
        return cod

    def descansar(self):
        if _VEZ.acquire(blocking=False):        # ninguém rodando
            try:
                self.desligar(calma=True)
            finally:
                _VEZ.release()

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
OPERARIO = Operario()
_VEZ = threading.Lock()          # um por vez: modelos pesados de CPU/GPU não brigam
_ESTADO = threading.RLock()
atexit.register(OPERARIO.desligar)


class Job:
    CAMPOS = ("id", "obra", "serie", "caps", "provider", "tipo", "paginas", "skip", "estado", "inicio", "fim", "feitos", "lib")

    def __init__(self, obra, serie, caps, provider, skip, paginas=None, tipo="traduzir"):
        self.id = secrets.token_hex(4); self.obra, self.serie = obra, serie
        self.caps = sorted(caps, key=_num); self.provider, self.skip = provider, skip
        self.tipo, self.paginas = tipo, paginas; self.log = []; self.estado = "na fila"
        self.inicio, self.fim, self.feitos = time.time(), None, 0
        self.lib = str(config.biblioteca())

    @classmethod
    def de_disco(cls, d):
        j = cls.__new__(cls); j.log = list(d["log"])
        for c in cls.CAMPOS:
            setattr(j, c, d[c])
        if j.estado in ATIVOS:
            j.estado = "interrompido"; j.fim = j.fim or time.time()
        return j

    def dados(self):
        return {**{c: getattr(self, c) for c in self.CAMPOS}, "log": self.log[-60:]}

    def args(self):
        a = [*[str(Path(self.lib) / self.obra / "capitulos" / c) for c in self.caps[self.feitos:]],
             "--series", self.serie, "--lib", self.lib, "--provider", self.provider]
        return a + (["--skip-extract"] if self.skip else []) + (["--paginas", ",".join(self.paginas)] if self.paginas else [])

    def info(self):
        return {"id": self.id, "obra": self.obra, "capitulos": self.caps, "provedor": self.provider, "tipo": self.tipo,
                "estado": self.estado, "feitos": self.feitos, "total": len(self.caps), "log": self.log[-60:],
                "etapa": next((l for l in reversed(self.log) if l.strip()), ""),
                "segundos": round((self.fim or time.time()) - self.inicio)}

    def _linha(self, l):
        self.log.append(l[:400])
        if l.startswith("=== pronto"):
            self.feitos += 1; salvar()

    def rodar(self):
        with _ESTADO:
            if self.estado != "na fila":
                return
            self.estado = "rodando"; self.inicio = time.time()
        salvar()
        env = config.aplicar_env(dict(os.environ)); env["PYTHONUNBUFFERED"] = env["PYTHONUTF8"] = "1"
        try:
            cod = OPERARIO.rodar(self.id, self.args(), env, self._linha, lambda: self.estado == "cancelado")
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
        with _VEZ:
            job.rodar()
    threading.Thread(target=vez, daemon=True).start()
    return job.info()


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
    """Continua de onde parou: capítulos prontos ficam, e o que já foi lido ou traduzido vem do disco."""
    with _ESTADO:
        if job.estado in ATIVOS or job.estado == "concluído":
            return job.info()
        job.estado, job.fim, job.skip = "na fila", None, True
    return enfileirar(job)
