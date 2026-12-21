from kuroko import revisao


def test_editar_guarda_historico(tmp_path):
    revisao.editar(tmp_path, "001", 1, {"translation": "OI", "estado": "revisado"})
    revisao.editar(tmp_path, "001", 1, {"translation": "OLÁ", "comentario": "melhor assim"})
    d = revisao.ler(tmp_path)
    it = d["itens"]["001#1"]
    assert it["translation"] == "OLÁ" and it["estado"] == "revisado"
    assert it["comentarios"][0]["texto"] == "melhor assim"
    assert [h["depois"] for h in d["historico"] if h["campo"] == "translation"] == ["OI", "OLÁ"]


def test_aplicar_sobrepoe_ia(tmp_path):
    pages = [{"page": "001", "items": [{"id": 1, "ocr": "HI"}, {"id": 2, "ocr": "BAM"}]}]
    res = {("001", 1): {"page": "001", "id": 1, "translation": "OI (IA)", "short": "OI", "action": "translate", "confidence": 0.4}}
    revisao.editar(tmp_path, "001", 1, {"translation": "OLÁ!"})
    revisao.editar(tmp_path, "001", 2, {"translation": "BAM!"})        # item que a IA não respondeu
    assert revisao.aplicar(res, pages, tmp_path) == 2
    r = res[("001", 1)]
    assert r["translation"] == r["short"] == "OLÁ!" and r["translation_ia"] == "OI (IA)"
    assert r["confidence"] == 1.0 and r["humano"]
    assert res[("001", 2)]["translation"] == "BAM!"


def test_fonte_manual(tmp_path):
    fonts = {("001", 1): {"font": "A.ttf", "font_src": "auto"}}
    revisao.editar(tmp_path, "001", 1, {"font": "Bangers-Regular.ttf"})
    revisao.fontes(fonts, tmp_path)
    assert fonts[("001", 1)] == {"font": "Bangers-Regular.ttf", "font_src": "manual"}
