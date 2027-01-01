"""Etapas 6-7: revisão do OCR + tradução e escalonamento com recorte de imagem.

Provedores (MANGA_LLM_PROVIDER ou --provider):
  - "anthropic": API do Claude (ANTHROPIC_API_KEY ou `ant auth login`).
  - "openrouter": qualquer modelo do OpenRouter (OPENROUTER_API_KEY); MANGA_LLM_MODELS = lista
     separada por vírgula, em ordem de preferência (os seguintes são reserva quando o primeiro falha).
  - "local": LLM rodando no seu computador (Ollama, llama.cpp, LM Studio...) pela API compatível
     com OpenAI. MANGA_LOCAL_URL (padrão http://localhost:11434/v1), MANGA_LOCAL_MODEL (padrão
     qwen3:14b). Sem chave e sem custo; o escalonamento com imagem vai para o Claude se
     MANGA_ESC_PROVIDER=anthropic (padrão: o próprio modelo local).
  - "claude-code": Claude Code oficial já logado (assinatura Pro/Max; experimental, usa o limite do plano).
  - "codex": Codex CLI oficial logado com a conta do ChatGPT.
  - "gemini": chave grátis do Google AI Studio (GEMINI_API_KEY).
  - "antigravity": Antigravity CLI oficial (`agy`) logado com a conta Google.
  (detalhes em provedores.py)
  - "manual": não chama IA; todos os blocos ficam pendentes para o Claude Code responder via MCP (mcp.py).
  - "file": lê respostas gravadas em work/ (teste sem gastar API).
"""
import base64, io, json, os, re, time
from pathlib import Path
from PIL import Image
from .andamento import passo
from .documento import gravar
from .ocr import fix_glued, ocr_alt
from .sfx_br import PROMPT_REGRA
from . import consumo, custo, economia, memoria
from .economia import SAIDA, SCHEMA
from .limites import LimiteIA, estourou, volta_de
from .lang import is_ja, is_ko, sem_latim, ja_chars, asiaticos, caixa_alta, src, dst, base, classic, NOMES, LAT

# Sonnet traduz o capítulo (texto curto em JSON); o Opus entra só no escalonamento com imagem
ANTHROPIC_MODEL = os.environ.get("MANGA_LLM_MODEL", "claude-sonnet-5-5")
ANTHROPIC_MODEL_ESC = os.environ.get("MANGA_LLM_MODEL_ESC", "claude-opus-5-5")
EFFORT = os.environ.get("MANGA_LLM_EFFORT", "low")
OR_MODELS = [m for m in os.environ.get("MANGA_LLM_MODELS", "nvidia/nemotron-3.5-super-vl:free").split(",") if m]
CHUNK_ITEMS = int(os.environ.get("MANGA_CHUNK_ITEMS", "45"))

SYSTEM = """Você é tradutor e revisor de mangá, inglês -> português do Brasil.
Recebe o texto de um capítulo já extraído por OCR algorítmico (pode ter erros: letras trocadas,
palavras grudadas, ordem de linhas errada). Para cada item:
1. Corrija o OCR pelo contexto antes de traduzir (ex.: "Bepl" em "STAY IN Bepl" -> "STAY IN BED!").
2. Decida o que se traduz (fala, narração, SFX em inglês) e o que fica de fora (logos, título da obra,
   nomes de autor, créditos, texto em japonês, números soltos, lixo de OCR sem sentido).
3. Traduza para PT-BR natural, no registro do personagem, sem soar como tradução literal.
   Balões vizinhos podem ser a mesma frase continuada: mantenha a continuidade.
4. "cabe N" é o espaço do balão em letras: escreva enxuto para a tradução já caber.
5. Em "glossary" devolva nomes próprios, golpes, lugares e termos recorrentes novos com a forma
   adotada em PT-BR (mantenha nomes de pessoas como no original).
Alguns itens vêm com o recorte da imagem do texto original: leia o recorte quando o OCR estiver ruim.
Regras de qualidade (erros comuns, evite):
- NADA de inglês na tradução: gagueira também se traduz ("B-BUT" -> "M-MAS", "W-WHAT" -> "O-O QUÊ").
- Onomatopeia/interjeição: use a forma usada em mangá BR ("ARGH", "UGH" -> "ARGH", "UGH" podem ficar;
  "OUCH" -> "AI", "HUH?" -> "HÃ?", "WHOA" -> "UOU", "TSK" fica).
- O inglês não diz o gênero de quem fala: sem pista clara no texto, na bíblia ou no glossário, use forma que sirva aos dois
  ("THANK YOU" -> "VALEU" ou "AGRADEÇO", "I'M LOST" -> "ME PERDI", "I GOT WORRIED" -> "FIQUEI COM MEDO POR ELE"). Não chute o feminino.
- Resposta a "WOULD YOU MIND...?"/"SORRY TO...": "NOT AT ALL" aceita ("CLARO", "IMAGINA"), não recusa ("DE JEITO NENHUM").
- O "I" do começo às vezes some na leitura: "THINK..." seguido de "...ONE OF MY MEN" é "I THINK..." ("ACHO QUE..."), não uma ordem.
- Concordância de gênero e número, também entre balões da mesma frase ("TODAS AS TESTEMUNHAS") e acentuação correta ("DEPÕE", "VOCÊ", "É").
- Mantenha a caixa do original: se o OCR está em maiúsculas, a tradução inteira em maiúsculas.
Siga a bíblia e o glossário da obra quando houver. Em SFX que mistura japonês e uma legenda em
inglês, traduza só a parte em inglês.
""" + PROMPT_REGRA + "\n" + SAIDA

SYSTEM_JA = """Você é tradutor e revisor de mangá, japonês -> português do Brasil, no padrão das edições
brasileiras publicadas (JBC, Panini, NewPOP).
Recebe o texto de um capítulo já extraído por OCR algorítmico (manga-ocr). O OCR costuma ser bom, mas pode:
juntar furigana (leitura pequena ao lado do kanji) ao texto, trocar kanji parecido, ler arte como texto.
Para cada item:
1. Corrija o japonês pelo contexto (sem furigana duplicado) antes de traduzir.
2. Traduza fala, pensamento, narração, placas e onomatopeias que importam; fica de fora
   logo, título da obra, créditos, números soltos e lixo de OCR (arte lida como letra).
3. PT-BR natural, no registro do personagem (formal/informal, grosseiro, infantil,
   jeito de falar do Kansai etc.), sem soar literal. O japonês omite sujeito: deduza pelo contexto
   dos balões vizinhos. Balões seguidos podem ser a mesma frase continuada.
4. "cabe N" é o espaço do balão em letras: a tradução já deve nascer desse tamanho. Balões japoneses são altos e estreitos e o texto
   em português vai na horizontal: prefira frases enxutas.
5. sfx: onomatopeia/efeito sonoro (ドン, ガシャ, ちゅるるっ, シーン...).
   Onomatopeia: use a forma de mangá BR (ドキドキ -> TUM TUM, ゴゴゴ -> GOGOGO pode ficar,
   シーン -> SILÊNCIO..., バタン -> BAM, ニヤ -> sorriso); nunca uma frase.
6. glossary: nomes de pessoas (romanização Hepburn, ordem do original: 斉藤英二郎 -> Eijirou Saitou
   só se o texto usar assim; em geral sobrenome como chamado no balão), lugares, termos técnicos
   recorrentes e a forma adotada em PT-BR.
Regras:
- Honoríficos: mantenha -san, -kun, -chan, -sama, -senpai, -sensei como nas edições BR
  (斉藤先生 -> SAITOU-SENSEI); 先生 sozinho dirigido a médico/professor -> DOUTOR/PROFESSOR conforme a cena.
- Termos técnicos (medicina, direito, esporte...) com o termo correto usado no Brasil
  (研修医 -> MÉDICO RESIDENTE, 医師国家試験 -> EXAME NACIONAL DE MEDICINA).
- Reticências e pontuação: "…" -> "...", "!!" mantém, "?!" mantém. Gagueira japonesa (あ、あの) -> "A-AH..."/"É-É QUE...".
- Datas e unidades no formato BR (10月20日(土) -> 20 DE OUTUBRO (SÁB.)).
- NENHUM caractere japonês na tradução. Concordância e acentuação corretas.
""" + ("- Tradução inteira em MAIÚSCULAS (padrão das edições BR).\n" if caixa_alta() else "") + """
Siga a bíblia e o glossário da obra quando houver.
""" + SAIDA


def system_generic():
    """Qualquer outro par de idiomas (ex.: PT-BR -> EN para autor brasileiro publicar lá fora)."""
    o, d = NOMES.get(src(), src()), NOMES.get(dst(), dst())
    sfx = {"en": "a forma usada em quadrinhos/mangá em inglês (BAM, WHOOSH, THUD; batida de coração BA-DUMP)",
           "pt-br": "a forma usada em mangá no Brasil (BAM, VUUSH, TUM; coração TUM TUM)",
           "es": "a forma usada em quadrinhos em espanhol (¡PUM!, ¡ZAS!, BUM)"}.get(dst(), "a forma usual de quadrinhos no idioma de destino")
    ja = ("O OCR (manga-ocr) pode juntar furigana ao texto, trocar kanji parecido e ler arte como texto.\n"
          "Honoríficos (-san, -kun, -chan, -sensei) ficam como nas edições oficiais do idioma de destino.\n") if is_ja() else (
          "Coreano: o OCR pode juntar ou separar palavras no lugar errado. O texto omite sujeito e marca hierarquia (존댓말/반말):\n"
          "deduza quem fala com quem pelos balões vizinhos e passe isso no registro. Tratamentos (oppa, hyung, noona, unnie, sunbae,\n"
          "-nim, -ssi) seguem o uso das edições oficiais do idioma de destino: mantenha ou adapte, sempre do mesmo jeito na obra.\n"
          "Nomes em romanização revisada, salvo forma já no glossário. Onomatopeia coreana (쿵, 두근, 휙) também é is_sfx.\n") if is_ko() else ""
    caixa = ("- Tradução inteira em MAIÚSCULAS." if caixa_alta() else "- Use maiúsculas e minúsculas normais.") if sem_latim() \
        else "- Mantenha a caixa do original: OCR em maiúsculas -> tradução inteira em maiúsculas."
    return f"""Você é tradutor e revisor profissional de quadrinhos/mangá, {o} -> {d}.
Recebe o texto de um capítulo extraído por OCR algorítmico (pode ter erros: letra trocada, acento
perdido, palavras grudadas, ordem de linhas errada). {ja}Para cada item:
1. Corrija o original pelo contexto (acentos, letras trocadas) antes de traduzir.
2. Traduza fala, pensamento, narração, placas e onomatopeias; ficam de fora logo,
   título da obra, créditos, assinatura do autor, números soltos e lixo de OCR.
3. {d} natural, no registro do personagem (gíria, formalidade, sotaque), como uma
   edição oficial publicada no idioma de destino. Nada de tradução literal. Balões vizinhos podem
   ser a mesma frase continuada: mantenha a continuidade. Expressões e gírias locais viram o
   equivalente cultural (não explique, adapte). Nomes de pessoas não se traduzem.
4. "cabe N" é o espaço do balão em letras: escreva enxuto para a tradução já caber.
5. sfx: onomatopeia/efeito sonoro. Use {sfx}; nunca uma frase.
6. glossary: nomes próprios, lugares e termos recorrentes novos, com a forma adotada em {d}
   (campo "pt" = forma no idioma de destino).
Regras:
- NENHUMA palavra em {o} na tradução (gagueira também se adapta: "M-MAS" -> "B-BUT").
{caixa}
- Ortografia, concordância e pontuação corretas do idioma de destino.
Siga a bíblia e o glossário da obra quando houver.
{SAIDA}"""


def system_prompt():
    if classic():
        return SYSTEM
    if is_ja() and dst() == "pt-br":
        return SYSTEM_JA
    return system_generic()


# ------------------------------------------------------------------ montagem do pedido
def chapter_payload(pages, bible, prev=None, larguras=None, todas=None, outras=None):
    """larguras = {página: px} para dizer quanto cabe em cada balão; todas = páginas com todos os textos; outras = {ref: 2ª leitura}."""
    lines, larguras, outras = [], larguras or {}, outras or {}; cheias = {p["page"]: p["items"] for p in todas or pages}
    for p in pages:
        for it in p["items"]:
            ref = f'{p["page"]}#{it["id"]}'; n = economia.cabe(it, cheias.get(p["page"], []), larguras[p["page"]]) if larguras.get(p["page"]) else None
            marcas = ["fora do balão"] * (it["kind"] != "text_bubble") + ["leitura ruim"] * (it["ocr_conf"] < .6) + [f"cabe {n}"] * bool(n) \
                + ([f"2ª leitura: {outras[ref]}"] if outras.get(ref) else [])
            lines.append(f'[{ref}] ' + (f'({"; ".join(marcas)}) ' if marcas else "") + fix_glued(it["ocr"]))
    head = ""
    if bible:
        b = {k: bible[k] for k in ("series", "glossary", "summaries") if bible.get(k)}   # resumos: ver resumos.anteriores
        if b.get("glossary"):
            b["glossary"] = "; ".join(f'{g["term"]} = {g.get("pt", "")}' for g in economia.glossario_util(b["glossary"], pages))
        head += f"Bíblia da obra:\n{json.dumps(b, ensure_ascii=False)}\n\n"
        head += memoria.estilo_para_ia(bible.get("estilo")) + memoria.correcoes_para_ia(bible.get("correcoes"))
    if prev:
        head += "Traduções logo antes deste trecho (continuidade):\n" + "\n".join(prev[-12:]) + "\n\n"
    return head + "Itens em ordem de leitura:\n" + "\n".join(lines)


def _img_block(img: Image.Image, max_side=768):
    img = img.copy(); img.thumbnail((max_side, max_side))
    buf = io.BytesIO(); img.save(buf, "JPEG", quality=85)
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                         "data": base64.standard_b64encode(buf.getvalue()).decode()}}


def text_crop(page_img: Image.Image, item, pad=6):
    """Recorte justo só do texto: ~40-200 tokens. Usado quando o OCR algorítmico veio ruim."""
    x0, y0, x1, y1 = item["box"]
    return page_img.crop((max(0, x0 - pad), max(0, y0 - pad), min(page_img.width, x1 + pad), min(page_img.height, y1 + pad)))


def context_crop(page_img: Image.Image, item, scale=2.2):
    """Recorte em volta do balão (não a página toda): mostra o balão + quem está perto dele."""
    x0, y0, x1, y1 = item["bubble"] or item["box"]
    cx, cy, w, h = (x0 + x1) / 2, (y0 + y1) / 2, max((x1 - x0) * scale, 400), max((y1 - y0) * scale, 400)
    return page_img.crop((max(0, int(cx - w / 2)), max(0, int(cy - h / 2)),
                          min(page_img.width, int(cx + w / 2)), min(page_img.height, int(cy + h / 2))))


def image_tokens(img: Image.Image, max_side):
    w, h = img.size; f = min(1.0, max_side / max(w, h))
    return round((w * f) * (h * f) / 750)


# ------------------------------------------------------------------ provedores
STATS = {}


FALHAS = []          # por que a IA não respondeu (uma por bloco pendente)


def reset_stats():
    """Zera as métricas (uma vez por capítulo). in/out = gasto agora; *_total = agora + o que veio do cache."""
    STATS.clear(); FALHAS.clear()
    STATS.update({"calls": 0, "in": 0, "out": 0, "seconds": 0.0, "models": {}, "in_total": 0, "out_total": 0,
                  "blocos_cache": 0, "blocos_pendentes": 0, "recortes_imagem": 0, "de_graca": 0, "last": {}, "usd": 0.0, "usd_total": 0.0, "modelos_total": [],
                  "falhas": 0, "in_falhas": 0, "out_falhas": 0})


reset_stats()


def _uso(u_in, u_out, model, dt=0.0, usd=None):
    """usd = quanto o pedido custou; None quando não se paga por pedido ou o preço não é conhecido."""
    STATS["calls"] += 1; STATS["seconds"] += dt
    STATS["in"] += u_in; STATS["out"] += u_out; STATS["in_total"] += u_in; STATS["out_total"] += u_out
    STATS["models"][model] = STATS["models"].get(model, 0) + 1
    STATS["usd"] += usd or 0; STATS["usd_total"] += usd or 0
    STATS["last"] = {"in": u_in, "out": u_out, "model": model, **({"usd": usd} if usd else {})}
    _modelo_usado(model)


def _modelo_usado(m):
    if m and m not in STATS["modelos_total"]:
        STATS["modelos_total"].append(m)


def _from_cache(out):
    """Bloco lido do cache: soma no total o que ele custou quando foi gerado."""
    u = out.get("_uso") or {}
    STATS["blocos_cache"] += 1
    STATS["in_total"] += u.get("in", 0); STATS["out_total"] += u.get("out", 0); STATS["usd_total"] += u.get("usd", 0)
    _modelo_usado(u.get("model"))


def _save(path, out):
    out = dict(out, _uso=STATS.get("last", {}))
    gravar(path, json.dumps(out, ensure_ascii=False, indent=1))


def _n_imgs(content):
    return sum(1 for b in content if b.get("type") == "image")


def _parse_json(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    a, b = text.find("{"), text.rfind("}")
    return json.loads(text[a:b + 1])


def _call_anthropic(content, max_tokens=16000, model=None):
    import anthropic
    model = model or ANTHROPIC_MODEL
    client = anthropic.Anthropic()
    resp = client.beta.messages.create(
        model=model, max_tokens=max_tokens, system=system_prompt(),
        betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": [{k: v for k, v in b.items() if k != "_alt"} for b in content]}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError(f"modelo recusou: {resp.stop_details}")
    _uso(resp.usage.input_tokens, resp.usage.output_tokens, model,
         usd=custo.usd(custo.preco(getattr(resp, "model", None) or model), resp.usage.input_tokens, resp.usage.output_tokens))
    return json.loads(next(b.text for b in resp.content if b.type == "text"))


@__import__("functools").lru_cache(None)
def vision_models():
    """Modelos do OpenRouter que aceitam imagem (consulta a API uma vez)."""
    import httpx
    try:
        data = httpx.get("https://openrouter.ai/api/v1/models", timeout=60).json()["data"]
        return frozenset(m["id"] for m in data if "image" in (m.get("architecture", {}).get("input_modalities") or []))
    except Exception:
        return frozenset()


def _to_openai(content, vision=True):
    out = []
    for b in content:
        if b["type"] == "text":
            out.append({"type": "text", "text": b["text"]})
        elif not vision:          # modelo só-texto: manda a 2ª leitura do OCR no lugar da imagem
            out.append({"type": "text", "text": b.get("_alt") or "(imagem omitida: modelo sem visão)"})
        else:
            s = b["source"]
            out.append({"type": "image_url", "image_url": {"url": f'data:{s["media_type"]};base64,{s["data"]}'}})
    return out


def _call_openrouter(content, models=None, max_tokens=32000, tries=None, local=False, endpoint=None):
    """API compatível com OpenAI: OpenRouter, LLM local ou endpoint=(url, headers, visão) (ex.: Gemini)."""
    import httpx
    if endpoint:
        url, headers, vis = endpoint
    elif local:
        url = os.environ.get("MANGA_LOCAL_URL", "http://localhost:11434/v1").rstrip("/") + "/chat/completions"
        models = models or [os.environ.get("MANGA_LOCAL_MODEL", "qwen3:14b")]
        headers = {}
        vis = os.environ.get("MANGA_LOCAL_VISION", "0") == "1"      # modelo local que enxerga imagem?
    else:
        url = "https://openrouter.ai/api/v1/chat/completions"
        headers = {"Authorization": f"Bearer {os.environ['OPENROUTER_API_KEY']}", "X-Title": "Kuroko"}
        vis = None
    errors = []
    tries = tries or int(os.environ.get("MANGA_TRIES", "2"))
    for model in (models or OR_MODELS):
        for attempt in range(tries):
            t = time.time()
            try:
                r = httpx.post(url, timeout=float(os.environ.get("MANGA_TIMEOUT", "900")), headers=headers,
                               json={"model": model, "max_tokens": max_tokens,
                                     "messages": [{"role": "system", "content": system_prompt()},
                                                  {"role": "user", "content": _to_openai(content, vis if vis is not None else model in vision_models())}],
                                     "response_format": {"type": "json_schema", "json_schema":
                                                         {"name": "traducao", "strict": True, "schema": SCHEMA}}})
                dt = time.time() - t
                if r.status_code == 429 or r.status_code >= 500:
                    errors.append(f"{model}: HTTP {r.status_code} {r.text[:600] if r.status_code == 429 else ''}"); print(f"[llm] {model}: HTTP {r.status_code}, nova tentativa", flush=True)
                    falta = (volta_de(r.text) or 0) - time.time() if r.status_code == 429 else 0          # limite por minuto: o servidor diz quanto esperar
                    time.sleep(falta + 1 if 0 < falta <= 65 else float(os.environ.get("MANGA_RETRY_WAIT", "8")) * (attempt + 1)); continue
                j = r.json()
                if r.status_code != 200 or "choices" not in j:
                    errors.append(f"{model}: HTTP {r.status_code} {str(j)[:200]}"); break
                msg = j["choices"][0]["message"]
                u = j.get("usage", {})
                try:
                    data = _parse_json(msg.get("content") or "")
                except ValueError:       # resposta veio, mas inútil: os tokens foram gastos mesmo assim
                    STATS["falhas"] += 1
                    STATS["in_falhas"] += u.get("prompt_tokens", 0); STATS["out_falhas"] += u.get("completion_tokens", 0)
                    raise
                _uso(u.get("prompt_tokens", 0), u.get("completion_tokens", 0), model, dt, u.get("cost"))      # o OpenRouter informa o custo
                return data
            except (ValueError, KeyError) as e:      # JSON quebrado/cortado: tenta de novo
                errors.append(f"{model}: JSON inválido ({e})"); time.sleep(3)
            except Exception as e:
                errors.append(f"{model}: {type(e).__name__} {e}"); print(f"[llm] {model}: {type(e).__name__}", flush=True); time.sleep(5)
    motivo = "todos os modelos falharam: " + " | ".join(errors[-6:])
    if errors and all(re.search(r": HTTP (?:429|402) ", e) for e in errors):
        raise LimiteIA("gemini" if endpoint else "local" if local else "openrouter", motivo, volta_de(motivo))
    raise RuntimeError(motivo)


def imagens_ligadas():
    return os.environ.get("MANGA_IMAGENS", "auto") != "nunca"


def pedir_ia(content, provider, ocrs, escalate=False):
    """Chama a IA e completa a resposta enxuta. ocrs = {"003#5": texto lido}."""
    return economia.expandir(call_llm(content, provider, **({"escalate": True} if escalate else {})), ocrs)


def call_llm(content, provider, escalate=False):
    """Pede à IA e anota o consumo. Cota acabada vira LimiteIA: quem chama para, em vez de insistir."""
    t = time.time(); dados = {"imagens": _n_imgs(content)}
    try:
        out = _chamar(content, provider, escalate)
    except Exception as e:
        if provider == "manual":
            raise
        lim = e if isinstance(e, LimiteIA) else LimiteIA(provider, str(e), volta_de(str(e))) if estourou(str(e)) else None
        consumo.anotar(provider, seg=time.time() - t, ok=False, limite=bool(lim), **dados)
        if lim:
            print(f"[llm] {' '.join(lim.motivo.split())[:400]}", flush=True); raise lim from (None if lim is e else e)
        raise
    u = STATS.get("last") or {}
    consumo.anotar(provider, u.get("model"), u.get("in", 0), u.get("out", 0), time.time() - t, u.get("usd"), **dados)
    return out


def _chamar(content, provider, escalate=False):
    if provider == "anthropic":
        return _call_anthropic(content, model=ANTHROPIC_MODEL_ESC if escalate else None)
    if provider == "local":
        if escalate and os.environ.get("MANGA_ESC_PROVIDER") == "anthropic":
            return _call_anthropic(content, model=ANTHROPIC_MODEL_ESC)
        return _call_openrouter(content, max_tokens=int(os.environ.get("MANGA_LOCAL_MAX_TOKENS", "8192")), local=True)
    if provider == "openrouter":
        return _call_openrouter(content)
    if provider == "manual":       # quem responde é uma pessoa ou o Claude Code pelo MCP (kuroko.mcp)
        raise RuntimeError("aguardando resposta (Claude Code via MCP ou revisão manual)")
    from . import provedores as pv
    if provider == "claude-code":
        return pv.call_claude_code(content, system_prompt(), SCHEMA, escalate)
    if provider == "codex":
        return pv.call_codex(content, system_prompt(), SCHEMA, escalate)
    if provider == "antigravity":
        return pv.call_antigravity(content, system_prompt(), SCHEMA, escalate)
    if provider == "gemini":
        return pv.call_gemini(content, escalate)
    from . import servicos
    if provider in servicos.SERVICOS:
        return servicos.pedir(content, provider, system_prompt(), SCHEMA)
    raise ValueError(f"provedor desconhecido: {provider}")


# ------------------------------------------------------------------ checagem sem IA
EN_WORDS = {"BUT", "THE", "YOU", "WHAT", "WHY", "HOW", "YES", "AND", "IS", "ARE", "I'M", "DON'T",
            "IT'S", "THIS", "THAT", "WITH", "YOUR", "WE", "THEY", "HE'S", "SHE'S", "CAN'T", "WAIT",
            "PLEASE", "SORRY", "OKAY", "WHO", "WHERE", "NOT", "STOP", "HELP", "GO"}


def lint(r, estilo=None):
    """Problemas detectáveis por regra numa tradução. Corrige o que é seguro (caixa) e
    devolve a lista do que precisa de nova revisão. estilo = escolhas da obra (memoria.py)."""
    if r.get("action") != "translate":
        return []
    return _lint(r) + memoria.fora_do_estilo(r.get("translation"), estilo)


def _lint(r):
    issues = []
    if not classic() and not (is_ja() and dst() == "pt-br"):
        return _lint_generic(r)
    if is_ja():
        if caixa_alta():
            for k in ("translation", "short"):
                if r.get(k):
                    r[k] = r[k].upper()
        if ja_chars(r.get("translation")):
            issues.append("japonês na tradução")
        if not (r.get("translation") or "").strip():
            issues.append("tradução vazia")
        return issues
    src = re.sub(r"[^A-Za-z]", "", r.get("ocr_fixed", ""))
    if src and sum(c.isupper() for c in src) / len(src) > 0.8:
        for k in ("translation", "short"):
            if r.get(k) and r[k] != r[k].upper():
                r[k] = r[k].upper()
    toks = re.findall(r"[A-Za-z']+", (r.get("translation") or "").upper().replace("-", " "))
    en = [t for t in toks if t in EN_WORDS]
    if en:
        issues.append("inglês na tradução: " + ", ".join(sorted(set(en))))
    if not (r.get("translation") or "").strip():
        issues.append("tradução vazia")
    return issues


def _lint_generic(r):
    """Qualquer par: caixa alta como no original e palavras do idioma de origem que sobraram."""
    issues = []
    o = r.get("ocr_fixed", "")
    letters = re.sub(rf"[^{LAT}]", "", o)
    if (sem_latim() and caixa_alta()) or (letters and sum(c.isupper() for c in letters) / len(letters) > 0.8):
        for k in ("translation", "short"):
            if r.get(k):
                r[k] = r[k].upper()
    t = r.get("translation") or ""
    if sem_latim() and asiaticos(t):
        issues.append(f"{NOMES[src()]} na tradução")
    elif not sem_latim():
        try:
            from wordfreq import zipf_frequency as z
            so, de = base(src()), base(dst())
            sobra = sorted({w for w in re.findall(rf"[{LAT}]{{3,}}", t)
                            if z(w.lower(), so) >= 4.5 and z(w.lower(), de) < 2.0})
            if sobra:
                issues.append(f"{NOMES.get(src(), src())} na tradução: " + ", ".join(sobra))
        except ImportError:
            pass
    if not t.strip():
        issues.append("tradução vazia")
    return issues


# ------------------------------------------------------------------ etapas
def _chunks(pages, size):
    # SFX da 2ª passada não contam no tamanho: assim os blocos (e o cache) não mudam de fronteira
    cur, n = [], 0
    for p in pages:
        k = sum(1 for it in p["items"] if not it.get("sfx_pass"))
        if cur and n + k > size:
            yield cur; cur, n = [], 0
        cur.append(p); n += k
    if cur:
        yield cur


def review_translate(pages, bible, workdir: Path, provider="anthropic", pages_img=None, pedir=True, prontos=None):
    """Capítulo em texto, em blocos de páginas. Itens com OCR ruim levam o recorte do texto.
    pedir=False: só o que já foi respondido, sem chamar a IA. prontos = {(página, id): texto} já resolvidos pela pessoa no
    editor ("" = não se traduz): não são pedidos, mas entram como contexto."""
    prontos = prontos or {}
    cache = workdir / f"llm_review.json"
    if provider == "file":
        return json.loads(cache.read_text(encoding="utf-8"))
    items, glossary, summaries, prev = [], list((bible or {}).get("glossary", [])), [], []
    # cache por texto: respostas de execuções anteriores valem mesmo se o tamanho dos blocos mudou
    old, ocrs, larguras = {}, economia.textos(pages), {p["page"]: p["size"][0] for p in pages if p.get("size")}
    for f in sorted(workdir.glob("llm_bloco_*.json")) + sorted(workdir.glob("llm_extra_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8")); c = economia.expandir(d, ocrs)
            if c is not d:                   # resposta escrita à mão no formato enxuto
                gravar(f, json.dumps(c, ensure_ascii=False, indent=1))
            for r in c.get("items", []):
                old[(str(r.get("page")), r.get("id"))] = r
        except Exception:
            pass
    blocos = list(_chunks(pages, CHUNK_ITEMS))
    for n, chunk in enumerate(blocos):
        passo("ia", n, len(blocos))
        if not any(p["items"] for p in chunk):
            continue
        ck = workdir / f'llm_bloco_{chunk[0]["page"]}-{chunk[-1]["page"]}.json'
        terms = [g["term"] for g in glossary]
        b = dict(bible or {}); b["glossary"] = glossary
        ver = lambda p, it: (lambda: text_crop(pages_img[p["page"]], it)) if pages_img and p["page"] in pages_img else None
        graca = {}; outras = {}; recortes = []           # respondidos sem IA; 2ª leitura; os que só se resolvem vendo

        def triar(ps):
            """Caro (recortes e 2ª leitura): só quando a IA vai ser chamada ou falta resposta."""
            for p in ps:
                for it in p["items"]:
                    k = (p["page"], it["id"])
                    if k in prontos or k in graca:
                        continue
                    r = economia.de_graca(p["page"], it, ver(p, it))
                    if r:
                        graca[k] = r
                    elif ver(p, it) and economia.duvidoso(it, terms):
                        outra = "" if sem_latim() else fix_glued(ocr_alt(ver(p, it)()))
                        if outra and outra != fix_glued(it["ocr"]):
                            outras[f"{k[0]}#{k[1]}"] = outra
                        if imagens_ligadas() and economia.precisa_ver(it, outra, terms):
                            recortes.append((p, it))

        def montar(ps, ctx):
            content = [{"type": "text", "text": chapter_payload(ps, b, ctx, larguras, chunk, outras)}]
            for p, it in recortes:
                blk = _img_block(ver(p, it)(), max_side=384); blk["_alt"] = "(sem imagem)"
                content += [{"type": "text", "text": f'Recorte de [{p["page"]}#{it["id"]}], que a leitura não conseguiu:'}, blk]
            return content
        pend = workdir / f'pendente_{chunk[0]["page"]}-{chunk[-1]["page"]}.json'
        want_ids = [(p["page"], it["id"]) for p in chunk for it in p["items"]]
        feitos = [k for k in want_ids if k in prontos]; ctx = prev + [f'{it["ocr"]} => {prontos[p["page"], it["id"]]}' for p in chunk for it in p["items"] if prontos.get((p["page"], it["id"]))]
        if ck.exists():                      # bloco já traduzido numa execução anterior: não gasta API
            out = json.loads(ck.read_text(encoding="utf-8")); _from_cache(out)
        elif any(k in old for k in want_ids):   # blocos de outro tamanho, ou páginas trocadas de lugar no editor
            out = {"items": [dict(old[k], page=k[0]) for k in want_ids if k in old], "glossary": [], "chapter_summary": ""}
            STATS["blocos_cache"] += 1
        elif not pedir or len(feitos) == len(want_ids):
            out = {"items": [], "glossary": [], "chapter_summary": ""}
        else:
            triar(chunk)
            pedido = [q for p in chunk if (q := dict(p, items=[it for it in p["items"] if (p["page"], it["id"]) not in prontos and (p["page"], it["id"]) not in graca]))["items"]]
            STATS["de_graca"] += len(graca)
            try:
                if pedido:
                    content = montar(pedido, ctx); STATS["recortes_imagem"] += _n_imgs(content)
                    out = dict(pedir_ia(content, provider, ocrs), _estilo=b.get("estilo"))
                    out["items"] = [r for r in out["items"] if (str(r.get("page")), r.get("id")) not in graca] + list(graca.values()); _save(ck, out)
                else:
                    out = {"items": list(graca.values()), "glossary": [], "chapter_summary": ""}; gravar(ck, json.dumps(out, ensure_ascii=False, indent=1))
                pend.unlink(missing_ok=True)
            except LimiteIA:                 # sem cota, os próximos blocos também falhariam: para aqui, com o que já veio guardado
                raise
            except Exception as e:
                # API lenta/fora: não trava o lote. O bloco fica para revisão humana/Claude
                # (quem revisar grava a resposta em llm_bloco_*.json e roda de novo).
                print(f"[llm] bloco {chunk[0]['page']}-{chunk[-1]['page']} ficou PENDENTE: {str(e)[:400]}", flush=True); FALHAS.append(str(e))
                STATS["blocos_pendentes"] += 1
                pend.write_text(json.dumps({"prompt": SAIDA + "\n" + chapter_payload(pedido, b, ctx, larguras, chunk, outras), "arquivo_resposta": ck.name,
                                            "schema": SCHEMA}, ensure_ascii=False, indent=1), encoding="utf-8")
                out = {"items": [], "glossary": [], "chapter_summary": ""}
        # o estilo conferido é o do dia do pedido: mudar o estilo depois não faz o que já foi respondido voltar para a IA
        estilos = {}; want = {(p["page"], it["id"]) for p in chunk for it in p["items"]}
        got = [r for r in out.get("items", []) if (str(r.get("page")), r.get("id")) in want]
        for r in got:
            r["page"] = str(r["page"])
        missing = want - {(r["page"], r["id"]) for r in got} - set(feitos)
        if missing and got:                  # bloco respondido à mão ou item novo: o que não precisa de IA se completa aqui
            triar([dict(p, items=[it for it in p["items"] if (p["page"], it["id"]) in missing]) for p in chunk])
            got += [graca[k] for k in missing if k in graca]; missing -= set(graca)
        if missing and got:
            # itens novos (ex.: SFX da 2ª passada) num bloco já traduzido: pede só eles
            xk = workdir / f'llm_extra_{chunk[0]["page"]}-{chunk[-1]["page"]}.json'
            xp = workdir / f'pendente_extra_{chunk[0]["page"]}-{chunk[-1]["page"]}.json'
            ja = json.loads(xk.read_text(encoding="utf-8")) if xk.exists() else {"items": []}
            extra = [r for r in ja["items"] if (str(r.get("page")), r.get("id")) in missing]
            if extra:
                _from_cache(ja)
            pedir = missing - {(str(r["page"]), r["id"]) for r in extra}; xo = {"items": []}
            sub = [dict(p, items=[it for it in p["items"] if (p["page"], it["id"]) in pedir]) for p in chunk]
            sub = [p for p in sub if p["items"]]
            if sub and pedir:                # os que ainda não têm resposta (nem num pedido anterior)
                xc = montar(sub, ctx)
                try:
                    STATS["recortes_imagem"] += _n_imgs(xc); xo = pedir_ia(xc, provider, ocrs); _save(xk, dict(xo, items=ja["items"] + xo.get("items", []), _estilo=b.get("estilo"))); xp.unlink(missing_ok=True)
                except LimiteIA:
                    raise
                except Exception as e:
                    print(f"[llm] extra {xk.name} PENDENTE: {str(e)[:400]}", flush=True); FALHAS.append(str(e))
                    STATS["blocos_pendentes"] += 1
                    xp.write_text(json.dumps({"prompt": xc[0]["text"], "arquivo_resposta": xk.name,
                                              "schema": SCHEMA}, ensure_ascii=False, indent=1), encoding="utf-8")
            novos = [r for r in xo.get("items", []) if (str(r.get("page")), r.get("id")) in pedir]
            order = [(p["page"], it["id"]) for p in sub for it in p["items"]]
            if not novos and len(xo.get("items", [])) == len(order):   # modelo errou os ids: casa pela ordem
                novos = xo["items"]
                for r, (pg, i) in zip(novos, order):
                    r["page"], r["id"] = pg, i
            extra += novos
            for r in extra:
                r["page"] = str(r["page"])
            got += extra; estilos = {(r["page"], r["id"]): (b.get("estilo") if sub else ja.get("_estilo")) for r in extra}
            missing -= {(r["page"], r["id"]) for r in extra}
        if missing and got:
            print(f"[llm] aviso: {len(missing)} itens sem resposta no bloco (ficam no original)")
        for r in got:
            iss = lint(r, estilos.get((r["page"], r["id"]), out.get("_estilo")))
            if iss:
                r["note"] = (r.get("note", "") + " | lint: " + "; ".join(iss)).strip(" |")
                r["confidence"] = min(r.get("confidence", 1), 0.5)   # força o escalonamento
        items += got
        known = {g["term"].lower() for g in glossary}
        glossary += [g for g in out.get("glossary", []) if g.get("term") and g["term"].lower() not in known]
        summaries.append(out.get("chapter_summary", ""))
        prev += [f'{r["ocr_fixed"]} => {r["translation"]}' for r in got if r["action"] == "translate"]
        print(f"[llm] bloco {chunk[0]['page']}-{chunk[-1]['page']}: {len(got)}/{len(want)} itens, {len(graca)} sem precisar de IA, {len(recortes)} com recorte de imagem")
    result = {"items": items, "glossary": glossary, "chapter_summary": " ".join(s for s in summaries if s)}
    cache.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    return result


def traduzir_avulsos(pages, ed, bible, workdir: Path, provider, res, pedir=True):
    """Caixas que o usuário mandou a IA traduzir no editor (campo "ia" = texto original a traduzir).
    Cada texto é pedido uma vez só (llm_caixas.json). Erro interrompe com o motivo: foi um pedido direto."""
    f = workdir / "llm_caixas.json"; feitas = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    quer = {(p["page"], it["id"]): t for p in pages for it in p["items"]
            if (t := ed["itens"].get(f'{p["page"]}#{it["id"]}', {}).get("ia"))}
    falta = {k for k, t in quer.items() if feitas.get(f"{k[0]}#{k[1]}", {}).get("texto") != t}
    if falta and pedir:
        sub = [dict(p, items=[dict(it, ocr=quer[p["page"], it["id"]], ocr_conf=1.0) for it in p["items"] if (p["page"], it["id"]) in falta]) for p in pages]
        sub = [p for p in sub if p["items"]]; ate = max(p["page"] for p in sub)
        prev = [f'{r["ocr_fixed"]} => {r["translation"]}' for k, r in sorted(res.items()) if r["action"] == "translate" and k[0] <= ate]
        try:
            out = pedir_ia([{"type": "text", "text": chapter_payload(sub, bible, prev)}], provider, economia.textos(sub))
        except LimiteIA:
            raise
        except Exception as e:
            raise SystemExit(f"a IA não respondeu: {str(e)[:300]}")
        its = out.get("items", []); ordem = [(p["page"], it["id"]) for p in sub for it in p["items"]]
        if {(str(r.get("page")), r.get("id")) for r in its} != falta and len(its) == len(ordem):      # errou os ids: casa pela ordem
            for r, (pg, i) in zip(its, ordem):
                r["page"], r["id"] = pg, i
        for r in its:
            k = (str(r.get("page")), r.get("id"))
            if k in falta:
                r["page"] = k[0]; feitas[f"{k[0]}#{k[1]}"] = {"texto": quer[k], "resposta": r}
        gravar(f, json.dumps(feitas, ensure_ascii=False, indent=1))
        print(f"[llm] {len(its)} caixa(s) traduzida(s) a pedido")
    return [dict(feitas[f"{k[0]}#{k[1]}"]["resposta"]) for k in quer if f"{k[0]}#{k[1]}" in feitas]


def escalate_with_crops(flagged, pages_img, pages, bible, workdir: Path, provider="anthropic", pedir=True):
    """Segunda olhada nos trechos difíceis. O recorte da cena (até 512 px) só vai quando a dúvida é visual; palavra que
    sobrou no idioma original se corrige pelo texto, no modelo comum."""
    empty = {"items": [], "glossary": [], "chapter_summary": ""}
    if not flagged:
        return empty
    if provider == "file":
        f = workdir / "llm_escalate.json"
        return json.loads(f.read_text(encoding="utf-8")) if f.exists() else empty
    so_texto = lambda r: not imagens_ligadas() or r.get("esquecido") or "lint:" in (r.get("note") or "") and not r.get("needs_image")
    flagged = [r for r in flagged if imagens_ligadas() or r.get("esquecido") or "lint:" in (r.get("note") or "")]
    if not flagged:
        return empty
    ids = sorted(f'{r["page"]}#{r["id"]}' for r in flagged[:20])
    f = workdir / "llm_escalate.json"
    if f.exists():                                   # mesmo conjunto já revisado: não gasta API
        old = json.loads(f.read_text(encoding="utf-8"))
        if old.get("ids") == ids or not pedir:
            _from_cache(old)
            for r in old.get("items", []):
                r["page"] = str(r["page"])
            return old
    if not pedir:
        return empty
    content = [{"type": "text", "text": "Revise estas traduções. Onde houver recorte da cena, olhe quem fala, gênero e objeto. "
                "Corrija também leitura errada e qualquer palavra que tenha ficado no idioma original. "
                "Devolva só os textos listados abaixo.\n\n" + memoria.estilo_para_ia((bible or {}).get("estilo"))}]
    est = 0
    for r in flagged[:20]:
        page = next(p for p in pages if p["page"] == r["page"]); it = next(i for i in page["items"] if i["id"] == r["id"])
        linha = f'[{r["page"]}#{r["id"]}] original: {r["ocr_fixed"]} | tradução atual: {r["translation"]}' + (f' | dúvida: {r["note"]}' if r.get("note") else "")
        content.append({"type": "text", "text": linha})
        if not so_texto(r):
            crop = context_crop(pages_img[r["page"]], it); est += image_tokens(crop, 512); blk = _img_block(crop, max_side=512)
            alt = it["ocr"] if sem_latim() else fix_glued(ocr_alt(text_crop(pages_img[r["page"]], it)))
            blk["_alt"] = f"(sem imagem) 2ª leitura do OCR: {alt}"; content.append(blk)
    passo("ia", 1, 1, "Conferindo os trechos difíceis")
    print(f"[llm] escalonamento: {min(20, len(flagged))} itens, {_n_imgs(content)} com recorte de cena (~{est} tokens de imagem)")
    try:
        STATS["recortes_imagem"] += _n_imgs(content)
        out = pedir_ia(content, provider, {f'{r["page"]}#{r["id"]}': r["ocr_fixed"] for r in flagged}, escalate=bool(_n_imgs(content)))
    except Exception as e:
        print("[llm] escalonamento falhou, mantendo tradução só-texto:", e); return empty
    out["ids"] = ids
    _save(f, out); out["_uso"] = STATS.get("last", {})
    for r in out.get("items", []):
        r["page"] = str(r["page"])
    return out
