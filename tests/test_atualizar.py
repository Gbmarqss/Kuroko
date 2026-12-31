import hashlib, time
import httpx, pytest
from test_app import cli  # noqa: F401
from kuroko import app as a, atualizar as at, config

EXE = b"instalador novo" * 1000


def rel(tag="v2.3.4", conteudo=EXE, **k):
    nome = f"Kuroko-{tag[1:]}-instalador.exe"
    return {"tag_name": tag, "body": "* Melhorias", "assets": [{"name": nome, "size": len(EXE), "digest": "sha256:" + hashlib.sha256(conteudo).hexdigest(), "browser_download_url": at.BAIXAR + f"{tag}/{nome}"}], **k}


@pytest.fixture
def gh(isolado, monkeypatch):
    """Um GitHub de mentira e um Kuroko 1.1.0 instalado."""
    g = {"rel": rel(), "corpo": EXE, "pedidos": 0}; monkeypatch.setattr(config, "versao", lambda: "1.1.0"); monkeypatch.setattr(at, "instalado", lambda: isolado)

    class R:
        status_code = 200
        def __enter__(self): return self
        def __exit__(self, *x): pass
        def raise_for_status(self): pass
        def json(self): return g["rel"]
        def iter_bytes(self, n): yield g["corpo"]

    def get(url, **k):
        assert url == at.API; g["pedidos"] += 1; g["cab"] = k["headers"]
        if g["rel"] is None: raise httpx.ConnectError("sem rede")
        return R()
    monkeypatch.setattr(httpx, "get", get); monkeypatch.setattr(httpx, "stream", lambda *x, **k: R())
    for d, z in ((at.NOVA, {"quando": 0.0, "versao": "", "notas": "", "url": "", "sha256": "", "bytes": 0}), (at.BAIXA, {"estado": "", "pct": 0, "erro": "", "arquivo": None})):
        d.update(z)
    yield g
    at.NOVA.update(quando=0.0, versao="", sha256=""); at.BAIXA.update(estado="", arquivo=None)


def espera():
    fim = time.time() + 10
    while at.BAIXA["estado"] == "baixando" and time.time() < fim: time.sleep(.02)
    return at.BAIXA["estado"]


@pytest.mark.parametrize("tag, nova", [("v2.3.4", "2.3.4"), ("v1.10.0", "1.10.0"), ("v1.1.0", ""), ("v1.0.9", ""), ("teste", "")])
def test_so_oferece_versao_maior(gh, tag, nova):
    gh["rel"] = rel(tag); assert at.consultar(True)["nova"] == nova


@pytest.mark.parametrize("muda", [{"draft": True}, {"prerelease": True}, {"assets": []}, {"assets": [{**rel()["assets"][0], "digest": None}]},
                                  {"assets": [{**rel()["assets"][0], "browser_download_url": "https://exemplo.com/Kuroko-2.3.4-instalador.exe"}]}])
def test_versao_sem_instalador_confiavel_nao_aparece(gh, muda):
    gh["rel"] = {**rel(), **muda}; assert at.consultar(True)["nova"] == ""


def test_pergunta_pouco_nao_se_identifica_e_da_para_desligar(gh, cli):
    config.salvar_cfg(atualizar=False); at.consultar(); assert gh["pedidos"] == 0
    config.salvar_cfg(atualizar=True); at.consultar(); at.consultar(); assert gh["pedidos"] == 1 and gh["cab"]["User-Agent"] == "Kuroko"
    assert cli.get("/api/atualizacao").json()["nova"] == "2.3.4" and gh["pedidos"] == 1
    gh["rel"] = None; at.NOVA["quando"] = 0; assert at.consultar()["nova"] == "2.3.4"      # sem internet: nada muda e nada quebra
    assert cli.get("/api/atualizacao?agora=true").status_code == 502


def test_arquivo_trocado_e_descartado(gh, isolado):
    at.consultar(True); gh["corpo"] = b"outro programa"; at.baixar(); assert espera() == "erro" and "não confere" in at.BAIXA["erro"]
    assert list(at._pasta().iterdir()) == []
    gh["corpo"] = EXE; at.baixar(); assert espera() == "pronta"; at.BAIXA["arquivo"].write_bytes(b"trocado depois")
    with pytest.raises(RuntimeError, match="mudou"):
        at.instalar(False)


def test_instala_so_quando_da_e_guarda_o_leitor_de_japones(gh, cli, monkeypatch):
    abriu, saiu = [], []; monkeypatch.setattr(at.subprocess, "Popen", lambda c, **k: abriu.append(c)); monkeypatch.setitem(a.VIVOS, "sair", lambda: saiu.append(1))
    assert cli.post("/api/atualizacao/baixar").status_code == 409                                # ainda não consultou
    at.consultar(True); assert cli.post("/api/atualizacao/instalar").status_code == 409          # ainda não baixou
    assert cli.post("/api/atualizacao/baixar").status_code == 200 and espera() == "pronta"
    monkeypatch.setitem(a.JAPONES, "estado", "instalando"); assert "espere" in cli.post("/api/atualizacao/instalar").json()["detail"]; monkeypatch.setitem(a.JAPONES, "estado", "")
    monkeypatch.setattr(a, "japones", lambda: {"instalado": True}); assert cli.post("/api/atualizacao/instalar").status_code == 200
    time.sleep(1); assert saiu == [1] and "/ABRIR=1" in abriu[0] and any(x.startswith("/ESPERAR=") for x in abriu[0]) and config.ler_cfg()["refazer_japones"] is True


def test_fora_do_instalador_so_avisa(gh, cli, monkeypatch):
    monkeypatch.setattr(at, "instalado", lambda: None); at.consultar(True); v = cli.get("/api/atualizacao").json()
    assert v["nova"] == "2.3.4" and v["sozinho"] is False and cli.post("/api/atualizacao/baixar").status_code == 409


def test_configuracao_nunca_aparece_vazia(isolado):
    import threading
    config.salvar_cfg(biblioteca="x"); vistos, fim = [], threading.Event()

    def ler():
        while not fim.is_set():
            vistos.append(config.ler_cfg().get("biblioteca"))
    ts = [threading.Thread(target=ler) for _ in range(3)] + [threading.Thread(target=lambda k=k: [config.salvar_cfg(**{f"k{k}": n}) for n in range(150)]) for k in range(3)]
    [t.start() for t in ts]; [t.join() for t in ts[3:]]; fim.set(); [t.join() for t in ts[:3]]
    assert set(vistos) == {"x"} and [config.ler_cfg()[f"k{k}"] for k in range(3)] == [149] * 3


def test_configuracao_ocupada_nao_e_apagada(isolado, monkeypatch):
    """Simula o Windows negando o acesso: por um instante, espera; se não passa, não grava por cima."""
    from pathlib import Path
    config.salvar_cfg(biblioteca="x"); ler = Path.read_text; falhas = [3]

    def negado(self, *a, **k):
        if self.name == "config.json" and falhas[0]:
            falhas[0] -= 1; raise PermissionError(13, "acesso negado")
        return ler(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", negado); monkeypatch.setattr(config.time, "sleep", lambda s: None)
    assert config.salvar_cfg(tema="claro") == {"biblioteca": "x", "tema": "claro"}
    falhas[0] = 10**6
    with pytest.raises(PermissionError):
        config.salvar_cfg(tema="escuro")
    falhas[0] = 0; assert config.ler_cfg() == {"biblioteca": "x", "tema": "claro"}
