"""Levar o capítulo para outros programas e trazer de volta: PSD em camadas, roteiro (Word e CSV) e glossário."""
import io, json, time, zipfile

import numpy as np
import pytest
from PIL import Image
from test_editor import BASE, cap, cli, novas_paginas  # noqa: F401

from kuroko import psd, revisao, roteiro

DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def esperar(cli, job):
    fim = time.time() + 60
    while time.time() < fim:
        j = cli.get(f"/api/jobs/{job['id']}").json()
        if j["estado"] not in ("na fila", "rodando"):
            return j
        time.sleep(0.05)
    raise AssertionError(j)


def it(i, original, traducao="", acao="translate", pg="001", **ed):
    return {"id": i, "rot": str(i), "tipo": "text_bubble", "ocr": original, "traducao": traducao, "acao": acao, "sfx": False, "nota": "", "editado": ed}


def como_lida(cap):
    """Completa as páginas falsas com o que o OCR de verdade grava, para poder redesenhar sem modelos."""
    for f in (cap / "work").glob("00?.json"):
        d = json.loads(f.read_text(encoding="utf-8"))
        f.write_text(json.dumps(dict(d, sfx_checked=True, items=[dict(i, refined=True, segments=[{"text": i["ocr"], "box": i["box"], "conf": .9}]) for i in d["items"]])))


def pag(pg, *itens):
    return {"id": pg, "itens": list(itens)}


# ------------------------------------------------------------------ PSD
@pytest.mark.parametrize("linha", [[7], [7] * 300, list(range(200)), [1, 1, 2, 2, 2, 3] * 60, [0] * 128 + [1] * 129])
def test_packbits_vai_e_volta(linha):
    a = np.array([linha, linha[::-1]], np.uint8); tam, b = psd.packbits(a); out, i = [], 0; assert len(tam) == 2 and sum(tam) == len(b)
    while i < len(b):
        n = b[i]; i += 1
        if n < 128:
            out += b[i:i + n + 1]; i += n + 1
        elif n > 128:
            out += [b[i]] * (257 - n); i += 1
    assert out == linha + linha[::-1]


def test_psd_tem_texto_editavel_e_a_mesma_imagem(cli, cap):
    tools = pytest.importorskip("psd_tools")
    assert cli.post(f"{BASE}/psd").status_code == 409                               # ainda sem a página pronta
    cli.put(f"{BASE}/itens/001/1", json={"translation": "AÇÃO, JÁ!", "giro": 15, "cor": "#c02020"}); cli.post(f"{BASE}/paginas/001/desenhar")
    r = cli.post(f"{BASE}/psd"); assert r.status_code == 200, r.text
    z = zipfile.ZipFile(cap.parents[1] / r.json()["arquivo"]); nomes = z.namelist()
    assert "001.psd" in nomes and "LEIA-ME.txt" in nomes and "fontes/ComicNeue-Bold.ttf" in nomes and any(n.startswith("fontes/licencas/") for n in nomes)
    d = tools.PSDImage.open(io.BytesIO(z.read("001.psd"))); assert [c.name for c in d] == ["Original", "Limpeza", "Textos"]
    [t] = [c for c in d[2] if c.kind == "type"]; assert t.text.replace("\r", " ").strip() == "AÇÃO, JÁ!" and abs(np.degrees(np.arctan2(t.transform[1], t.transform[0]))) == pytest.approx(15, abs=.1)
    assert (np.asarray(d.topil().convert("RGB")) == np.asarray(Image.open(cap / "output" / "001.png").convert("RGB"))).all()
    [a] = [a for a in cli.get(f"{BASE}/exportar").json()["arquivos"] if a["nome"].endswith(".zip")]; assert a["tipo"] == "PSD em camadas"
    assert not list(cap.parents[1].glob("kuroko-psd-*"))                            # não deixa pasta temporária


def test_tira_junta_paginas_ate_o_limite():
    from types import SimpleNamespace as N
    f = [N(nome=f"{k:03d}", altura=12000) for k in range(1, 6)]
    assert psd.grupos(N(tipo="tira", folhas=f)) == [["001", "002"], ["003", "004"], ["005"]]
    assert psd.grupos(N(tipo="paginas", folhas=f)) == [[x.nome] for x in f]


# ------------------------------------------------------------------ roteiro
TEXTOS = [("001#1", "balão", "HI; \"YOU\"", "OI, \"VOCÊ\"; TUDO BEM?", ""), ("001#2", "som (SFX)", "=BAM", "=BUM", ""), ("002#1", "balão", "逃げろ & <go>", "FUJA & <vá>\nJÁ", "nota")]


@pytest.mark.parametrize("nome", ["r.csv", "r.docx"])
def test_roteiro_vai_e_volta(nome):
    b = roteiro.csv_bytes(roteiro.COLUNAS, TEXTOS) if nome.endswith("csv") else roteiro.docx_bytes("Obra & Cia", TEXTOS)
    assert [(l["codigo"], l["original"], l["traducao"]) for l in roteiro.ler_roteiro(nome, b)] == [(c, o, " ".join(t.split())) for c, _, o, t, _ in TEXTOS]


def test_csv_abre_certo_no_excel_e_aceita_o_que_ele_salva():
    b = roteiro.csv_bytes(roteiro.COLUNAS, TEXTOS); assert b.startswith(b"\xef\xbb\xbf") and b"'=BUM" in b     # acentos certos e nada vira fórmula
    velho = "Código;Tradução\r\n001#1;AÇÃO\r\n".encode("cp1252"); assert roteiro.ler_roteiro("a.csv", velho) == [{"codigo": "001#1", "original": None, "traducao": "AÇÃO"}]
    assert roteiro.ler_roteiro("a.csv", "Original,Código,Tradução\nA,001#1,\"B, C\"\n".encode())[0]["traducao"] == "B, C"
    assert roteiro.ler_roteiro("a.csv", "Código\tTradução\n001#1\tB\n".encode("utf-16"))[0]["traducao"] == "B"


def test_word_com_mudancas_controladas():
    """Texto riscado não entra e texto inserido entra, mesmo dividido em pedaços."""
    b = roteiro.docx_bytes("X", [("001#1", "balão", "HI", "TROCAR", "")]); novo = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(b)) as a, zipfile.ZipFile(novo, "w") as z:
        for n in a.namelist():
            t = a.read(n).decode("utf-8")
            z.writestr(n, t.replace('<w:t xml:space="preserve">TROCAR</w:t></w:r>', '<w:t>EI</w:t></w:r><w:del><w:r><w:t>VELHO</w:t><w:delText>VELHO</w:delText></w:r></w:del><w:ins><w:r><w:t>, VOCÊ</w:t></w:r></w:ins>'))
    assert roteiro.ler_roteiro("a.docx", novo.getvalue())[0]["traducao"] == "EI, VOCÊ"


@pytest.mark.parametrize("nome,b", [("a.docx", b"nada"), ("a.xlsx", b"PK\x03\x04"), ("a.csv", b"a;b\n1;2\n"), ("a.png", b"x"), ("a.csv", b"")])
def test_roteiro_ruim_explica(nome, b):
    with pytest.raises(ValueError):
        roteiro.ler_roteiro(nome, b)


def test_docx_com_entidades_e_recusado():
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("word/document.xml", '<!DOCTYPE x [<!ENTITY a "b">]><x>&a;</x>')
    with pytest.raises(ValueError):
        roteiro.ler_roteiro("a.docx", b.getvalue())


def test_comparar_acha_o_texto_certo():
    pags = [pag("001", it(1, "HELLO", "OLÁ"), it(2, "BAM", "", "keep"), it(3, "WHAT…", "O QUÊ?")), pag("002", it(1, "GO", "VÁ", translation="VAI"), it(2, "...", "a"), it(3, "...", "b"))]
    l = lambda c, o, t: {"codigo": c, "original": o, "traducao": t}
    r = roteiro.comparar(pags, [l("001#1", "HELLO", "EI"), l("001#2", "BAM", "BUM"), l("001#3", 'WHAT...', "O QUÊ?"), l("005#9", "GO", "CORRE"), l("001#9", "...", "x"), l("009#1", "SUMIU", "y"), l("002#2", "...", "")])
    assert [(m["pagina"], m["id"], m["antes"], m["depois"]) for m in r["mudam"]] == [("001", 1, "OLÁ", "EI"), ("001", 2, "", "BUM"), ("002", 1, "VAI", "CORRE")]
    assert r["iguais"] == 1 and r["vazias"] == 1 and [p["codigo"] for p in r["perdidas"]] == ["001#9", "009#1"]      # repetido ou sumido: não adivinha


def test_trazer_roteiro_pela_tela(cli, cap):
    novas_paginas(cap, 2); como_lida(cap); w = cap / "work"
    b = cli.get(f"{BASE}/roteiro.docx"); assert b.headers["content-type"] == DOCX and "Cap.%20001" in b.headers["content-disposition"]
    ls = roteiro.ler_roteiro("a.docx", b.content); assert [(x["codigo"], x["traducao"]) for x in ls] == [("001#1", "OLÁ!"), ("001#2", ""), ("002#1", "T2"), ("002#2", "")]
    novo = roteiro.csv_bytes(roteiro.COLUNAS, [("001#1", "", "HELLO!", "E AÍ!", ""), ("001#2", "", "BAM", "", ""), ("002#1", "", "HELLO!", "T2", "")])
    enviar = lambda a: cli.post(f"{BASE}/roteiro", files={"arquivo": ("r.csv", novo)}, data={"aplicar": a})
    r = enviar("false").json(); assert [m["depois"] for m in r["mudam"]] == ["E AÍ!"] and "job" not in r and not revisao.ler(w)["itens"]      # só mostra
    r = enviar("true").json(); assert (j := esperar(cli, r["job"]))["estado"] == "concluído", "\n".join(j["log"][-6:])
    assert revisao.ler(w)["itens"]["001#1"]["translation"] == "E AÍ!" and "002#1" not in revisao.ler(w)["itens"]
    u = cli.post(f"{BASE}/historico/desfazer").json(); assert u["rotulo"] == "roteiro trazido de fora" and not revisao.ler(w)["itens"]
    assert cli.post(f"{BASE}/roteiro", files={"arquivo": ("r.csv", b"nada")}).status_code == 400 and cli.get(f"{BASE}/roteiro.exe").status_code == 404


# ------------------------------------------------------------------ glossário
def test_glossario_em_planilha(cli, cap):
    bp = cap.parents[1] / "biblia.json"; bp.write_text(json.dumps(dict(json.loads(bp.read_text(encoding="utf-8")), glossary=[{"term": "Guild", "pt": "Guilda", "fixo": True}, {"term": "@x", "translation": "arroba"}])))
    b = cli.get("/api/obras/Obra Teste/glossario.csv").content; ler = lambda n, x: cli.post("/api/obras/Obra Teste/glossario/ler", files={"arquivo": (n, x)})
    assert ler("g.csv", b).json()["termos"] == [{"term": "Guild", "pt": "Guilda"}, {"term": "@x", "pt": "arroba"}]
    assert ler("g.csv", "Hunter;Caçador\nhunter;Caçadora\n;x\n".encode()).json()["termos"] == [{"term": "hunter", "pt": "Caçadora"}]      # sem títulos
    assert ler("g.csv", b"\n").status_code == 400
