"""Fila de tarefas da interface: uma por vez, num processo que fica ligado, e gravada em disco.

Fechar o programa no meio não perde a fila: na volta, o que não terminou aparece como "interrompido" e
continua do ponto em que parou (nada é retomado sozinho, porque pode gastar a cota da IA do usuário).

Quando a cota da IA acaba, a tarefa fica "pausada" e a pessoa decide: esperar a cota voltar, trocar de IA ou parar.
Em Ajustes dá para deixar essa decisão tomada.
"""
import atexit, json, os, re, secrets, subprocess, sys, threading, time
from pathlib import Path

from . import andamento, config, limites, registro
from .documento import gravar
from .operario import MARCA

OCIOSO = float(os.environ.get("KUROKO_OCIOSO", "600"))     # s parado até devolver a memória dos modelos
ATIVOS = ("na fila", "rodando")
ESGOTADAS = {}                   # IA sem cota -> até quando (s): as tarefas seguintes nem tentam
SEM_HORA = 1800                  # s: a IA não disse quando a cota volta: tenta de novo de meia em meia hora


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
    CAMPOS = ("id", "obra", "serie", "caps", "provider", "tipo", "paginas", "skip", "estado", "inicio", "fim", "feitos", "lib", "usd", "aviso", "limite", "trocas")
    PADRAO = {"usd": 0.0, "aviso": "", "limite": None, "trocas": ()}          # campos que as tarefas gravadas por versões antigas não têm

    def __init__(self, obra, serie, caps, provider, skip, paginas=None, tipo="traduzir"):
        self.id = secrets.token_hex(4); self.obra, self.serie = obra, serie
        self.caps = sorted(caps, key=_num); self.provider, self.skip = provider, skip
        self.tipo, self.paginas = tipo, paginas; self.log = []; self.estado = "na fila"
        self.inicio, self.fim, self.feitos = time.time(), None, 0; self.usd = 0.0; self.aviso = ""; self.limite = None; self.trocas = (); self.anda = andamento.Andamento()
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
                "usd": self.usd, "aviso": self.aviso, "limite": self.limite, "trocas": self.trocas, "passo": self.anda.info() if self.estado == "rodando" else None, "pct": self.pct(), "etapa": next((l for l in reversed(self.log) if l.strip()), ""),
                "segundos": round((self.fim or time.time()) - self.inicio)}

    def pct(self):
        if self.estado == "concluído":
            return 100
        return min(99, round((100 * self.feitos + (self.anda.pct() if self.estado == "rodando" else 0)) / (len(self.caps) or 1)))

    def _sem_cota(self, texto, volta):
        self.limite = {"provedor": self.provider, "texto": texto, "volta": volta or None, "esperar": False, "tentar": None}

    def _linha(self, l):
        if m := re.match(r"\[limite\] (.*) \(volta=(\d+)\)$", l):
            l = m[1]; self._sem_cota(l, int(m[2]))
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
            esperava = bool(self.limite and self.limite["esperar"]); self.limite = None
        salvar()
        env = config.aplicar_env(config.ambiente())
        try:
            if self.tipo != "redesenhar" and ESGOTADAS.get(self.provider, 0) > time.time():
                self._linha(limites.LimiteIA(self.provider, volta=ESGOTADAS[self.provider]).linha()); cod = 1
            else:
                cod = OPERARIO.rodar(self.id, self.args(), env, self._linha, lambda: self.estado == "cancelado", passo=self.anda.receber)
        except Exception as e:
            self.log.append(f"erro: {e}"); cod = 1
        nova = self._no_limite(esperava) if cod and self.limite and self.estado == "rodando" else None
        with _ESTADO:
            if self.estado == "rodando":
                self.estado = "na fila" if nova else "pausado" if cod and self.limite else "erro" if cod else "concluído"
            self.fim = time.time()
            if nova and self.estado == "na fila":
                self._trocar(nova)
        salvar()
        onde = f"{self.obra}, {', '.join(self.caps)}"
        if self.estado == "erro":
            registro.anotar("tarefa", f"{onde}: {next((l for l in reversed(self.log) if l.strip()), 'parou sem dizer o motivo')}", "\n".join(self.log[-60:]))
        elif self.aviso:
            registro.anotar("IA", f"{onde}: {self.aviso}", nivel="aviso")
        if self.estado == "na fila":
            self.rodar()

    def _no_limite(self, esperava):
        """A cota acabou no meio. Devolve a IA que continua, se a pessoa deixou trocar sozinho; senão prepara a pausa."""
        lim, acao = self.limite, (config.ler_cfg().get("limite") or {}).get("acao")
        if not lim["volta"]:
            lim["volta"] = limites.volta_do_plano(self.provider)
        ESGOTADAS[self.provider] = max(lim["volta"] or 0, time.time() + 300)
        registro.anotar("IA", f"{lim['texto']}: {self.obra}, {', '.join(self.caps[self.feitos:])}", "\n".join(self.log[-15:]), nivel="aviso")
        if acao == "trocar":
            try:
                if nova := PROXIMA(self):
                    return nova
            except Exception as e:                  # sem outra IA, a pausa resolve
                registro.anotar("IA", f"não deu para trocar de IA: {e}")
        if acao == "esperar" or esperava:
            self._esperar()

    def _esperar(self):
        agora = time.time(); lim = self.limite; volta = lim["volta"] if (lim["volta"] or 0) > agora else None
        self.limite = {**lim, "esperar": True, "tentar": max((volta or agora + SEM_HORA) + 30, agora + 120)}; vigiar()

    def _trocar(self, prov):
        de, para = (limites.NOME.get(p, p) for p in (self.provider, prov))
        self.trocas = (*self.trocas, f"{de} → {para}"); self.log.append(f"Continuando com {para}: o limite de {de} acabou"); self.provider = prov; self.limite = None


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
    vigiar()                                    # quem pediu para esperar a cota continua esperando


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


def PROXIMA(job):
    """Outra IA pronta nesta máquina para continuar a tarefa, ou None. Quem sabe quais estão prontas é app.py."""


def decidir(job: Job, acao, prov=None):
    """O que fazer com a tarefa parada pelo limite: "esperar", "trocar" ou "parar". Vale para todas as paradas pela mesma IA."""
    with _ESTADO:
        if job.estado != "pausado":
            return job.info()
        js = [j for j in JOBS.values() if j.estado == "pausado" and j.provider == job.provider]
        for j in js:
            if acao == "esperar":
                j._esperar()
            elif acao == "trocar":
                j._trocar(prov)
            else:
                j.estado, j.limite = "interrompido", None
    salvar()
    if acao == "trocar":
        for j in js:
            retomar(j)
    return job.info()


_VIGIA = threading.Lock()


def vigiar():
    """Uma linha de execução só, enquanto houver tarefa esperando a cota voltar. Conta pelo relógio: o computador pode dormir."""
    def olhar():
        try:
            while esperam := [j for j in list(JOBS.values()) if j.estado == "pausado" and j.limite and j.limite["esperar"]]:
                for j in esperam:
                    if time.time() >= j.limite["tentar"] and not any(ocupado(j.obra, c) for c in j.caps[j.feitos:]):
                        retomar(j)
                time.sleep(PASSO)
        finally:
            _VIGIA.release()
    if _VIGIA.acquire(blocking=False):
        threading.Thread(target=olhar, daemon=True).start()


PASSO = 15


def retomar(job: Job):
    """Continua de onde parou: capítulos prontos ficam, e o que já foi lido ou traduzido vem do disco.
    Terminou com textos sem tradução: passa de novo pelos capítulos e pede à IA só o que falta."""
    with _ESTADO:
        ESGOTADAS.pop(job.provider, None)
        if job.estado in ATIVOS or (job.estado == "concluído" and not job.aviso):
            return job.info()
        if job.estado == "concluído" or job.feitos >= len(job.caps):      # ou fechou no instante em que terminava
            job.feitos = 0
        job.estado, job.fim, job.skip = "na fila", None, True
    return enfileirar(job)
