import json
import pytest
from pathlib import Path
from conftest import pagina_falsa
from test_app import cli  # noqa: F401
from kuroko import duvidas, revisao

GLOS = [{"term": "Guild", "pt": "Guilda"}]


def cods(original, texto, **m):
    ctx = {k: m.pop(k) for k in ("glossario", "repetidos", "letra", "de", "para") if k in m}
    i = {"original": original, "bruto": original, "texto": texto, "acao": "translate", "balao": True, "sfx": False, "confianca": .95, "humano": False,
         "lint": [], "coube": True, "tamanho": 20, "tamanho_original": 22, **m}
    return {x["cod"].split(":")[0] for x in duvidas.motivos(i, **ctx)}


@pytest.mark.parametrize("orig, certo, errado, cod", [
    ("THERE ARE 12 OF THEM!", "SÃO 12!", "SÃO 21!", "numero"),
    ("GIVE ME TWO, NO, 3 DAYS.", "ME DÊ DOIS, NÃO, TRÊS DIAS.", "ME DÊ DOIS, NÃO, QUATRO DIAS.", "numero"),
    ("ARE YOU COMING?", "VOCÊ VEM?", "VOCÊ VEM.", "pergunta"),
    ("I DON'T KNOW HIM.", "EU NÃO CONHEÇO ELE.", "EU CONHEÇO ELE.", "negacao"),
    ("THE GUILD IS CLOSED.", "A GUILDA FECHOU.", "O CLUBE FECHOU.", "glossario"),
    ("HE CAME BACK TO THE CITY LAST NIGHT TO LOOK FOR HIS OLD FRIEND.", "ELE VOLTOU À CIDADE ONTEM À NOITE PARA PROCURAR O VELHO AMIGO.", "ELE VOLTOU.", "curta"),
    ("LET'S GO HOME", "VAMOS PRA CASA", "LET'S GO HOME", "igual")])
def test_acha_o_erro_e_nao_reclama_do_certo(orig, certo, errado, cod):
    assert cods(orig, certo, glossario=GLOS) == set()
    assert cod in cods(orig, errado, glossario=GLOS)


def test_desenho_leitura_e_som():
    assert cods("HELLO THERE", "", acao="pendente") == {"sem_traducao"}
    assert "nao_coube" in cods("HELLO THERE", "OI, GENTE", coube=False)
    assert "letra_pequena" in cods("HELLO THERE", "OI, GENTE", tamanho=8, tamanho_original=24, letra=22)
    assert "letra_pequena" not in cods("シャコーン", "SHAAC", tamanho=8, tamanho_original=24, letra=22, de="ja")


def test_mesma_fala_de_dois_jeitos():
    r = duvidas.iguais([("BEHIND THE SCHOOL", "ATRÁS DA ESCOLA"), ("BEHIND THE SCHOOL", "ATRÁS DA ESCOLA"), ("BEHIND THE SCHOOL", "ATRÁS DO PRÉDIO")])
    assert "diferente" in cods("BEHIND THE SCHOOL", "ATRÁS DO PRÉDIO", repetidos=r) and "diferente" not in cods("BEHIND THE SCHOOL", "ATRÁS DA ESCOLA", repetidos=r)


def test_aprovar_tira_da_fila_e_motivo_novo_traz_de_volta(cli, isolado):
    c = pagina_falsa(Path(isolado) / "lib"); base = "/api/obras/Obra Teste/cap/cap001"; f = c / "work" / "llm_bloco_001-001.json"
    j = json.loads(f.read_text(encoding="utf-8")); j["items"][0].update(ocr_fixed="ARE YOU 12?", translation="VOCÊ TEM 21?"); f.write_text(json.dumps(j), encoding="utf-8")
    it = lambda n=0: cli.get(base).json()["paginas"][0]["itens"][n]
    conta = lambda: cli.get("/api/obras/Obra Teste").json()["capitulos"][0]["revisar"]
    assert it()["conferir"] and it()["motivos"][0]["cod"] == "numero:12"
    n = conta(); assert n == sum(i["conferir"] for i in cli.get(base).json()["paginas"][0]["itens"])
    assert cli.put(f"{base}/itens/001/1", json={"estado": "aprovado"}).json()["pagina"]["itens"][0]["conferir"] is False
    assert conta() == n - 1                                                        # a lista de capítulos conta igual ao editor
    cli.put(f"{base}/itens/001/1", json={"translation": "VOCÊ TEM 12."}); assert it()["conferir"] and it()["motivos"][0]["cod"] == "pergunta"
    cli.put(f"{base}/itens/001/1", json={"translation": "VOCÊ TEM 12?", "estado": "aprovado"}); assert not it()["conferir"] and [m["cod"] for m in it()["motivos"]] == ["leitura"]      # o que já foi aceito não volta
    assert cli.post(f"{base}/historico/desfazer").status_code == 200; assert it()["conferir"]                          # desfazer devolve à fila
    cli.put(f"{base}/itens/001/2", json={"estado": "aprovado"}); assert it(1)["conferir"]      # sem tradução não há o que aprovar
    cli.put(f"{base}/itens/001/1", json={"translation": "VOCÊ TEM 12?", "estado": "aprovado"}); assert not it()["conferir"]
    cli.put(f"{base}/itens/001/1", json={"translation": ""}); assert it()["conferir"] and it()["motivos"][0]["cod"] == "sem_traducao"      # apagou a tradução: volta, mesmo aprovado
    assert "visto" not in json.dumps([h["campo"] for h in revisao.ler(c / "work")["historico"]])


def test_fala_curta_que_ficou_em_ingles_aparece():
    fica = lambda o, **m: cods(o, "", acao="keep", **m)
    for o in ("YES.", "BYE!", "PLEASE, COME ON IN!", "HOLD ON!"):
        assert fica(o) == {"no_original"}, o
    for o in ("AH...", "SATO-SAN...", "KUROKO.", "HNGH...", "NGH!", "?!"):
        assert not fica(o), o
    assert not fica("YES.", humano=True) and not fica("YES.", sfx=True)
    assert fica("WHAT IS HIS PURPOSE IN COMING HERE?", balao=False) == {"fora_no_original"}
    assert not fica("KUROKO DEMO", balao=False) and not fica("TRANSLATION: ANA LETTERING: BIA EDITING: CAIO", balao=False)


def test_feminino_chutado_e_aspas_soltas():
    vira = lambda t: cods("THANK YOU FOR IT", t)
    for t in ("OBRIGADA POR VIR.", "ESTOU PERDIDA...", "...ENTÃO FIQUEI PREOCUPADA,", "VOCÊ TAMBÉM PARECE BEM CANSADA."):
        assert "genero" in vira(t), t
    for t in ("OBRIGADO POR TUDO.", "VALEU MESMO.", "ESTOU DE SAÍDA.", "A PORTA ESTÁ FECHADA.", "VOCÊ ESTÁ NA ENTRADA.", "ESTOU NA PARADA."):
        assert "genero" not in vira(t), t
    assert "aspas" in vira('"ERA SÓ ISSO!') and "aspas" not in vira('"ERA SÓ" ISSO!')


def test_efeito_ambiguo_nao_vira_bicho():
    from kuroko import sfx_br
    r = {"action": "translate", "ocr_fixed": "TINGLE", "translation": "FORMIGA"}
    sfx_br.apply({"kind": "text_bubble", "ocr": "TINGLE"}, r); assert r["translation"] == "ARREPIO"
