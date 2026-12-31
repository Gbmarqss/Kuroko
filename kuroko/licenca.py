"""Licença do Kuroko Pro: uma chave assinada, conferida neste computador, sem internet e sem cadastro.

Quem vende assina a chave com `scripts/licencas.py`, que guarda a parte secreta fora do repositório. Aqui fica só a parte
pública, que confere e não consegue criar chaves. Enquanto PUBLICA estiver vazia não há venda: tudo fica liberado.

O código é AGPL: quem compila a própria versão pode tirar esta conferência. A chave vale pelo programa pronto, pelas
atualizações e pelo suporte; não é uma trava contra cópia.
"""
import base64, json, re
from datetime import date

from . import config

PUBLICA = ""                    # preenchida por: python scripts/licencas.py criar
LOJA = ""                       # endereço https da página de venda
PRO = {"psd": "Páginas em PSD", "link": "Link da prova para o cliente", "roteiro": "Trazer o roteiro de volta do Word ou da planilha"}
INICIO = "KUROKO-"


class Invalida(ValueError):
    pass


def _arq():
    return config.pasta_config() / "licenca.txt"


def _de64(t: str) -> bytes:
    return base64.b64decode(t + "=" * (-len(t) % 4), altchars=b"-_", validate=True)


def montar(dados: dict, assinar) -> str:
    """dados + assinatura num texto só. `assinar` recebe e devolve bytes (só quem vende tem)."""
    b = json.dumps(dados, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return INICIO + base64.urlsafe_b64encode(assinar(b) + b).decode().rstrip("=")


def abrir(chave: str) -> dict:
    """Os dados da licença, só se a assinatura confere. O prazo é visto em `estado`."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    t = re.sub(r"\s+", "", chave or "")                     # o e-mail costuma quebrar a chave em linhas
    if not t.startswith(INICIO) or len(t) > 4000:
        raise Invalida("isto não é uma chave do Kuroko")
    try:
        b = _de64(t[len(INICIO):]); Ed25519PublicKey.from_public_bytes(_de64(PUBLICA)).verify(b[:64], b[64:])
        d = json.loads(b[64:]); d["ate"] and date.fromisoformat(d["ate"])
        return {"id": str(d["id"]), "nome": str(d["nome"]), "ate": d["ate"]}
    except (InvalidSignature, ValueError, KeyError, TypeError):
        raise Invalida("esta chave não confere: copie de novo a mensagem inteira") from None


def _vencida(d: dict) -> bool:
    return bool(d["ate"]) and date.today() > date.fromisoformat(d["ate"])


def estado() -> dict:
    r = {"venda": bool(PUBLICA), "loja": LOJA if LOJA.startswith("https://") else "", "pro": PRO, "liberado": not PUBLICA, "licenca": None}
    if PUBLICA:
        try:
            d = abrir(_arq().read_text(encoding="utf-8")); r["licenca"] = {**d, "vencida": _vencida(d)}; r["liberado"] = not _vencida(d)
        except (OSError, Invalida):
            pass
    return r


def ativar(chave: str) -> dict:
    if not PUBLICA:
        raise Invalida("esta versão já vem com tudo liberado")
    d = abrir(chave)
    if _vencida(d):
        raise Invalida("esta chave já venceu")
    _arq().write_text(re.sub(r"\s+", "", chave), encoding="utf-8")
    return estado()


def remover() -> dict:
    _arq().unlink(missing_ok=True)
    return estado()
