import os, stat, sys
import pytest
from kuroko import config, login


@pytest.mark.skipif(os.name == "nt", reason="permissões POSIX")
def test_chave_em_arquivo_privado():
    config.guardar("gemini", "segredo")
    f = config.pasta_config() / "credenciais.json"
    assert stat.S_IMODE(f.stat().st_mode) == 0o600
    env = config.aplicar_env({})
    assert env["GEMINI_API_KEY"] == "segredo"
    config.apagar("gemini")
    assert config.ler("gemini") is None


def test_pkce():
    v, c = login.pkce()
    assert 43 <= len(v) <= 128 and "=" not in c
    u = login.url_login("http://localhost:1/cb", c)
    assert u.startswith("https://openrouter.ai/auth?") and "code_challenge_method=S256" in u
