"""Programa falso que imita claude, codex e agy nos testes (nenhuma IA é chamada)."""
import json, os, re, sys

nome = os.environ.get("FAKE_CLI", "claude")
argv = sys.argv[1:]
if argv[:1] == ["--version"]:
    print(f"{nome} 0.0.0 (teste)"); sys.exit(0)
for _s in (sys.stdin, sys.stdout):
    _s.reconfigure(encoding="utf-8")
entrada = sys.stdin.read()
if argv[:2] == ["auth", "status"]:
    print(os.environ.get("FAKE_CLI_AUTH") or '{"loggedIn": true, "authMethod": "claude.ai"}'); sys.exit(0)
with open(os.environ["FAKE_CLI_LOG"], "a") as f:
    f.write(json.dumps({"cli": nome, "argv": argv, "cwd": os.getcwd(), "vazia": not os.listdir("."),
                        "chave": os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("OPENAI_API_KEY")}) + "\n")
sem = os.environ["FAKE_CLI_LOG"] + ".semcota"          # {"claude": quando volta}: programas cuja cota acabou, com as mensagens reais de cada um
volta = json.load(open(sem)).get(nome) if os.path.exists(sem) else None
if isinstance(volta, str):                              # só a mensagem, sem o aviso de limite do plano
    print(json.dumps({"type": "result", "is_error": True, "result": volta})); sys.exit(1)
if volta and nome == "claude":
    print(json.dumps({"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": volta, "rateLimitType": "five_hour"}}))
    print(json.dumps({"type": "result", "is_error": True, "api_error_status": 429, "result": "You've hit your 5-hour limit \u00b7 resets 4pm (America/Sao_Paulo)"})); sys.exit(1)
if volta and nome == "codex":
    print("ERROR: You've hit your usage limit. Upgrade to Pro or try again in 2 hours 5 minutes.", file=sys.stderr); sys.exit(1)
if volta:
    print(json.dumps({"event": "result", "result": {"status": "ERROR", "error": "RESOURCE_EXHAUSTED: quota exceeded. Resets in 1h"}})); sys.exit(1)
ids = re.findall(r"\[(\d{3})#(\d+)\]", entrada)
data = {"items": [{"page": p, "id": int(i), "ocr_fixed": "X", "action": "translate", "translation": f"{nome} {i}",
                   "short": f"{nome} {i}", "confidence": 0.9, "needs_image": False, "note": "", "is_sfx": False}
                  for p, i in ids], "glossary": [], "chapter_summary": nome}
if nome == "codex":
    open(argv[argv.index("--output-last-message") + 1], "w").write(json.dumps(data))
elif nome == "agy":
    print(json.dumps({"event": "init", "init": {"tools": []}}))
    print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "structured_output": data,
                                                   "usage": {"input_tokens": 10, "output_tokens": 5, "thinking_tokens": 1}}}))
else:
    print(json.dumps({"type": "result", "is_error": False, "structured_output": data,
                      "usage": {"input_tokens": 10, "output_tokens": 5}}))
