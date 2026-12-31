import os, sys, types
import pytest
from kuroko import config, device, modelos


@pytest.fixture
def hub(tmp_path, monkeypatch):
    """huggingface_hub de mentira: guarda o arquivo numa pasta e entrega um atalho, como o de verdade."""
    blob = tmp_path / "blobs" / "abc"; blob.parent.mkdir(); blob.write_bytes(b"modelo"); ponta = tmp_path / "snap" / "m.onnx"; ponta.parent.mkdir()
    h = types.SimpleNamespace(blob=blob, ponta=ponta, baixou=[])

    def baixar(repo, nome, local_dir=None, force_download=False):
        if not local_dir:
            return str(ponta)
        h.baixou.append(nome); d = local_dir / nome; d.parent.mkdir(parents=True, exist_ok=True); d.write_bytes(b"modelo"); return str(d)
    monkeypatch.setitem(sys.modules, "huggingface_hub", types.SimpleNamespace(hf_hub_download=baixar))
    return h


@pytest.mark.skipif(os.name == "nt", reason="criar atalho exige permissão")
def test_abre_o_arquivo_e_nao_o_atalho(hub):
    hub.ponta.symlink_to(hub.blob); assert modelos.arquivo("a/b", "m.onnx") == str(hub.blob.resolve()) and not hub.baixou


def test_atalho_que_nao_abre_vira_copia_propria(hub):
    p = modelos.arquivo("a/b", "m.onnx"); assert p.startswith(str(config.pasta_config())) and hub.baixou == ["m.onnx"]
    assert modelos.arquivo("a/b", "m.onnx") == p and len(hub.baixou) == 1                       # da segunda vez já está lá


def test_biblioteca_que_tropeca_no_atalho(hub, monkeypatch):
    hf = sys.modules["huggingface_hub"]; certo = hf.hf_hub_download

    def baixar(repo, nome, local_dir=None, **k):
        if not local_dir:
            raise OSError(22, "The symbolic link cannot be followed because its type is disabled")
        return certo(repo, nome, local_dir=local_dir, **k)
    monkeypatch.setattr(hf, "hf_hub_download", baixar); assert open(modelos.arquivo("a/b", "m.onnx"), "rb").read() == b"modelo"


def test_modelo_estragado_baixa_de_novo_uma_vez(hub, monkeypatch):
    hub.ponta.write_bytes(b"cortado"); abertos = []

    def sessao(p, etapa):
        abertos.append(p)
        if p == str(hub.ponta.resolve()) or len(abertos) > 2:
            raise ValueError("[ONNXRuntimeError] : 7 : INVALID_PROTOBUF : Load model failed")
        return "ok"
    monkeypatch.setattr(device, "Sessao", sessao)
    assert modelos.abrir("a/b", "m.onnx", "deteccao") == "ok" and hub.baixou == ["m.onnx"]
    with pytest.raises(RuntimeError, match="antivírus"):
        modelos.abrir("a/b", "m.onnx", "deteccao")
    monkeypatch.setattr(device, "Sessao", lambda p, e: (_ for _ in ()).throw(MemoryError("sem memória")))
    with pytest.raises(MemoryError):                                                            # não é culpa do arquivo: não baixa à toa
        modelos.abrir("a/b", "m.onnx", "deteccao")
    assert len(hub.baixou) == 2
