"""Servidor MCP do Kuroko: o Claude Code (logado na SUA assinatura) traduz os blocos pendentes.

É o caminho que a Anthropic permite para usar o plano Pro/Max: você abre o Claude Code, ele chama
as ferramentas do Kuroko. O Kuroko não toca no seu login.

Instalar no Claude Code (uma vez):
    claude mcp add kuroko -- python -m kuroko.mcp --biblioteca "C:/Users/voce/Kuroko"
Depois, no Claude Code: "traduza os blocos pendentes do Kuroko".

Fluxo: traduzir na interface com o provedor "manual" (ou qualquer um sem chave) deixa os blocos
em work/pendente_*.json → o Claude Code lê (kuroko_pendentes), responde (kuroko_responder) →
kuroko_redesenhar refaz o capítulo usando as respostas.
Protocolo: JSON-RPC 2.0 por stdin/stdout (MCP), sem dependências.
"""
import json, os, subprocess, sys
from pathlib import Path

from . import config

VERSAO = "2025-06-18"
FERRAMENTAS = [
    {"name": "kuroko_pendentes", "description": "Lista os blocos de tradução que estão esperando resposta, com o prompt "
     "(texto de cada balão já extraído por OCR, glossário e contexto) e o schema JSON da resposta. Traduza seguindo as "
     "regras do prompt e responda cada bloco com kuroko_responder.",
     "inputSchema": {"type": "object", "properties": {"obra": {"type": "string", "description": "nome da obra (opcional)"},
                                                      "limite": {"type": "integer", "description": "máximo de blocos (padrão 3)"}}}},
    {"name": "kuroko_responder", "description": "Grava a resposta de um bloco pendente (JSON no schema dado por kuroko_pendentes).",
     "inputSchema": {"type": "object", "required": ["bloco", "resposta"],
                     "properties": {"bloco": {"type": "string", "description": "o campo 'bloco' devolvido por kuroko_pendentes"},
                                    "resposta": {"type": "object", "description": "no formato pedido em schema"}}}},
    {"name": "kuroko_redesenhar", "description": "Refaz um capítulo (limpeza, diagramação, CBZ e PDF de prova) usando as respostas gravadas.",
     "inputSchema": {"type": "object", "required": ["obra", "capitulo"],
                     "properties": {"obra": {"type": "string"}, "capitulo": {"type": "string", "description": "ex.: cap001"}}}},
]


def _lib():
    return config.biblioteca()


def pendentes(obra=None, limite=3):
    out = []
    for f in sorted(_lib().glob("*/capitulos/*/work/pendente_*.json")):
        o = f.parents[3].name
        if obra and obra.lower() not in o.lower():
            continue
        d = json.loads(f.read_text(encoding="utf-8"))
        out.append({"bloco": str(f.relative_to(_lib())), "obra": o, "capitulo": f.parents[1].name,
                    "prompt": d["prompt"], "schema": d["schema"]})
    return {"total": len(out), "blocos": out[:int(limite or 3)]}


def responder(bloco, resposta):
    f = (_lib() / bloco).resolve()
    if _lib().resolve() not in f.parents or not f.name.startswith("pendente_") or not f.exists():
        raise ValueError("bloco inválido")
    d = json.loads(f.read_text(encoding="utf-8"))
    if isinstance(resposta, str):
        resposta = json.loads(resposta)
    itens = resposta.get("items")
    if not isinstance(itens, list) or not (itens or resposta.get("fora")):
        raise ValueError("a resposta precisa ter 'items' com as traduções, ou 'fora' com o que não se traduz")
    from . import economia
    pgs = [json.loads(q.read_text(encoding="utf-8")) for q in f.parent.glob("*.json") if q.stem in {str(i.get("ref", "")).rpartition("#")[0] for i in [*itens, *({"ref": r} for r in resposta.get("fora") or [])]}]
    resposta = economia.expandir(resposta, economia.textos(pgs)); enxuta = resposta["items"] is not itens; itens = resposta["items"]
    obrig = [] if enxuta else d["schema"]["properties"]["items"]["items"].get("required", [])
    for it in itens:
        falta = [k for k in obrig if k not in it]
        if falta:
            raise ValueError(f"item {it.get('page')}#{it.get('id')} sem os campos {falta}")
    resposta.setdefault("glossary", []); resposta.setdefault("chapter_summary", "")
    resposta["_uso"] = {"model": "claude-code (mcp)"}
    dest = f.parent / d["arquivo_resposta"]
    if dest.name.startswith("llm_extra_") and dest.exists():       # guarda também o que já tinha sido respondido antes
        novos = {(str(i["page"]), i["id"]) for i in itens}
        resposta["items"] = [i for i in json.loads(dest.read_text(encoding="utf-8"))["items"] if (str(i["page"]), i["id"]) not in novos] + itens
    dest.write_text(json.dumps(resposta, ensure_ascii=False, indent=1), encoding="utf-8")
    f.unlink()
    return {"ok": True, "gravado": d["arquivo_resposta"], "itens": len(itens),
            "faltam": pendentes(f.parents[3].name, 999)["total"]}


def redesenhar(obra, capitulo):
    root = (_lib() / obra).resolve(); cdir = root / "capitulos" / capitulo
    if _lib().resolve() not in root.parents or not cdir.exists():
        raise ValueError("obra ou capítulo não encontrado")
    serie = json.loads((root / "biblia.json").read_text(encoding="utf-8")).get("series", obra)
    env = config.aplicar_env(config.ambiente()); env.setdefault("ANTHROPIC_API_KEY", "dummy-sem-chave")
    r = subprocess.run([config.python(), "-m", "kuroko.batch", str(cdir), "--series", serie, "--lib", str(_lib()),
                        "--provider", "anthropic", "--skip-extract"], capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                       cwd=str(Path(__file__).resolve().parent.parent), **config.SEM_TERMINAL)
    linhas = [l for l in r.stdout.splitlines() if l.startswith(("[ok]", "=== pronto", "[llm]"))]
    return {"ok": r.returncode == 0, "resumo": linhas[-6:], "erro": r.stderr[-400:] if r.returncode else ""}


def _tratar(msg):
    m, p = msg.get("method"), msg.get("params") or {}
    if m == "initialize":
        return {"protocolVersion": p.get("protocolVersion", VERSAO), "capabilities": {"tools": {}},
                "serverInfo": {"name": "kuroko", "version": "0.1"}}
    if m == "tools/list":
        return {"tools": FERRAMENTAS}
    if m == "tools/call":
        a = p.get("arguments") or {}
        try:
            fn = {"kuroko_pendentes": lambda: pendentes(a.get("obra"), a.get("limite", 3)),
                  "kuroko_responder": lambda: responder(a["bloco"], a["resposta"]),
                  "kuroko_redesenhar": lambda: redesenhar(a["obra"], a["capitulo"])}[p["name"]]
            return {"content": [{"type": "text", "text": json.dumps(fn(), ensure_ascii=False)}]}
        except Exception as e:
            return {"content": [{"type": "text", "text": f"erro: {e}"}], "isError": True}
    if m == "ping":
        return {}
    raise KeyError(m)


def main():
    config.terminal_utf8()
    if "--biblioteca" in sys.argv:
        os.environ["KUROKO_LIB"] = sys.argv[sys.argv.index("--biblioteca") + 1]
    for linha in sys.stdin:
        if not linha.strip():
            continue
        msg = json.loads(linha)
        if "id" not in msg:            # notificação (ex.: notifications/initialized)
            continue
        try:
            resp = {"jsonrpc": "2.0", "id": msg["id"], "result": _tratar(msg)}
        except KeyError as e:
            resp = {"jsonrpc": "2.0", "id": msg["id"], "error": {"code": -32601, "message": f"método desconhecido: {e}"}}
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n"); sys.stdout.flush()


if __name__ == "__main__":
    main()
