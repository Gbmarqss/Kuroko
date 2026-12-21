"""Login pelo navegador (sem copiar chave): python -m kuroko.login openrouter

OpenRouter tem OAuth PKCE oficial: o navegador abre a página do OpenRouter, a pessoa entra com a
conta dela (Google, GitHub, e-mail) e autoriza; o OpenRouter devolve uma chave de API só desse
usuário, que o Kuroko guarda no cofre do sistema. Os créditos e limites são os da conta dela.
Doc: https://openrouter.ai/docs/use-cases/oauth-pkce
"""
import base64, hashlib, http.server, secrets, sys, threading, urllib.parse, webbrowser

AUTH_URL = "https://openrouter.ai/auth"
KEYS_URL = "https://openrouter.ai/api/v1/auth/keys"


def pkce():
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(48)).rstrip(b"=").decode()
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    return verifier, challenge


def url_login(callback: str, challenge: str) -> str:
    return AUTH_URL + "?" + urllib.parse.urlencode({"callback_url": callback, "code_challenge": challenge,
                                                     "code_challenge_method": "S256"})


def trocar_codigo(code: str, verifier: str) -> str:
    """Troca o código do callback pela chave do usuário."""
    import httpx
    r = httpx.post(KEYS_URL, json={"code": code, "code_verifier": verifier, "code_challenge_method": "S256"}, timeout=60)
    if r.status_code != 200 or "key" not in r.json():
        raise RuntimeError(f"OpenRouter recusou o código (HTTP {r.status_code})")
    return r.json()["key"]


def login_openrouter(porta=3000, abrir=True, espera=300):
    """Fluxo completo no terminal: servidor local de callback em 127.0.0.1, abre o navegador."""
    from . import config
    verifier, challenge = pkce()
    recebido = {}

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            recebido["code"] = (q.get("code") or [None])[0]
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers()
            self.wfile.write("<h2>Kuroko: login recebido. Pode fechar esta aba.</h2>".encode())

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", porta), H)
    url = url_login(f"http://localhost:{srv.server_port}/callback", challenge)
    print("Abra no navegador para entrar no OpenRouter:\n" + url, flush=True)
    if abrir:
        webbrowser.open(url)
    t = threading.Thread(target=srv.handle_request, daemon=True); t.start(); t.join(espera)
    srv.server_close()
    if not recebido.get("code"):
        raise SystemExit("login não concluído (sem código)")
    onde = config.guardar("openrouter", trocar_codigo(recebido["code"], verifier))
    print(f"[ok] OpenRouter conectado; chave guardada em: {onde}")


def main():
    alvo = sys.argv[1] if len(sys.argv) > 1 else "openrouter"
    if alvo == "openrouter":
        login_openrouter()
    elif alvo in ("claude", "claude-code"):
        print("O login do Claude é feito pelo próprio Claude Code: rode `claude` e use /login.\n"
              "O Kuroko só chama o programa oficial; ele não lê nem guarda esse token.")
    elif alvo in ("codex", "chatgpt"):
        print("O login do ChatGPT é feito pelo Codex CLI: rode `codex login`.")
    else:
        raise SystemExit("uso: python -m kuroko.login [openrouter|claude|codex]")


if __name__ == "__main__":
    main()
