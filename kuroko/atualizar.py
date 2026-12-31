"""Atualização do Kuroko instalado no Windows: vê se há versão nova no GitHub, baixa, confere e troca.

Nada é instalado sem a pessoa pedir. A consulta é um pedido comum à página pública de versões, sem dado nenhum de quem usa,
e pode ser desligada (config "atualizar"). O instalador só roda se vier do repositório oficial e o SHA-256 bater."""
import hashlib, os, re, subprocess, sys, threading, time
from pathlib import Path

from . import config

REPO = "Gbmarqss/Kuroko"
API = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGINA = f"https://github.com/{REPO}/releases/latest"
BAIXAR = f"https://github.com/{REPO}/releases/download/"
VALE = 6 * 3600                        # s até perguntar de novo
MAXIMO = 1 << 30                       # nenhum instalador passa disso

NOVA = {"quando": 0.0, "versao": "", "notas": "", "url": "", "sha256": "", "bytes": 0}
BAIXA = {"estado": "", "pct": 0, "erro": "", "arquivo": None}          # estado: "", baixando, pronta, erro
_VEZ = threading.Lock()


def instalado():
    """A pasta do programa, se este Kuroko veio do instalador do Windows."""
    raiz = Path(sys.executable).resolve().parent.parent
    return raiz if os.name == "nt" and (raiz / "unins000.exe").exists() else None


def numero(v):
    m = re.fullmatch(r"v?(\d+)\.(\d+)\.(\d+)", str(v or "").strip())
    return tuple(map(int, m.groups())) if m else None


def ligado():
    return config.ler_cfg().get("atualizar", True) is not False


def _ler(rel):
    """O que interessa de uma versão publicada, ou None se ela não serve (rascunho, teste, sem instalador ou sem soma)."""
    v = numero(rel.get("tag_name"))
    if not v or rel.get("draft") or rel.get("prerelease"):
        return None
    nome = "Kuroko-{}.{}.{}-instalador.exe".format(*v)
    a = next((a for a in rel.get("assets") or [] if a.get("name") == nome), None)
    soma = re.fullmatch(r"sha256:([0-9a-f]{64})", str((a or {}).get("digest") or ""))
    if not a or not soma or not str(a.get("browser_download_url")).startswith(BAIXAR):
        return None
    return {"versao": "{}.{}.{}".format(*v), "notas": str(rel.get("body") or "")[:4000], "url": a["browser_download_url"], "sha256": soma[1], "bytes": int(a.get("size") or 0)}


def consultar(agora=False):
    """Pergunta ao GitHub, no máximo a cada seis horas. Sem internet, fica como estava."""
    if not agora and (not ligado() or time.time() - NOVA["quando"] < VALE):
        return estado()
    import httpx
    try:
        r = httpx.get(API, timeout=8, follow_redirects=True, headers={"Accept": "application/vnd.github+json", "User-Agent": "Kuroko"})
        r.raise_for_status(); lido = _ler(r.json())
    except Exception as e:
        print(f"[atualizar] não consultei: {type(e).__name__}")
        if agora:
            raise RuntimeError("não consegui consultar as versões. Veja a internet") from e
        return estado()
    with _VEZ:
        if (lido or {}).get("sha256") != NOVA["sha256"] and BAIXA["estado"] != "baixando":
            BAIXA.update(estado="", pct=0, erro="", arquivo=None)
        NOVA.update({"versao": "", "notas": "", "url": "", "sha256": "", "bytes": 0, **(lido or {}), "quando": time.time()})
    return estado()


def estado():
    eu = numero(config.versao()); nova = numero(NOVA["versao"]); ha = bool(eu and nova and nova > eu)
    return {"versao": config.versao(), "nova": NOVA["versao"] if ha else "", "notas": NOVA["notas"] if ha else "", "mb": round(NOVA["bytes"] / 2**20), "pagina": PAGINA,
            "sozinho": bool(instalado()), "ligado": ligado(), "estado": BAIXA["estado"], "pct": BAIXA["pct"], "erro": BAIXA["erro"]}


def _pasta():
    d = config.pasta_config() / "atualizacao"; d.mkdir(parents=True, exist_ok=True); return d


def limpar():
    """Tira os instaladores já usados (cada um tem uns 200 MB)."""
    for f in _pasta().iterdir():
        if f.suffix in (".exe", ".parte") and f != BAIXA["arquivo"]:
            try:
                f.unlink()
            except OSError:
                pass                                        # o instalador que nos abriu ainda está fechando


def _baixar(n):
    import httpx
    dest = _pasta() / f"Kuroko-{n['versao']}-instalador.exe"; parte = dest.with_suffix(".parte"); soma = hashlib.sha256(); lido = 0
    try:
        with httpx.stream("GET", n["url"], follow_redirects=True, timeout=30) as r, open(parte, "wb") as f:
            r.raise_for_status()
            for b in r.iter_bytes(1 << 18):
                lido += len(b)
                if lido > MAXIMO:
                    raise RuntimeError("o arquivo é grande demais e foi descartado")
                f.write(b); soma.update(b); BAIXA["pct"] = min(99, round(100 * lido / n["bytes"])) if n["bytes"] else 0
        if soma.hexdigest() != n["sha256"]:
            raise RuntimeError("o arquivo baixado não confere com o oficial e foi descartado")
        os.replace(parte, dest); BAIXA.update(estado="pronta", pct=100, arquivo=dest)
    except Exception as e:
        print(f"[atualizar] {type(e).__name__}: {e}")
        BAIXA.update(estado="erro", arquivo=None, erro=str(e) if isinstance(e, RuntimeError) else "não consegui baixar. Veja a internet e o espaço em disco")
    finally:
        parte.unlink(missing_ok=True)


def baixar():
    with _VEZ:
        if not instalado() or not estado()["nova"]:
            raise RuntimeError("não há versão nova para instalar aqui")
        if BAIXA["estado"] in ("baixando", "pronta"):
            return estado()
        BAIXA.update(estado="baixando", pct=0, erro="", arquivo=None); n = dict(NOVA)
    threading.Thread(target=_baixar, args=(n,), daemon=True).start()
    return estado()


def instalar(japones):
    """Abre o instalador, que espera este processo sair, troca a versão e abre o Kuroko de novo."""
    raiz, f = instalado(), BAIXA["arquivo"]
    if not raiz or BAIXA["estado"] != "pronta" or not f:
        raise RuntimeError("baixe a versão nova primeiro")
    with open(f, "rb") as h:                                # pode ter mudado no disco desde o download
        if hashlib.file_digest(h, "sha256").hexdigest() != NOVA["sha256"]:
            BAIXA.update(estado="erro", erro="o arquivo baixado mudou e foi descartado", arquivo=None)
            raise RuntimeError(BAIXA["erro"])
    if japones:                                             # a troca limpa a pasta do Python, e o leitor de japonês mora nela
        config.salvar_cfg(refazer_japones=True)
    subprocess.Popen([str(f), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART", f"/DIR={raiz}", f"/ESPERAR={os.getpid()}", "/ABRIR=1", f"/LOG={_pasta() / 'instalar.log'}"],
                     cwd=_pasta(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x00000008 if os.name == "nt" else 0)      # DETACHED_PROCESS
