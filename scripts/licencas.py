"""Cria e emite as chaves do Kuroko Pro. Roda no computador de quem vende.

    python scripts/licencas.py criar                              uma vez: cria a chave secreta e grava a pública no código
    python scripts/licencas.py emitir "Nome do cliente"           licença sem prazo
    python scripts/licencas.py emitir "Nome do cliente" --dias 14 teste ou assinatura
    python scripts/licencas.py conferir KUROKO-...                de quem é a chave

A chave secreta fica em ~/.kuroko-vendas, com senha, fora do repositório. Quem a tiver emite licenças: guarde uma cópia num
lugar seguro e nunca a mande para ninguém. Se ela se perder, as licenças já vendidas continuam valendo, mas novas exigem
outro par, e aí as antigas param nas versões seguintes.
"""
import argparse, base64, csv, getpass, os, re, secrets, sys
from datetime import date, timedelta
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(RAIZ))
from cryptography.hazmat.primitives import serialization as ser                                   # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey                  # noqa: E402
from kuroko import licenca                                                                        # noqa: E402

PASTA = Path.home() / ".kuroko-vendas"
MODULO = RAIZ / "kuroko" / "licenca.py"


def publica(k) -> str:
    return base64.urlsafe_b64encode(k.public_key().public_bytes(ser.Encoding.Raw, ser.PublicFormat.Raw)).decode().rstrip("=")


def criar(senha: str) -> str:
    f = PASTA / "chave-secreta.pem"
    if f.exists():
        raise SystemExit(f"já existe uma chave em {f}; criar outra invalidaria as licenças vendidas")
    if len(senha) < 10:
        raise SystemExit("use uma senha com 10 letras ou mais")
    k = Ed25519PrivateKey.generate(); PASTA.mkdir(mode=0o700, parents=True, exist_ok=True)
    with os.fdopen(os.open(f, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as h:
        h.write(k.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.BestAvailableEncryption(senha.encode())))
    s, n = re.subn(r'^PUBLICA = "[^"]*"', f'PUBLICA = "{publica(k)}"', MODULO.read_text(encoding="utf-8"), flags=re.M)
    if n != 1:
        raise SystemExit(f"não achei PUBLICA em {MODULO}; escreva à mão: {publica(k)}")
    MODULO.write_text(s, encoding="utf-8")
    return publica(k)


def emitir(nome: str, dias: int, senha: str) -> str:
    f = PASTA / "chave-secreta.pem"
    if not f.exists():
        raise SystemExit("crie a chave primeiro: python scripts/licencas.py criar")
    try:
        k = ser.load_pem_private_key(f.read_bytes(), senha.encode())
    except ValueError:
        raise SystemExit("senha errada") from None
    if publica(k) != licenca.PUBLICA:
        raise SystemExit("a chave secreta não é o par da PUBLICA em kuroko/licenca.py: as licenças não funcionariam")
    d = {"id": secrets.token_hex(4), "nome": nome.strip(), "ate": (date.today() + timedelta(days=dias)).isoformat() if dias else ""}
    chave = licenca.montar(d, k.sign); licenca.abrir(chave)
    vendas = PASTA / "emitidas.csv"; novo = not vendas.exists()
    with vendas.open("a", newline="", encoding="utf-8-sig" if novo else "utf-8") as h:
        w = csv.writer(h, delimiter=";"); novo and w.writerow(["dia", "id", "nome", "vale até", "chave"]); w.writerow([date.today().isoformat(), d["id"], d["nome"], d["ate"], chave])
    return chave


def main():
    p = argparse.ArgumentParser(description="Chaves do Kuroko Pro"); s = p.add_subparsers(dest="o", required=True)
    s.add_parser("criar"); e = s.add_parser("emitir"); e.add_argument("nome"); e.add_argument("--dias", type=int, default=0); c = s.add_parser("conferir"); c.add_argument("chave")
    a = p.parse_args()
    if a.o == "criar":
        senha = getpass.getpass("Senha nova (guarde bem, não há como recuperar): ")
        if senha != getpass.getpass("De novo: "):
            raise SystemExit("as senhas são diferentes")
        criar(senha); print(f"Pronto. A chave secreta está em {PASTA}. A pública foi gravada em {MODULO.relative_to(RAIZ)}: a próxima versão sai com o Pro ligado.")
    elif a.o == "emitir":
        if a.dias < 0 or not a.nome.strip():
            raise SystemExit("informe o nome e um prazo positivo")
        print(emitir(a.nome, a.dias, getpass.getpass("Senha: ")))
    else:
        try:
            print(licenca.abrir(a.chave))
        except licenca.Invalida as x:
            raise SystemExit(str(x))


if __name__ == "__main__":
    main()
