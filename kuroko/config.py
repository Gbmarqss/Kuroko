"""Configuração local do Kuroko: pasta da biblioteca e credenciais.

Credenciais (chave do OpenRouter vinda do login, chave do Gemini, chave da Anthropic) ficam no
cofre do sistema (pacote `keyring`: Windows Credential Manager, Keychain do macOS, Secret Service
no Linux) quando ele existe; senão num arquivo só seu (permissão 0600) em ~/.config/kuroko/.
Nada disso vai para o repositório, para o CBZ ou para os relatórios.

Logins de assinatura (Claude Code, Codex/ChatGPT) NÃO passam por aqui: quem guarda esses tokens é
o programa oficial de cada empresa. O Kuroko só chama o programa.
"""
import json, os, stat, sys, threading, time
from pathlib import Path

SERVICO = "kuroko"
CHAVES = {"openrouter": "OPENROUTER_API_KEY", "gemini": "GEMINI_API_KEY", "anthropic": "ANTHROPIC_API_KEY"}


def terminal_utf8():
    """O terminal do Windows costuma ser cp1252: imprimir japonês ou "→" derrubaria o programa."""
    for s in (sys.stdin, sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


# programas chamados pelo Kuroko não abrem um terminal preto por cima da janela no Windows
SEM_TERMINAL = {"creationflags": 0x08000000} if os.name == "nt" else {}


def python() -> str:
    """O Python deste Kuroko, com entrada e saída (no Windows, o atalho usa o pythonw, que não tem)."""
    p = Path(sys.executable)
    return str(p.with_name("python.exe")) if p.name.lower() == "pythonw.exe" else str(p)


def instalar_japones() -> list:
    """Comando que acrescenta o leitor de japonês. Uma dependência (unidic-lite) só existe em código-fonte, e o Python do
    instalador não aceita a compilação isolada do pip: ele já traz o setuptools para compilar direto."""
    from importlib.util import find_spec
    return [python(), "-m", "pip", "install", "--no-warn-script-location", "--disable-pip-version-check", "--progress-bar", "off",
            *(["--no-build-isolation"] if find_spec("setuptools") else []), "manga-ocr>=0.1.14"]


def versao() -> str:
    from importlib.metadata import PackageNotFoundError, version
    try:
        return version("kuroko")
    except PackageNotFoundError:            # rodando direto da pasta do código
        return "dev"


def ambiente() -> dict:
    """Ambiente dos processos de tradução e do editor. O que veio do sistema (MANGA_DEVICE) vale mais que a tela."""
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONUTF8": "1"}
    env.setdefault("MANGA_DEVICE", ler_cfg().get("dispositivo") or "auto")
    env.setdefault("MANGA_IMAGENS", ler_cfg().get("imagens") or "auto")
    from . import limites
    limites.ambiente(env, ler_cfg().get("modelos"))
    return env


def pasta_config() -> Path:
    base = os.environ.get("APPDATA") if os.name == "nt" else os.environ.get("XDG_CONFIG_HOME")
    d = Path(base or Path.home() / ".config") / "kuroko"
    d.mkdir(parents=True, exist_ok=True)
    return d


def biblioteca() -> Path:
    """Onde ficam as obras (mesmo formato do kuroko.batch --lib)."""
    cfg = ler_cfg()
    p = Path(os.environ.get("KUROKO_LIB") or cfg.get("biblioteca") or Path.home() / "Kuroko")
    p.mkdir(parents=True, exist_ok=True)
    return p


_CFG = threading.RLock()


def _insistir(fn):
    """No Windows, abrir e trocar um arquivo que outro processo está usando dá "acesso negado" por um instante."""
    for k in range(40):
        try:
            return fn()
        except PermissionError:
            if k == 39:
                raise
            time.sleep(.025)


def ler_cfg() -> dict:
    f = pasta_config() / "config.json"
    with _CFG:
        try:
            return json.loads(_insistir(lambda: f.read_text(encoding="utf-8")))
        except (FileNotFoundError, ValueError):
            return {}


def salvar_cfg(**kw):
    """Troca o arquivo inteiro de uma vez: quem lê ao mesmo tempo nunca o vê pela metade. Se não der para ler o que já
    existe, falha em vez de gravar por cima."""
    with _CFG:
        cfg = ler_cfg(); cfg.update(kw); f = pasta_config() / "config.json"; novo = f.with_name(f"config.{os.getpid()}.novo")
        novo.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
        _insistir(lambda: os.replace(novo, f))
    return cfg


def _keyring():
    if os.environ.get("KUROKO_SEM_KEYRING") == "1":
        return None
    try:
        import keyring
        keyring.get_password(SERVICO, "_teste")      # cofre sem backend lança erro aqui
        return keyring
    except Exception:
        return None


def _arq() -> Path:
    return pasta_config() / "credenciais.json"


def _ler_arq() -> dict:
    try:
        return json.loads(_arq().read_text(encoding="utf-8"))
    except Exception:
        return {}


def guardar(nome: str, valor: str):
    kr = _keyring()
    if kr:
        kr.set_password(SERVICO, nome, valor); return "cofre do sistema"
    d = _ler_arq(); d[nome] = valor
    _gravar_privado(d)
    return str(_arq())


def _gravar_privado(d):
    """Arquivo nasce já com permissão 0600 (sem janela em que outros usuários poderiam ler)."""
    f = _arq()
    fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        h.write(json.dumps(d))
    os.chmod(f, stat.S_IRUSR | stat.S_IWUSR)


def ler(nome: str):
    kr = _keyring()
    if kr:
        try:
            v = kr.get_password(SERVICO, nome)
            if v:
                return v
        except Exception:
            pass
    return _ler_arq().get(nome)


def apagar(nome: str):
    kr = _keyring()
    if kr:
        try:
            kr.delete_password(SERVICO, nome)
        except Exception:
            pass
    d = _ler_arq()
    if d.pop(nome, None) is not None:
        _gravar_privado(d)


def aplicar_env(env=None):
    """Põe no ambiente as chaves guardadas (sem sobrescrever o que já veio do sistema)."""
    env = os.environ if env is None else env
    from .servicos import VAR, configurados
    for nome, var in [*CHAVES.items(), *((i, VAR[i]) for i in configurados())]:
        if not env.get(var):
            v = ler(nome)
            if v:
                env[var] = v
    return env
