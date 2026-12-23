"""Programa falso que imita claude, codex e agy nos testes (nenhuma IA é chamada)."""
import json, os, re, sys

nome = os.environ.get("FAKE_CLI", "claude")
argv = sys.argv[1:]
if argv[:1] == ["--version"]:
    print(f"{nome} 0.0.0 (teste)"); sys.exit(0)
for _s in (sys.stdin, sys.stdout):
    _s.reconfigure(encoding="utf-8")
entrada = sys.stdin.read()
with open(os.environ["FAKE_CLI_LOG"], "a") as f:
    f.write(json.dumps({"cli": nome, "argv": argv, "cwd": os.getcwd(), "vazia": not os.listdir("."),
                        "chave": os.environ.get("ANTHROPIC_API_KEY")}) + "\n")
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
