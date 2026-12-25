// Kuroko — interface local (sem build). Telas: Início, Obra, Editor (4 modos), Exportar.
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const enc = encodeURIComponent;
const LANGS = { en: "Inglês", ja: "Japonês", ko: "Coreano", pt: "Português", "pt-br": "Português (BR)", es: "Espanhol", fr: "Francês", it: "Italiano", de: "Alemão" };
const ETAPA = { novo: ["", "Novo"], pendente: ["er", "IA pendente"], "revisão": ["av", "Em revisão"], pronto: ["ac", "Pronto"], aprovado: ["ok", "Aprovado"] };
const ESTADOS = { rascunho: "Rascunho", traduzido: "Traduzido", revisado: "Revisado", aprovado: "Aprovado" };

async function api(url, opt = {}) {
  const o = { ...opt, headers: { ...(opt.body && !(opt.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opt.headers || {}) } };
  if (o.body && typeof o.body !== "string" && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  const r = await fetch(url, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.detail || j.erro || `erro ${r.status}`);
  return j;
}
function aviso(msg, erro = false) {
  const a = $("#aviso"); a.textContent = msg; a.className = "aviso" + (erro ? " erro" : ""); a.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => (a.hidden = true), erro ? 6000 : 2600);
}
function modal(html, aoAbrir) {
  const m = $("#modal"); m.innerHTML = `<div class="janela">${html}</div>`; m.hidden = false;
  m.onclick = (e) => { if (e.target === m) fecharModal(); };
  aoAbrir && aoAbrir($(".janela", m));
  $("input,textarea,select", m)?.focus();          // na hora: o que for digitado logo já cai no campo
}
const fecharModal = () => { $("#modal").hidden = true; $("#modal").innerHTML = ""; };

// ---------------------------------------------------------------- tema
const tema = { get: () => localStorage.getItem("kuroko.tema") || (matchMedia("(prefers-color-scheme: light)").matches ? "claro" : "escuro") };
function aplicarTema(t) { document.documentElement.dataset.tema = t; localStorage.setItem("kuroko.tema", t); }
aplicarTema(tema.get());
const botaoTema = () => `<button class="btn ico fant" id="bTema" title="Tema claro/escuro">${tema.get() === "escuro" ? "☀" : "☾"}</button>`;
function ligarTema() { $("#bTema")?.addEventListener("click", () => { aplicarTema(tema.get() === "escuro" ? "claro" : "escuro"); rota(); }); }

function topo(migalha, direita = "") {
  return `<header class="topo"><a class="logo" href="#/"><img src="/static/icone.png" alt="">Kuroko</a>
    <nav class="migalha">${migalha}</nav><div class="espaco"></div>${direita}${botaoTema()}</header>`;
}
const quando = (t) => (t ? new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");

// ---------------------------------------------------------------- roteamento
let limpar = () => {};
let rotaN = 0;   // só a última navegação desenha (uma tela lenta não sobrescreve a atual)
class Obsoleta extends Error {}
const vigente = (n) => { if (n !== rotaN) throw new Obsoleta(); };
async function rota() {
  limpar(); limpar = () => {};
  const n = ++rotaN;
  const h = location.hash.replace(/^#\/?/, "").split("?")[0].split("/").map(decodeURIComponent);
  try {
    if (h[0] === "obra" && h[2] === "cap" && h[4] === "exportar") return await telaExportar(h[1], h[3], n);
    if (h[0] === "obra" && h[2] === "cap") return await telaEditor(h[1], h[3], n);
    if (h[0] === "obra") return await telaObra(h[1], n);
    return await telaInicio(n);
  } catch (e) {
    if (e instanceof Obsoleta || n !== rotaN) return; $("#app").innerHTML = topo("") + `<div class="pagina"><div class="miolo"><div class="cartao vazio">${esc(e.message)}<br><br><a href="#/">Voltar ao início</a></div></div></div>`; ligarTema(); }
}
addEventListener("hashchange", rota);

// ================================================================ INÍCIO
async function telaInicio(n) {
  const [sis, obras] = await Promise.all([api("/api/sistema"), api("/api/obras")]);
  vigente(n);
  if (location.hash.includes("conectado=openrouter")) { aviso("OpenRouter conectado"); history.replaceState(null, "", "#/"); }
  const provs = sis.provedores.map((p) => `
    <div class="prov">
      <input type="radio" name="prov" value="${p.id}" ${sis.provedor_padrao === p.id ? "checked" : ""} title="Usar por padrão">
      <div style="flex:1;min-width:0">
        <div class="linha"><span class="nome">${esc(p.nome)}</span>${p.experimental ? '<span class="tag av">experimental</span>' : ""}
          <span class="espaco"></span><span class="ponto ${p.pronto ? "ok" : ""}" title="${p.pronto ? "Pronto" : "Não configurado"}"></span></div>
        <div class="mu peq">${esc(p.detalhe)}</div>
        ${p.nota ? `<div class="mu peq" style="margin-top:2px">${esc(p.nota)}</div>` : ""}
        <div class="acoes">${acoesProv(p)}</div>
      </div>
    </div>`).join("");
  const linhas = obras.map((o) => `<tr class="clic" data-id="${esc(o.id)}"><td><b>${esc(o.nome)}</b></td>
      <td class="mu">${LANGS[o.lang] || o.lang} → ${LANGS[o.to] || o.to}</td><td>${o.capitulos}</td><td class="mu">${quando(o.alterado)}</td></tr>`).join("");
  $("#app").innerHTML = topo("<b>Início</b>") + `<div class="pagina"><div class="miolo"><div class="grade">
    <div class="cartao">
      <div class="cab"><h2>Obras</h2><span class="espaco"></span><button class="btn pri" id="bNova">Nova obra</button></div>
      ${obras.length ? `<table class="lista"><thead><tr><th>Obra</th><th>Idiomas</th><th>Capítulos</th><th>Alterada</th></tr></thead><tbody>${linhas}</tbody></table>`
        : `<div class="vazio">Nenhuma obra ainda.<br>Crie uma e envie as páginas de um capítulo (imagens, .cbz ou .zip).</div>`}
    </div>
    <div>
      <div class="cartao"><h2>Inteligência artificial</h2><div class="mu peq" style="margin-bottom:6px">Escolha quem traduz. As contas de assinatura usam o programa oficial de cada empresa, já logado no seu computador.</div>${provs}</div>
      <div class="cartao"><h2>Esta máquina</h2>
        <div class="linha"><span class="ponto ${sis.gpu ? "ok" : ""}"></span><span>${sis.gpu ? "Aceleração de GPU disponível" : "Só CPU (funciona, mais devagar)"}</span></div>
        <div class="mu peq" style="margin-top:6px">${sis.aceleradores.map((a) => esc(a.nome)).join(" · ")}</div>
        <div class="mu peq" style="margin-top:8px">Biblioteca: <span class="mono">${esc(sis.biblioteca)}</span></div>
      </div>
    </div></div></div></div>`;
  ligarTema();
  $$("tr.clic").forEach((tr) => tr.addEventListener("click", () => (location.hash = `#/obra/${enc(tr.dataset.id)}`)));
  $("#bNova").addEventListener("click", novaObra);
  $$('input[name=prov]').forEach((r) => r.addEventListener("change", async () => { await api("/api/config", { method: "POST", body: { provedor: r.value } }); aviso("Provedor padrão salvo"); }));
  $$("[data-acao]").forEach((b) => b.addEventListener("click", () => acaoProv(b.dataset.acao, b.dataset.p)));
}
function acoesProv(p) {
  if (p.id === "openrouter") return p.pronto ? `<button class="btn peq perigo" data-acao="sair" data-p="openrouter">Desconectar</button>` : `<a class="btn peq" href="/api/login/openrouter">Entrar pelo navegador</a>`;
  if (p.id === "gemini" || p.id === "anthropic") return p.pronto ? `<button class="btn peq perigo" data-acao="sair" data-p="${p.id}">Apagar chave</button>` : `<button class="btn peq" data-acao="chave" data-p="${p.id}">Colar chave</button>`;
  if (p.id === "claude-code" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="claude-code">Como conectar</button>`;
  if (p.id === "claude-code") return `<button class="btn peq" data-acao="ajuda" data-p="claude-code">Sobre o uso extra</button>`;
  if (p.id === "antigravity" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="antigravity">Como conectar</button>`;
  if (p.id === "codex" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="codex">Como conectar</button>`;
  if (p.id === "manual") return `<button class="btn peq" data-acao="ajuda" data-p="manual">Como configurar</button>`;
  if (p.id === "local" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="local">Como instalar</button>`;
  return "";
}
const AJUDA = {
  "claude-code": `<h2>Claude pela sua assinatura</h2><p>Instale o Claude Code e entre com a sua conta uma vez:</p><p class="mono">npm install -g @anthropic-ai/claude-code<br>claude   (e use /login)</p>
    <p>O Kuroko chama o <b>programa oficial</b>; ele não lê nem guarda o seu login.</p>
    <p class="mu">Atenção: desde abril de 2026 a Anthropic cobra o uso de ferramentas de terceiros como <b>uso extra</b> do plano Pro/Max. Ative ou limite o uso extra nas configurações da sua conta Claude. Por isso este modo é experimental.</p>`,
  codex: `<h2>ChatGPT pela sua assinatura</h2><p>Instale o Codex CLI e entre com a conta do ChatGPT:</p><p class="mono">npm install -g @openai/codex<br>codex login</p><p>Depois volte aqui e recarregue a página.</p>`,
  antigravity: `<h2>Gemini pela conta Google (Antigravity)</h2><p>Instale o Antigravity CLI e entre com a sua conta Google:</p>
    <p class="mono">Windows (PowerShell): irm https://antigravity.google/cli/install.ps1 | iex<br>macOS/Linux: curl -fsSL https://antigravity.google/cli/install.sh | bash<br>agy login</p>
    <p>O Kuroko chama o <b>programa oficial</b> (permitido pelos termos do Antigravity). Ele nunca usa o seu login fora do programa: isso é proibido e já causou suspensão de contas em outras ferramentas.</p>
    <p class="mu">Nesse modo o Antigravity não recebe imagens; trechos com OCR duvidoso vão com a 2ª leitura do OCR.</p>`,
  manual: `<h2>Claude Code conduzindo o Kuroko</h2><p>Este é o jeito permitido de usar a sua assinatura Claude (Pro/Max): você abre o Claude Code e ele usa as ferramentas do Kuroko.</p>
    <p>1. Registre o Kuroko no Claude Code (uma vez):</p><p class="mono">claude mcp add kuroko -- python -m kuroko.mcp</p>
    <p>2. Traduza o capítulo aqui com esta opção: os textos são lidos e ficam esperando.</p>
    <p>3. No Claude Code, peça: <b>“traduza os blocos pendentes do Kuroko e redesenhe o capítulo”</b>.</p>
    <p class="mu">Depois é só abrir o editor para revisar.</p>`,
  local: `<h2>LLM no seu computador</h2><p>Instale o <b>Ollama</b> (ollama.com) e baixe um modelo, por exemplo:</p><p class="mono">ollama pull qwen3:8b</p><p class="mu">Sem custo e sem internet. Mais lento em notebook sem GPU; veja docs/llm-local.md.</p>`,
};
async function acaoProv(acao, p) {
  if (acao === "ajuda") return modal(AJUDA[p] + `<div class="rodape"><button class="btn" onclick="document.getElementById('modal').hidden=true">Fechar</button></div>`);
  if (acao === "sair") { await api(`/api/chaves/${p}`, { method: "DELETE" }); aviso("Removido"); return rota(); }
  if (acao === "chave") modal(`<h2>Chave ${p === "gemini" ? "do Gemini (AI Studio)" : "da API da Anthropic"}</h2>
      <p class="mu peq">${p === "gemini" ? "Crie grátis em aistudio.google.com/apikey." : "Crie em console.anthropic.com."} Fica guardada no cofre do sistema, nunca no projeto.</p>
      <label class="campo"><span>Chave</span><input type="password" id="kv" autocomplete="off"></label>
      <div class="rodape"><button class="btn" id="kc">Cancelar</button><button class="btn pri" id="ks">Salvar</button></div>`, (j) => {
    $("#kc", j).onclick = fecharModal;
    $("#ks", j).onclick = async () => { try { const r = await api("/api/chaves", { method: "POST", body: { nome: p, valor: $("#kv", j).value } }); fecharModal(); aviso(`Chave salva (${r.onde})`); rota(); } catch (e) { aviso(e.message, true); } };
  });
}
const FORMATOS = { pagina: "Páginas (mangá, HQ)", tira: "Tira contínua (webtoon, manhwa)" };
function opcoesLang(sel, lista) { return lista.map((l) => `<option value="${l}" ${l === sel ? "selected" : ""}>${LANGS[l]}</option>`).join(""); }
function novaObra() {
  modal(`<h2>Nova obra</h2>
    <label class="campo"><span>Nome da obra</span><input type="text" id="oN" placeholder="Ex.: Black Jack ni Yoroshiku"></label>
    <div class="linha"><label class="campo" style="flex:1"><span>Traduzir de</span><select id="oL">${opcoesLang("en", ["en", "ja", "ko", "pt", "es", "fr", "it", "de"])}</select></label>
      <label class="campo" style="flex:1"><span>Para</span><select id="oT">${opcoesLang("pt-br", ["pt-br", "en", "es", "fr", "it", "de"])}</select></label></div>
    <label class="campo"><span>Formato</span><select id="oF"><option value="">Automático (pelo tamanho das imagens)</option><option value="pagina">${FORMATOS.pagina}</option><option value="tira">${FORMATOS.tira}</option></select></label>
    <label class="campo"><span>Ordem de leitura</span><select id="oR"><option value="">Automática (pelo idioma e formato)</option><option value="rtl">Direita → esquerda (mangá)</option><option value="ltr">Esquerda → direita</option></select></label>
    <label class="campo"><span>Crédito / licença (vai no relatório de exportação)</span><input type="text" id="oC" placeholder="Ex.: © Autor — licença de uso"></label>
    <div class="rodape"><button class="btn" id="oX">Cancelar</button><button class="btn pri" id="oS">Criar</button></div>`, (j) => {
    $("#oX", j).onclick = fecharModal;
    $("#oS", j).onclick = async () => {
      try { const r = await api("/api/obras", { method: "POST", body: { nome: $("#oN", j).value, lang: $("#oL", j).value, to: $("#oT", j).value, leitura: $("#oR", j).value, formato: $("#oF", j).value, credito: $("#oC", j).value } });
        fecharModal(); location.hash = `#/obra/${enc(r.id)}`; } catch (e) { aviso(e.message, true); }
    };
  });
}

// ================================================================ OBRA
async function telaObra(id, n) {
  const [o, sis] = await Promise.all([api(`/api/obras/${enc(id)}`), api("/api/sistema")]);
  vigente(n);
  const prontos = sis.provedores.filter((p) => p.pronto);
  const linhas = o.capitulos.map((c) => {
    const [cl, nome] = ETAPA[c.etapa] || ["", c.etapa];
    return `<tr><td><input type="checkbox" class="selc" value="${c.id}" ${c.etapa === "novo" || c.etapa === "pendente" ? "checked" : ""}></td>
      <td><b>Cap. ${esc(c.numero)}</b></td><td>${c.paginas}</td><td>${c.textos || "—"}</td>
      <td>${c.revisar ? `<span class="tag av">${c.revisar}</span>` : '<span class="mu">0</span>'}</td>
      <td>${c.qc_abertos ? `<span class="tag er">${c.qc_abertos}</span>` : '<span class="mu">0</span>'}</td>
      <td><span class="tag ${cl}">${nome}</span></td>
      <td style="text-align:right;white-space:nowrap">${c.textos ? `<a class="btn peq" href="#/obra/${enc(o.id)}/cap/${c.id}">Abrir editor</a> <a class="btn peq fant" href="#/obra/${enc(o.id)}/cap/${c.id}/exportar">Exportar</a>` : ""}
        <button class="btn peq fant ico perigo" data-del="${c.id}" title="Apagar capítulo">✕</button></td></tr>`;
  }).join("");
  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <b>${esc(o.nome)}</b>`) + `<div class="pagina"><div class="miolo"><div class="grade">
    <div>
      <div class="cartao">
        <div class="cab"><h2>Capítulos</h2><span class="mu peq">${LANGS[o.lang] || o.lang} → ${LANGS[o.to] || o.to}</span><span class="espaco"></span>
          <select id="fmtSel" style="width:auto" title="Vale para os capítulos ainda não traduzidos">${Object.entries(FORMATOS).map(([k, v]) => `<option value="${k}" ${k === o.formato ? "selected" : ""}>${v}</option>`).join("")}</select>
          <button class="btn" id="bAdd">Adicionar capítulo</button></div>
        ${o.capitulos.length ? `<table class="lista"><thead><tr><th style="width:26px"><input type="checkbox" id="todos"></th><th>Capítulo</th><th>Págs.</th><th>Textos</th><th>Revisar</th><th>QC</th><th>Etapa</th><th></th></tr></thead><tbody>${linhas}</tbody></table>`
          : `<div class="soltar" id="soltar0">Arraste as páginas aqui (imagens, .cbz ou .zip) ou clique para escolher</div>`}
        ${o.capitulos.length ? `<div class="linha" style="margin-top:14px;justify-content:flex-end">
          <label class="linha mu peq" title="Usa a detecção e o OCR já feitos; só pede à IA o que falta"><input type="checkbox" id="pular"> Reaproveitar OCR</label>
          <select id="provSel" style="width:auto">${sis.provedores.map((p) => `<option value="${p.id}" ${p.id === sis.provedor_padrao ? "selected" : ""} ${p.pronto ? "" : "disabled"}>${esc(p.nome)}${p.pronto ? "" : " (não configurado)"}</option>`).join("")}</select>
          <button class="btn pri" id="bTrad" ${prontos.length ? "" : "disabled"}>Traduzir selecionados</button></div>
          ${prontos.length ? "" : '<div class="mu peq" style="text-align:right;margin-top:6px">Configure uma IA na tela inicial.</div>'}` : ""}
      </div>
      <div class="cartao" id="filaC"><h2>Fila</h2><div id="fila" class="mu">Nada rodando.</div></div>
    </div>
    <div>
      <div class="cartao"><div class="cab"><h2>Glossário da obra</h2><span class="espaco"></span><button class="btn peq" id="gAdd">Adicionar</button></div>
        <div class="mu peq" style="margin-bottom:8px">Nomes e termos fixos. A IA recebe esta lista em todo capítulo.</div>
        <div id="glos"></div><button class="btn peq pri" id="gSalvar" style="margin-top:8px" hidden>Salvar glossário</button></div>
      ${o.credito ? `<div class="cartao"><h2>Crédito</h2><div class="peq">${esc(o.credito)}</div></div>` : ""}
    </div></div></div></div>`;
  ligarTema();
  // glossário
  let glos = o.glossario.map((g) => ({ term: g.term, pt: g.pt || g.translation || "" }));
  const pintaGlos = () => {
    $("#glos").innerHTML = glos.length ? glos.map((g, i) => `<div class="linha" style="margin-bottom:6px"><input type="text" value="${esc(g.term)}" data-i="${i}" data-k="term" placeholder="Original">
      <input type="text" value="${esc(g.pt)}" data-i="${i}" data-k="pt" placeholder="Tradução"><button class="btn ico peq fant perigo" data-rm="${i}" title="Remover">✕</button></div>`).join("") : '<div class="mu peq">Vazio. A IA vai sugerindo termos a cada capítulo.</div>';
    $$("#glos input").forEach((inp) => inp.addEventListener("input", () => { glos[inp.dataset.i][inp.dataset.k] = inp.value; $("#gSalvar").hidden = false; }));
    $$("#glos [data-rm]").forEach((b) => b.addEventListener("click", () => { glos.splice(+b.dataset.rm, 1); $("#gSalvar").hidden = false; pintaGlos(); }));
  };
  pintaGlos();
  $("#gAdd").onclick = () => { glos.push({ term: "", pt: "" }); pintaGlos(); $("#gSalvar").hidden = false; $$("#glos input").at(-2)?.focus(); };
  $("#gSalvar").onclick = async () => { await api(`/api/obras/${enc(id)}/glossario`, { method: "PUT", body: glos }); $("#gSalvar").hidden = true; aviso("Glossário salvo"); };
  // capítulos
  $("#bAdd").onclick = () => adicionarCap(o);
  $("#fmtSel").onchange = async (e) => { try { await api(`/api/obras/${enc(id)}/formato`, { method: "PUT", body: { formato: e.target.value } }); aviso("Formato salvo"); } catch (x) { aviso(x.message, true); } };
  $("#soltar0") && ligarSoltar($("#soltar0"), (fs) => adicionarCap(o, fs));
  $("#todos") && ($("#todos").onchange = (e) => $$(".selc").forEach((c) => (c.checked = e.target.checked)));
  $$("[data-del]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(`Apagar o capítulo ${b.dataset.del.slice(3)} e tudo o que foi traduzido nele?`)) return;
    await api(`/api/obras/${enc(id)}/capitulos/${b.dataset.del}`, { method: "DELETE" }); rota();
  }));
  $("#bTrad") && ($("#bTrad").onclick = async () => {
    const caps = $$(".selc").filter((c) => c.checked).map((c) => c.value);
    try { await api(`/api/obras/${enc(id)}/traduzir`, { method: "POST", body: { capitulos: caps, provedor: $("#provSel").value, pular_extracao: $("#pular").checked } }); aviso("Na fila"); acompanhar(); }
    catch (e) { aviso(e.message, true); }
  });
  // fila
  let ultimo = "";
  const acompanhar = async () => {
    const js = (await api("/api/jobs")).filter((j) => j.obra === o.id).slice(-4).reverse();
    const ativos = js.some((j) => ["rodando", "na fila"].includes(j.estado));
    $("#fila").innerHTML = js.length ? js.map((j) => {
      const pct = j.total ? Math.round((100 * (j.feitos + (j.estado === "rodando" ? 0.5 : 0))) / j.total) : 0;
      const cor = { "concluído": "ok", erro: "er", cancelado: "", rodando: "ac", "na fila": "", interrompido: "av" }[j.estado];
      return `<div style="margin-bottom:14px"><div class="linha"><b>${j.tipo === "redesenhar" ? "Redesenhar" : "Traduzir"} ${j.capitulos.map((c) => "cap. " + c.slice(3)).join(", ")}</b>
        <span class="tag ${cor}">${j.estado}</span><span class="mu peq">${esc(j.provedor)} · ${j.segundos}s</span><span class="espaco"></span>
        ${["rodando", "na fila"].includes(j.estado) ? `<button class="btn peq perigo" data-cancel="${j.id}">Cancelar</button>` : j.estado !== "concluído" ? `<button class="btn peq" data-retomar="${j.id}">Continuar</button>` : ""}</div>
        <div class="barra" style="margin-top:6px"><i style="width:${j.estado === "concluído" ? 100 : pct}%"></i></div>
        <div class="mu peq" style="margin-top:4px">${esc(j.etapa)}</div>
        <details><summary class="mu peq" style="cursor:pointer">Registro</summary><div class="log mono">${esc(j.log.join("\n"))}</div></details></div>`;
    }).join("") : "Nada rodando.";
    $$("[data-cancel]").forEach((b) => (b.onclick = async () => { await api(`/api/jobs/${b.dataset.cancel}/cancelar`, { method: "POST" }); acompanhar(); }));
    $$("[data-retomar]").forEach((b) => (b.onclick = async () => {
      try { await api(`/api/jobs/${b.dataset.retomar}/retomar`, { method: "POST" }); } catch (e) { aviso(e.message, true); }
      clearTimeout(acompanhar.t); acompanhar();
    }));
    const assin = js.map((j) => j.id + j.estado).join();
    if (ultimo && assin !== ultimo && !ativos) { ultimo = assin; return rota(); }
    ultimo = assin;
    if (ativos) acompanhar.t = setTimeout(acompanhar, 1500);
  };
  acompanhar();
  limpar = () => clearTimeout(acompanhar.t);
}
function ligarSoltar(el, cb) {
  const inp = Object.assign(document.createElement("input"), { type: "file", multiple: true, accept: "image/*,.cbz,.zip" });
  el.onclick = () => inp.click(); inp.onchange = () => cb([...inp.files]);
  el.ondragover = (e) => { e.preventDefault(); el.classList.add("sobre"); };
  el.ondragleave = () => el.classList.remove("sobre");
  el.ondrop = (e) => { e.preventDefault(); el.classList.remove("sobre"); cb([...e.dataTransfer.files]); };
}
function adicionarCap(o, arquivos = []) {
  const prox = Math.max(0, ...o.capitulos.map((c) => Math.floor(parseFloat(c.numero)))) + 1;
  modal(`<h2>Adicionar capítulo</h2>
    <label class="campo"><span>Número do capítulo</span><input type="text" id="cN" value="${prox}" style="width:120px"></label>
    <div class="soltar" id="cS">Arraste as páginas aqui ou clique para escolher<br><span class="peq">Imagens (PNG, JPG, WebP), .cbz ou .zip. A ordem segue o nome dos arquivos.</span></div>
    <div id="cL" class="mu peq" style="margin-top:8px"></div>
    <div class="rodape"><button class="btn" id="cX">Cancelar</button><button class="btn pri" id="cE">Enviar</button></div>`, (j) => {
    const lista = () => ($("#cL", j).textContent = arquivos.length ? `${arquivos.length} arquivo(s): ${arquivos.slice(0, 4).map((f) => f.name).join(", ")}${arquivos.length > 4 ? "…" : ""}` : "");
    ligarSoltar($("#cS", j), (fs) => { arquivos = fs; lista(); }); lista();
    $("#cX", j).onclick = fecharModal;
    $("#cE", j).onclick = async () => {
      if (!arquivos.length) return aviso("Escolha as páginas", true);
      const fd = new FormData(); fd.append("numero", $("#cN", j).value); arquivos.forEach((f) => fd.append("arquivos", f));
      $("#cE", j).disabled = true; $("#cE", j).textContent = "Enviando…";
      try { const r = await api(`/api/obras/${enc(o.id)}/capitulos`, { method: "POST", body: fd }); fecharModal(); aviso(`${r.paginas} imagens recebidas${r.adivinhou ? `. Formato: ${FORMATOS[r.formato]}` : ""}`); rota(); }
      catch (e) { aviso(e.message, true); $("#cE", j).disabled = false; $("#cE", j).textContent = "Enviar"; }
    };
  });
}

// ================================================================ EDITOR
const MODOS = [["trad", "Tradução"], ["rev", "Revisão"], ["let", "Letreiramento"], ["qc", "QC"]];
async function telaEditor(obra, cap, n) {
  const base = `/api/obras/${enc(obra)}/cap/${cap}`;
  const [dados, fontes] = await Promise.all([api(base), api("/api/fontes")]);
  vigente(n);
  const st = { d: dados, pag: 0, sel: null, modo: localStorage.getItem("kuroko.modo") || "trad", vista: "trad", filtro: "todos", zoom: dados.formato === "tira" ? "largura" : "ajustar",
    sujo: false, salvando: false, segurando: false, job: null, qcSel: null };
  const pq = () => st.d.paginas[st.pag];
  const itemSel = () => pq()?.itens.find((i) => i.id === st.sel);
  const h = new URLSearchParams(location.hash.split("?")[1] || "");
  if (h.get("p")) st.pag = Math.max(0, st.d.paginas.findIndex((p) => p.id === h.get("p")));

  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <a href="#/obra/${enc(obra)}">${esc(st.d.nome)}</a> / <b>Cap. ${esc(st.d.numero)}</b>`,
    `<div class="seg" id="modos">${MODOS.map(([k, n], i) => `<button data-m="${k}" title="${n} (${i + 1})">${n}</button>`).join("")}</div>
     <button class="btn" id="bRender" title="Redesenhar a página com as edições (R)">Redesenhar</button>
     <a class="btn pri" href="#/obra/${enc(obra)}/cap/${cap}/exportar">Exportar</a>
     <button class="btn ico fant" id="bAjuda" title="Atalhos (?)">?</button>`) + `
    <div class="editor" id="ed">
      <aside class="lateral">
        <div class="filtros"><div class="seg" id="filtro" style="width:100%">
          <button data-f="todos" title="Todos os textos da página">Todos</button><button data-f="revisar" title="Só os que precisam de atenção">Atenção</button><button data-f="sfx" title="Só onomatopeias">SFX</button></div></div>
        <div class="roteiro" id="roteiro"></div>
        <div class="paginas-min" id="miniaturas"></div>
      </aside>
      <section class="centro" id="centro">
        <div class="ferramentas">
          <div class="seg" id="vista"><button data-v="orig" title="Página original">Original</button><button data-v="trad" title="Página traduzida (segure Espaço para ver o original)">Tradução</button><button data-v="lado" title="Lado a lado">Lado a lado</button>${st.d.formato === "tira" ? '<button data-v="cel" title="Episódio inteiro na largura de um celular (C)">Celular</button>' : ""}</div>
          <div class="seg" id="zoom"><button data-z="ajustar" title="Ajustar à tela">Ajustar</button><button data-z="largura" title="Ajustar à largura">Largura</button><button data-z="100" title="Tamanho real">100%</button></div>
          <button class="btn ico fant" id="bCaixas" title="Mostrar/ocultar caixas (B)">▢</button>
        </div>
        <div class="palco" id="palco"></div>
      </section>
      <aside class="direita" id="painel"></aside>
    </div>
    <footer class="status" id="status"></footer>`;
  ligarTema();

  const pintaModos = () => { $$("#modos button").forEach((b) => b.classList.toggle("on", b.dataset.m === st.modo)); $("#ed").classList.toggle("modo-qc", st.modo === "qc"); };
  const pintaSegs = () => {
    $$("#vista button").forEach((b) => b.classList.toggle("on", b.dataset.v === st.vista));
    $$("#zoom button").forEach((b) => b.classList.toggle("on", b.dataset.z === st.zoom));
    $$("#filtro button").forEach((b) => b.classList.toggle("on", b.dataset.f === st.filtro));
  };
  const precisa = (i) => i.acao === "pendente" || i.revisar || i.coube === false || (i.lint && i.lint.length) || (i.confianca != null && i.confianca < 0.6);
  const visiveis = () => pq().itens.filter((i) => st.filtro === "todos" || (st.filtro === "revisar" ? precisa(i) && !["revisado", "aprovado"].includes(i.estado) : i.sfx || i.tipo === "text_free"));
  const textoAtual = (i) => i.editado.translation ?? i.traducao;

  function pintaRoteiro() {
    const its = visiveis();
    $("#roteiro").innerHTML = its.length ? its.map((i) => {
      const t = textoAtual(i), mant = (i.editado.action ?? i.acao) === "keep";
      const tags = [];
      if (i.acao === "pendente") tags.push('<span class="tag er">sem tradução</span>');
      if (i.coube === false) tags.push('<span class="tag er">não coube</span>');
      if (i.revisar && !["revisado", "aprovado"].includes(i.estado)) tags.push('<span class="tag av">conferir</span>');
      if (i.sfx) tags.push('<span class="tag">SFX</span>');
      if (mant) tags.push('<span class="tag">mantido</span>');
      if (i.estado === "revisado" || i.estado === "aprovado") tags.push(`<span class="tag ok">${ESTADOS[i.estado]}</span>`);
      if (i.comentarios.length) tags.push(`<span class="tag ac">💬 ${i.comentarios.length}</span>`);
      return `<div class="fala ${i.id === st.sel ? "sel" : ""}" data-id="${i.id}"><span class="n">${i.id}</span><div style="min-width:0">
        <div class="o">${esc(i.ocr)}</div><div class="t ${t || mant ? "" : "vaz"}">${mant ? '<span class="mu">(mantém o original)</span>' : esc(t) || "sem tradução"}</div>
        ${tags.length ? `<div class="tags">${tags.join("")}</div>` : ""}</div></div>`;
    }).join("") : `<div class="vazio-painel">Nada ${st.filtro === "todos" ? "nesta página" : "com esse filtro"}.</div>`;
    $$("#roteiro .fala").forEach((f) => f.addEventListener("click", () => selecionar(+f.dataset.id)));
    $("#roteiro .sel")?.scrollIntoView({ block: "nearest" });
  }
  function pintaMiniaturas() {
    $("#miniaturas").innerHTML = st.d.paginas.map((p, k) => {
      const pend = p.itens.some((i) => precisa(i) && !["revisado", "aprovado"].includes(i.estado));
      return `<button class="${k === st.pag ? "on" : ""}" data-k="${k}" title="Página ${p.id}" style="background-image:url(${base}/img/input/${p.id}.png)">
        ${p.aprovada ? '<i class="ponto ok"></i>' : pend ? '<i class="ponto av"></i>' : ""}<span>${p.id}</span></button>`;
    }).join("");
    $$("#miniaturas button").forEach((b) => b.addEventListener("click", () => irPagina(+b.dataset.k)));
    $("#miniaturas .on")?.scrollIntoView({ inline: "nearest", block: "nearest" });
  }
  function folha(p, tipo, rotulo) {
    const src = tipo === "output" && p.traduzida ? `${base}/img/output/${p.id}.png?v=${p.v}` : `${base}/img/input/${p.id}.png`;
    const caixas = p.itens.map((i) => {
      const [x0, y0, x1, y1] = i.balao || i.box;
      const cls = i.acao === "pendente" ? "pend" : precisa(i) && !["revisado", "aprovado"].includes(i.estado) ? "rev" : "";
      return `<div class="caixa ${cls} ${i.id === st.sel ? "sel" : ""}" data-id="${i.id}" title="${esc(i.ocr)}"
        style="left:${(100 * x0) / p.w}%;top:${(100 * y0) / p.h}%;width:${(100 * (x1 - x0)) / p.w}%;height:${(100 * (y1 - y0)) / p.h}%"><span class="num">${i.id}</span></div>`;
    }).join("");
    const pinos = st.d.qc.filter((q) => q.page === p.id).map((q) => `<div class="pino ${q.estado}" data-q="${q.id}" style="left:${q.x}%;top:${q.y}%" title="${esc(q.texto)}"><b><span>${q.id}</span></b></div>`).join("");
    return `<div class="folha" data-tipo="${tipo}">${rotulo ? `<span class="rot">${rotulo}</span>` : ""}<img src="${src}" alt="" draggable="false">${caixas}${pinos}</div>`;
  }
  function pintaCelular(palco) {      // imagens carregam só quando chegam perto da tela
    const topo = palco.dataset.cel === "1" ? palco.scrollTop : null;
    palco.dataset.cel = "1";
    palco.innerHTML = `<div class="celular">${st.d.paginas.map((p, k) => `<img loading="lazy" data-k="${k}" style="aspect-ratio:${p.w}/${p.h}" alt="Bloco ${p.id}" title="Clique para editar este bloco"
      src="${base}/img/${p.traduzida && !st.segurando ? `output/${p.id}.png?v=${p.v}` : `input/${p.id}.png`}">`).join("")}</div>`;
    $$("#palco .celular img").forEach((im) => (im.onclick = () => { st.vista = "trad"; pintaSegs(); irPagina(+im.dataset.k, true); }));
    if (topo !== null) palco.scrollTop = topo; else $(`#palco .celular img[data-k="${st.pag}"]`)?.scrollIntoView({ block: "start" });
  }
  function pintaPalco() {
    const p = pq(); const palco = $("#palco");
    palco.classList.toggle("cel", st.vista === "cel");
    if (st.vista === "cel") { palco.classList.remove("lado"); return pintaCelular(palco); }
    delete palco.dataset.cel;
    const vista = st.segurando ? "orig" : st.vista;
    palco.classList.toggle("lado", vista === "lado");
    palco.innerHTML = vista === "lado" ? folha(p, "input", "Original") + folha(p, "output", p.traduzida ? "Tradução" : "Tradução (ainda não gerada)")
      : folha(p, vista === "orig" || !p.traduzida ? "input" : "output", vista === "trad" && !p.traduzida ? "Página ainda não traduzida: mostrando o original" : "");
    dimensionar();
    $$("#palco .caixa").forEach((c) => c.addEventListener("click", (e) => { if (st.modo === "qc") return; e.stopPropagation(); selecionar(+c.dataset.id); }));
    $$("#palco .pino").forEach((c) => c.addEventListener("click", (e) => { e.stopPropagation(); st.qcSel = +c.dataset.q; pintaPainel(); }));
    $$("#palco .folha").forEach((f) => f.addEventListener("click", (e) => {
      if (st.modo !== "qc") return;
      const r = f.getBoundingClientRect();
      novoQC(((e.clientX - r.left) / r.width) * 100, ((e.clientY - r.top) / r.height) * 100);
    }));
  }
  function dimensionar() {
    const p = pq(), palco = $("#palco"), n = st.vista === "lado" && !st.segurando ? 2 : 1;
    const W = palco.clientWidth - 48 - (n - 1) * 16, H = palco.clientHeight - 100;
    const esc_ = st.zoom === "100" ? 1 : st.zoom === "largura" ? Math.min(1, W / n / p.w) : Math.min(W / n / p.w, H / p.h);
    $$("#palco .folha").forEach((f) => { f.style.width = `${p.w * esc_}px`; f.style.height = `${p.h * esc_}px`; });
  }
  const ro = new ResizeObserver(dimensionar); ro.observe($("#centro"));

  // ---------------- painel direito por modo
  function contexto(i) {
    const its = pq().itens, k = its.indexOf(i);
    const lin = (x) => (x ? `<div class="contexto"><b>${x.id}</b> ${esc(textoAtual(x) || x.ocr)}</div>` : "");
    return lin(its[k - 1]) + `<div class="contexto" style="border-color:var(--ac);color:var(--tx)"><b>${i.id}</b> (este)</div>` + lin(its[k + 1]);
  }
  function glosDe(i) {
    const o = (i.ocr || "").toLowerCase();
    return st.d.glossario.filter((g) => g.term && o.includes(g.term.toLowerCase()));
  }
  function pintaPainel() {
    const el = $("#painel"), i = itemSel(), p = pq();
    if (st.modo === "qc") return painelQC(el, p);
    if (!i) { el.innerHTML = `<div class="vazio-painel">Selecione um balão na página ou na lista.<br><br><span class="peq">${st.modo === "trad" ? "Dica: J e K passam de um texto para outro." : ""}</span></div>`; return; }
    const acao = i.editado.action ?? i.acao;
    const cab = `<div class="linha" style="margin-bottom:10px"><b>Texto ${i.id}</b><span class="tag">${i.tipo === "text_bubble" ? "balão" : i.tipo === "text_free" ? "fora do balão" : i.tipo}</span>
      ${i.sfx ? '<span class="tag">SFX</span>' : ""}<span class="espaco"></span><span class="tag ${i.estado === "aprovado" || i.estado === "revisado" ? "ok" : ""}">${ESTADOS[i.estado] || i.estado}</span></div>`;
    if (st.modo === "trad") {
      const gl = glosDe(i);
      el.innerHTML = cab + `
        <label class="campo"><span>Original (corrija se o OCR errou)</span><textarea id="fOcr" rows="2">${esc(i.editado.ocr_fixed ?? i.ocr)}</textarea></label>
        <label class="campo"><span>Tradução</span><textarea id="fTrad" rows="4" ${acao === "keep" ? "disabled" : ""}>${esc(textoAtual(i))}</textarea></label>
        <label class="campo"><span>Versão curta (usada se a completa não couber)</span><input type="text" id="fCurta" value="${esc(i.editado.short ?? i.curta)}" ${acao === "keep" ? "disabled" : ""}></label>
        <label class="linha peq" style="margin-bottom:12px"><input type="checkbox" id="fManter" ${acao === "keep" ? "checked" : ""}> Manter o original (logo, assinatura, texto que não se traduz)</label>
        <div class="linha" style="margin-bottom:14px"><button class="btn pri" id="fOk" title="Confirmar e ir para o próximo (Ctrl+Enter)">Confirmar</button><span class="mu peq" id="fEstado"></span></div>
        ${gl.length ? `<h3>Glossário</h3>${gl.map((g) => `<div class="peq"><b>${esc(g.term)}</b> → ${esc(g.pt || g.translation || "")}</div>`).join("")}` : ""}
        <h3>Contexto</h3>${contexto(i)}
        ${i.nota_ia ? `<h3>Nota da IA</h3><div class="peq mu">${esc(i.nota_ia)}</div>` : ""}
        <h3>Nota interna</h3><textarea id="fNota" rows="2" placeholder="Visível só para a equipe">${esc(i.nota)}</textarea>`;
      const salvarCampos = () => salvar(i, {
        ...(($("#fOcr").value !== i.ocr || i.editado.ocr_fixed != null) && { ocr_fixed: $("#fOcr").value }),
        ...(!$("#fManter").checked && ($("#fTrad").value !== i.traducao || i.editado.translation != null) && { translation: $("#fTrad").value }),
        ...(!$("#fManter").checked && ($("#fCurta").value !== i.curta || i.editado.short != null) && { short: $("#fCurta").value }),
        ...(($("#fManter").checked ? "keep" : "translate") !== i.acao || i.editado.action != null ? { action: $("#fManter").checked ? "keep" : "translate" } : {}),
        ...($("#fNota").value !== i.nota && { nota: $("#fNota").value }),
      });
      ["#fOcr", "#fTrad", "#fCurta", "#fNota"].forEach((s) => $(s).addEventListener("input", () => { st.sujo = true; pintaStatus(); clearTimeout(st.auto); st.auto = setTimeout(salvarCampos, 900); }));
      $("#fManter").onchange = () => { salvarCampos(); };
      $("#fOk").onclick = async () => { await salvarCampos(); await salvar(i, { estado: i.estado === "rascunho" || i.estado === "traduzido" ? "traduzido" : i.estado }); proximo(1, true); };
      st.salvarAgora = salvarCampos;
    } else if (st.modo === "rev") {
      const ia = i.traducao, atual = textoAtual(i);
      const motivos = [];
      if (i.acao === "pendente") motivos.push("a IA ainda não traduziu este texto");
      if (i.confianca != null && i.confianca < 0.6) motivos.push(`confiança baixa da IA (${Math.round(i.confianca * 100)}%)`);
      if (i.coube === false) motivos.push("o texto não coube no balão");
      (i.lint || []).forEach((l) => motivos.push(l));
      el.innerHTML = cab + `
        <div class="bloco"><div class="mu peq">Original</div><div class="orig">${esc(i.ocr)}</div></div>
        <div class="bloco"><div class="mu peq">Tradução ${i.editado.translation != null ? "(editada)" : "(IA)"}</div><div>${esc(atual) || '<span class="mu">—</span>'}</div>
          ${i.editado.translation != null && ia && ia !== atual ? `<div class="diff peq" style="margin-top:6px"><span class="mu">IA:</span> <del>${esc(ia)}</del><br><span class="mu">Agora:</span> <ins>${esc(atual)}</ins></div>` : ""}</div>
        ${motivos.length ? `<h3>Por que conferir</h3>${motivos.map((m) => `<div class="peq" style="margin-bottom:3px">• ${esc(m)}</div>`).join("")}` : '<div class="mu peq">Nenhum problema detectado automaticamente.</div>'}
        <div class="linha" style="margin:14px 0"><button class="btn" id="rEd" title="Editar no modo Tradução (1)">Editar</button>
          <button class="btn" id="rRev">Marcar revisado</button><button class="btn pri" id="rApr" title="Aprovar e ir para o próximo (Ctrl+Enter)">Aprovar</button></div>
        <h3>Comentários</h3><div>${i.comentarios.map((c) => `<div class="coment"><div class="quem">${esc(c.autor)} · ${esc(c.quando)}</div>${esc(c.texto)}</div>`).join("") || '<div class="mu peq">Nenhum.</div>'}</div>
        <textarea id="rCom" rows="2" placeholder="Escreva um comentário (use @nome para chamar alguém)" style="margin-top:8px"></textarea>
        <button class="btn peq" id="rComOk" style="margin-top:6px">Comentar</button>
        <h3>Histórico</h3>${st.d.historico.filter((x) => x.chave === `${p.id}#${i.id}`).slice(-6).reverse().map((x) => `<div class="peq mu" style="margin-bottom:4px">${esc(x.quando.slice(5, 16))} · ${esc(x.campo)}: ${esc(String(x.depois ?? "").slice(0, 60))}</div>`).join("") || '<div class="mu peq">Sem mudanças.</div>'}`;
      $("#rEd").onclick = () => trocarModo("trad");
      $("#rRev").onclick = () => salvar(i, { estado: "revisado" });
      $("#rApr").onclick = async () => { await salvar(i, { estado: "aprovado" }); proximo(1); };
      $("#rComOk").onclick = async () => { const t = $("#rCom").value.trim(); if (t) { await salvar(i, { comentario: t }); } };
      st.salvarAgora = null;
    } else if (st.modo === "let") {
      el.innerHTML = cab + `
        <div class="bloco"><div>${esc(textoAtual(i)) || '<span class="mu">sem tradução</span>'}</div></div>
        <label class="campo"><span>Fonte</span><select id="lF"><option value="">Automática (detectada na página)</option>${fontes.map((f) => `<option ${i.editado.font === f ? "selected" : ""}>${f}</option>`).join("")}</select></label>
        <div class="peq mu" style="margin-bottom:12px">Em uso: ${esc(i.fonte || "—")}${i.tamanho ? ` · ${i.tamanho}px` : ""}</div>
        <div class="linha" style="margin-bottom:6px">${i.coube === false ? '<span class="tag er">Não coube: encurte o texto ou use a versão curta</span>' : i.coube ? '<span class="tag ok">Coube no balão</span>' : '<span class="tag">Ainda não diagramado</span>'}</div>
        ${i.usado && i.usado !== textoAtual(i) ? `<div class="peq mu">Na página foi usada a versão: “${esc(i.usado)}”</div>` : ""}
        <label class="campo" style="margin-top:12px"><span>Versão curta</span><input type="text" id="lC" value="${esc(i.editado.short ?? i.curta)}"></label>
        <button class="btn pri" id="lR" title="Redesenhar esta página (R)">Redesenhar a página</button>
        <h3>Avisos da página</h3>${p.qa.length ? p.qa.map((q) => `<div class="peq" style="margin-bottom:3px">• ${esc(q)}</div>`).join("") : '<div class="mu peq">Nenhum.</div>'}`;
      $("#lF").onchange = () => salvar(i, { font: $("#lF").value || null });
      $("#lC").onchange = () => salvar(i, { short: $("#lC").value });
      $("#lR").onclick = redesenhar;
      st.salvarAgora = null;
    }
  }
  function painelQC(el, p) {
    const qs = st.d.qc.filter((q) => q.page === p.id);
    const sel = st.d.qc.find((q) => q.id === st.qcSel && q.page === p.id);
    const COR = { aberto: "er", corrigido: "av", verificado: "ok" };
    el.innerHTML = `<div class="linha" style="margin-bottom:6px"><b>Controle de qualidade</b><span class="espaco"></span><span class="mu peq">Página ${p.id}</span></div>
      <div class="mu peq" style="margin-bottom:12px">Clique na página para apontar um problema no lugar exato.</div>
      ${sel ? `<div class="bloco"><div class="linha"><b>#${sel.id}</b><span class="tag ${COR[sel.estado]}">${sel.estado}</span><span class="espaco"></span><button class="btn ico peq fant perigo" id="qDel" title="Apagar">✕</button></div>
        <label class="campo" style="margin-top:8px"><span>Problema</span><textarea id="qT" rows="2">${esc(sel.texto)}</textarea></label>
        <div class="linha"><select id="qC">${["texto", "tradução", "letreiramento", "limpeza", "arte"].map((c) => `<option ${c === sel.categoria ? "selected" : ""}>${c}</option>`).join("")}</select>
          <select id="qG">${["baixa", "media", "alta"].map((c) => `<option value="${c}" ${c === sel.gravidade ? "selected" : ""}>${c === "media" ? "média" : c}</option>`).join("")}</select></div>
        <div class="linha" style="margin-top:10px">${sel.estado === "aberto" ? '<button class="btn" data-qe="corrigido">Marcar corrigido</button>' : ""}
          ${sel.estado === "corrigido" ? '<button class="btn pri" data-qe="verificado">Verificar</button><button class="btn" data-qe="aberto">Reabrir</button>' : ""}
          ${sel.estado === "verificado" ? '<button class="btn" data-qe="aberto">Reabrir</button>' : ""}</div></div>` : ""}
      <h3>Apontamentos (${qs.length})</h3>
      ${qs.map((q) => `<div class="fala ${q.id === st.qcSel ? "sel" : ""}" data-q="${q.id}" style="grid-template-columns:28px 1fr;border-radius:6px"><span class="n">#${q.id}</span>
        <div><div>${esc(q.texto) || '<span class="mu">sem descrição</span>'}</div><div class="tags"><span class="tag ${COR[q.estado]}">${q.estado}</span><span class="tag">${esc(q.categoria)}</span><span class="tag">${q.gravidade === "media" ? "média" : esc(q.gravidade)}</span></div></div></div>`).join("") || '<div class="mu peq">Nenhum nesta página.</div>'}
      <div style="margin-top:16px;border-top:1px solid var(--bd);padding-top:12px">
        <button class="btn ${p.aprovada ? "" : "pri"}" id="qApr">${p.aprovada ? "Desfazer aprovação" : "Aprovar página"}</button></div>`;
    $$("#painel [data-q]").forEach((f) => (f.onclick = () => { st.qcSel = +f.dataset.q; pintaPainel(); }));
    $$("#painel [data-qe]").forEach((b) => (b.onclick = () => atualizarQC(sel.id, { estado: b.dataset.qe })));
    if (sel) {
      $("#qT").onchange = () => atualizarQC(sel.id, { texto: $("#qT").value });
      $("#qC").onchange = () => atualizarQC(sel.id, { categoria: $("#qC").value });
      $("#qG").onchange = () => atualizarQC(sel.id, { gravidade: $("#qG").value });
      $("#qDel").onclick = async () => { await api(`${base}/qc/${sel.id}`, { method: "DELETE" }); st.d.qc = st.d.qc.filter((q) => q.id !== sel.id); st.qcSel = null; pintaPalco(); pintaPainel(); };
    }
    $("#qApr").onclick = async () => { await api(`${base}/paginas/${p.id}/aprovar`, { method: "POST", body: { aprovada: !p.aprovada } }); p.aprovada = !p.aprovada; pintaPainel(); pintaMiniaturas(); pintaStatus(); };
    st.salvarAgora = null;
  }
  async function novoQC(x, y) {
    const q = await api(`${base}/qc`, { method: "POST", body: { page: pq().id, x, y } });
    st.d.qc.push(q); st.qcSel = q.id; pintaPalco(); pintaPainel(); setTimeout(() => $("#qT")?.focus(), 20);
  }
  async function atualizarQC(id, m) {
    const q = await api(`${base}/qc/${id}`, { method: "PUT", body: m });
    Object.assign(st.d.qc.find((x) => x.id === id), q); pintaPalco(); pintaPainel(); pintaStatus();
  }

  // ---------------- salvar e navegar
  async function salvar(i, mud) {
    if (!Object.keys(mud).length) { st.sujo = false; pintaStatus(); return; }
    clearTimeout(st.auto); st.salvando = true; pintaStatus();
    try {
      const pag = pq();
      const ed = await api(`${base}/itens/${pag.id}/${i.id}`, { method: "PUT", body: mud });
      pag.aprovada = ed.pagina_aprovada;      // editar o texto ou a fonte desfaz a aprovação
      i.editado = Object.fromEntries(["translation", "short", "action", "ocr_fixed", "font"].filter((c) => c in ed).map((c) => [c, ed[c]]));
      i.estado = ed.estado || i.estado; i.nota = ed.nota ?? i.nota; i.comentarios = ed.comentarios || [];
      for (const [c, v] of Object.entries(mud)) if (c !== "comentario" && c !== "estado" && c !== "nota") st.d.historico.push({ quando: new Date().toISOString().replace("T", " "), chave: `${pq().id}#${i.id}`, campo: c, depois: v });
      st.sujo = false; st.pendRender = st.pendRender || ["translation", "short", "action", "font"].some((c) => c in mud);
    } catch (e) { aviso(e.message, true); }
    st.salvando = false; pintaRoteiro(); pintaStatus(); pintaMiniaturas();
    if ("comentario" in mud || "estado" in mud || st.modo !== "trad") pintaPainel();
    $$("#palco .caixa").forEach((c) => { const it = pq().itens.find((x) => x.id === +c.dataset.id); c.classList.toggle("rev", precisa(it) && !["revisado", "aprovado"].includes(it.estado)); });
  }
  async function selecionar(id, foco = false) {
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    st.sel = id; pintaRoteiro(); pintaPainel();
    $$("#palco .caixa").forEach((c) => c.classList.toggle("sel", +c.dataset.id === id));
    const c = $(`#palco .caixa[data-id="${id}"]`); c && c.scrollIntoView({ block: "nearest", inline: "nearest" });
    flutuante();
    if (foco && st.modo === "trad") setTimeout(() => $("#fTrad:not([disabled])")?.focus(), 10);
  }
  function flutuante() {
    $("#flut")?.remove();
    const c = $(`#palco .caixa[data-id="${st.sel}"]`); if (!c || st.modo === "qc") return;
    const r = c.getBoundingClientRect(), cr = $("#centro").getBoundingClientRect();
    const f = document.createElement("div"); f.className = "flutuante"; f.id = "flut";
    f.innerHTML = `<button class="btn peq fant" data-fa="ed" title="Editar tradução">Editar</button><button class="btn peq fant" data-fa="ok" title="Marcar revisado">Revisado</button><button class="btn peq fant" data-fa="orig" title="Ver o original (segure Espaço)">Original</button>`;
    f.style.left = `${Math.max(8, r.left - cr.left)}px`; f.style.top = `${Math.max(48, r.bottom - cr.top + 6)}px`;
    $("#centro").appendChild(f);
    f.onclick = (e) => {
      const a = e.target.dataset.fa, i = itemSel(); if (!a || !i) return;
      if (a === "ed") { trocarModo("trad"); }
      if (a === "ok") salvar(i, { estado: "revisado" });
      if (a === "orig") { st.vista = "orig"; pintaSegs(); pintaPalco(); flutuante(); }
    };
  }
  $("#palco").addEventListener("scroll", () => $("#flut")?.remove());
  function proximo(d, foco = false) {
    const its = visiveis(); if (!its.length) return;
    const k = its.findIndex((i) => i.id === st.sel);
    const n = k + d;
    if (n >= its.length && st.pag < st.d.paginas.length - 1) return irPagina(st.pag + 1, true, false, foco);
    if (n < 0 && st.pag > 0) return irPagina(st.pag - 1, false, true, foco);
    selecionar(its[Math.max(0, Math.min(its.length - 1, n))].id, foco);
  }
  async function irPagina(k, primeiro = false, ultimo = false, foco = false) {
    if (k < 0 || k >= st.d.paginas.length) return;
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    st.pag = k; st.sel = null; st.qcSel = null; $("#flut")?.remove();
    history.replaceState(null, "", `#/obra/${enc(obra)}/cap/${cap}?p=${pq().id}`);
    pintaRoteiro(); pintaMiniaturas(); pintaPalco(); pintaPainel(); pintaStatus();
    const its = visiveis(); if (its.length && (primeiro || ultimo)) selecionar((ultimo ? its.at(-1) : its[0]).id, foco);
  }
  function trocarModo(m) { st.modo = m; localStorage.setItem("kuroko.modo", m); pintaModos(); pintaPainel(); flutuante(); pintaStatus(); }

  // ---------------- redesenhar (fila do servidor)
  async function redesenhar() {
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    try { st.job = await api(`${base}/renderizar`, { method: "POST", body: { paginas: [pq().id] } }); pintaStatus(); vigiar(); }
    catch (e) { aviso(e.message, true); }
  }
  async function vigiar() {
    if (!st.job) return;
    st.job = await api(`/api/jobs/${st.job.id}`); pintaStatus();
    if (["rodando", "na fila"].includes(st.job.estado)) { st.tJob = setTimeout(vigiar, 1200); return; }
    if (st.job.estado === "concluído") {
      const novo = await api(base); const sel = st.sel;
      st.d = novo; st.pendRender = false; pintaPalco(); pintaRoteiro(); pintaMiniaturas(); st.sel = sel; pintaPainel();
      aviso("Página redesenhada");
    } else aviso(`Redesenho: ${st.job.estado}. ${st.job.etapa}`, true);
    st.job = null; pintaStatus();
  }

  function pintaStatus() {
    const p = pq(), its = p.itens;
    const conferir = st.d.paginas.reduce((n, pg) => n + pg.itens.filter((i) => precisa(i) && !["revisado", "aprovado"].includes(i.estado)).length, 0);
    const abertos = st.d.qc.filter((q) => q.estado !== "verificado").length;
    $("#status").innerHTML = `<span>Página ${st.pag + 1} de ${st.d.paginas.length}</span><span>${its.length} textos</span>
      <span>${conferir ? `<span class="ponto av"></span> ${conferir} para conferir no capítulo` : '<span class="ponto ok"></span> nada para conferir'}</span>
      ${abertos ? `<span><span class="ponto er"></span> ${abertos} apontamento(s) de QC</span>` : ""}
      ${st.d.pendentes.length ? `<span class="tag er">${st.d.pendentes.length} bloco(s) da IA pendente(s)</span>` : ""}
      <span class="espaco"></span>
      ${st.job ? `<span>Redesenhando… ${esc((st.job.etapa || "").slice(0, 60))}</span>` : st.pendRender ? '<span style="color:var(--warn)">Edições ainda não aparecem na página: Redesenhar (R)</span>' : ""}
      <span>${st.salvando ? "Salvando…" : st.sujo ? "Não salvo" : "Salvo"}</span>`;
  }

  // ---------------- eventos
  $$("#modos button").forEach((b) => (b.onclick = () => trocarModo(b.dataset.m)));
  $$("#vista button").forEach((b) => (b.onclick = () => { st.vista = b.dataset.v; pintaSegs(); pintaPalco(); flutuante(); }));
  $$("#zoom button").forEach((b) => (b.onclick = () => { st.zoom = b.dataset.z; pintaSegs(); dimensionar(); flutuante(); }));
  $$("#filtro button").forEach((b) => (b.onclick = () => { st.filtro = b.dataset.f; pintaSegs(); pintaRoteiro(); }));
  $("#bCaixas").onclick = () => $("#palco").classList.toggle("limpo");
  $("#bRender").onclick = redesenhar;
  $("#bAjuda").onclick = ajuda;

  const comandos = () => [
    ["Próximo texto", "J", () => proximo(1)], ["Texto anterior", "K", () => proximo(-1)],
    ["Próxima página", "]", () => irPagina(st.pag + 1, true)], ["Página anterior", "[", () => irPagina(st.pag - 1, true)],
    ...MODOS.map(([k, n], i) => [`Modo ${n}`, String(i + 1), () => trocarModo(k)]),
    ["Ver original", "O", () => { st.vista = "orig"; pintaSegs(); pintaPalco(); }], ["Ver tradução", "T", () => { st.vista = "trad"; pintaSegs(); pintaPalco(); }],
    ["Lado a lado", "L", () => { st.vista = "lado"; pintaSegs(); pintaPalco(); }],
    ...(st.d.formato === "tira" ? [["Prévia no celular", "C", () => { st.vista = "cel"; pintaSegs(); pintaPalco(); flutuante(); }]] : []), ["Mostrar/ocultar caixas", "B", () => $("#palco").classList.toggle("limpo")],
    ["Redesenhar página", "R", redesenhar], ["Só o que precisa de atenção", "A", () => { st.filtro = st.filtro === "revisar" ? "todos" : "revisar"; pintaSegs(); pintaRoteiro(); }],
    ["Exportar capítulo", "", () => (location.hash = `#/obra/${enc(obra)}/cap/${cap}/exportar`)],
    ["Alternar tema claro/escuro", "", () => { aplicarTema(tema.get() === "escuro" ? "claro" : "escuro"); $("#bTema").textContent = tema.get() === "escuro" ? "☀" : "☾"; }],
    ["Editar a tradução do texto selecionado", "Enter", () => $("#fTrad")?.focus()], ["Atalhos", "?", ajuda],
  ];
  function ajuda() {
    modal(`<h2>Atalhos</h2><div class="atalhos">
      ${[["Confirmar e ir ao próximo", "Ctrl+Enter"], ["Ver o original enquanto segura", "Espaço"], ["Paleta de comandos", "Ctrl+K"], ...comandos().filter((c) => c[1]).map((c) => [c[0], c[1]])]
        .map(([a, k]) => `<span>${a}</span><span>${k.split("+").map((x) => `<kbd>${x}</kbd>`).join(" + ")}</span>`).join("")}
      </div><div class="rodape"><button class="btn" id="aF">Fechar</button></div>`, (j) => ($("#aF", j).onclick = fecharModal));
  }
  function paleta() {
    let sel = 0;
    modal(`<div class="paleta"><input type="text" id="pI" placeholder="O que você quer fazer?"><div class="itens" id="pL"></div></div>`, (j) => {
      const pinta = () => {
        const q = $("#pI", j).value.toLowerCase(); const cs = comandos().filter((c) => c[0].toLowerCase().includes(q));
        sel = Math.min(sel, cs.length - 1);
        $("#pL", j).innerHTML = cs.map((c, k) => `<div class="it ${k === sel ? "on" : ""}" data-k="${k}"><span>${c[0]}</span>${c[1] ? `<kbd>${c[1]}</kbd>` : ""}</div>`).join("");
        $$(".it", j).forEach((d) => (d.onclick = () => { fecharModal(); cs[+d.dataset.k][2](); }));
        return cs;
      };
      pinta();
      $("#pI", j).oninput = () => { sel = 0; pinta(); };
      $("#pI", j).onkeydown = (e) => {
        const cs = pinta();
        if (e.key === "ArrowDown") { sel = Math.min(cs.length - 1, sel + 1); pinta(); e.preventDefault(); }
        if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); pinta(); e.preventDefault(); }
        if (e.key === "Enter" && cs[sel]) { fecharModal(); cs[sel][2](); }
      };
    });
  }
  const teclas = (e) => {
    const emCampo = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
    if (e.key === "Escape") { if (!$("#modal").hidden) return fecharModal(); if (emCampo) return document.activeElement.blur(); }
    if (!$("#modal").hidden) return;
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); return paleta(); }
    if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
      e.preventDefault();
      if (st.modo === "trad") $("#fOk")?.click(); else if (st.modo === "rev") $("#rApr")?.click();
      return;
    }
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); st.salvarAgora && st.salvarAgora(); return; }
    if (emCampo || e.ctrlKey || e.metaKey || e.altKey) return;
    if (e.key === "Enter" && st.modo === "trad" && $("#fTrad:not([disabled])")) { e.preventDefault(); $("#fTrad").focus(); return; }
    if (e.key === " " && !st.segurando) { e.preventDefault(); st.segurando = true; pintaPalco(); return; }
    const c = comandos().find((c) => c[1] && c[1].toLowerCase() === e.key.toLowerCase());
    if (c) { e.preventDefault(); c[2](); }
  };
  const soltarTecla = (e) => { if (e.key === " " && st.segurando) { st.segurando = false; pintaPalco(); } };
  addEventListener("keydown", teclas); addEventListener("keyup", soltarTecla);
  const sair = (e) => { if (st.sujo) { e.preventDefault(); e.returnValue = ""; } };
  addEventListener("beforeunload", sair);
  limpar = () => { removeEventListener("keydown", teclas); removeEventListener("keyup", soltarTecla); removeEventListener("beforeunload", sair); ro.disconnect(); clearTimeout(st.tJob); clearTimeout(st.auto); if (st.sujo && st.salvarAgora) st.salvarAgora(); };

  pintaModos(); pintaSegs(); pintaRoteiro(); pintaMiniaturas(); pintaPalco(); pintaPainel(); pintaStatus();
  const its = visiveis(); if (its.length) selecionar(its[0].id);
}

// ================================================================ EXPORTAR
async function telaExportar(obra, cap, n) {
  const [ex, o] = await Promise.all([api(`/api/obras/${enc(obra)}/cap/${cap}/exportar`), api(`/api/obras/${enc(obra)}`)]);
  vigente(n);
  const c = o.capitulos.find((x) => x.id === cap);
  const tam = (b) => (b > 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.round(b / 1e3) + " KB");
  const okTodos = ex.checks.every((k) => k.ok);
  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <a href="#/obra/${enc(obra)}">${esc(o.nome)}</a> / <a href="#/obra/${enc(obra)}/cap/${cap}">Cap. ${esc(c.numero)}</a> / <b>Exportar</b>`) + `
    <div class="pagina"><div class="miolo" style="max-width:860px">
      <div class="cartao"><div class="cab"><h2>Antes de exportar</h2><span class="espaco"></span>${okTodos ? '<span class="tag ok">Tudo certo</span>' : '<span class="tag av">Há pontos em aberto</span>'}</div>
        ${ex.checks.map((k) => `<div class="check"><span class="ponto ${k.ok ? "ok" : "av"}"></span><span style="flex:1">${esc(k.texto)}</span><span class="mu peq">${esc(k.detalhe)}</span></div>`).join("")}
        ${okTodos ? "" : `<div style="margin-top:10px"><a class="btn peq" href="#/obra/${enc(obra)}/cap/${cap}">Voltar ao editor</a></div>`}</div>
      <div class="cartao"><div class="cab"><h2>Arquivos</h2><span class="espaco"></span>
          <button class="btn" id="eAbrir">Abrir pasta</button><button class="btn pri" id="eGerar" title="Redesenha o capítulo com todas as edições e gera CBZ e PDF de prova">Gerar de novo com as edições</button></div>
        ${ex.arquivos.length ? `<table class="lista"><tbody>${ex.arquivos.map((f) => `<tr><td><b>${esc(f.nome)}</b><div class="mu peq">${f.tipo} · ${tam(f.tamanho)} · ${quando(f.quando)}${f.desatualizado ? ' · <span class="tag av">desatualizado, use “Gerar”</span>' : ""}</div></td>
          <td style="text-align:right"><a class="btn peq" href="/api/obras/${enc(obra)}/arquivo/${enc(f.nome)}">Baixar</a></td></tr>`).join("")}
          <tr><td><b>Páginas em PNG</b><div class="mu peq">${ex.paginas} imagens soltas</div></td>
          <td style="text-align:right"><a class="btn peq" href="/api/obras/${enc(obra)}/cap/${cap}/png.zip">Baixar .zip</a></td></tr></tbody></table>`
          : '<div class="vazio">Ainda não há arquivos deste capítulo. Use “Gerar”.</div>'}
        ${ex.fatias.length && ex.arquivos.length ? `<h3>Fatiar para publicar</h3><div class="mu peq" style="margin-bottom:8px">O corte procura o espaço entre os quadros e não passa por cima de balão.</div>
          ${ex.fatias.map((f) => `<div class="check"><span style="flex:1"><b>${esc(f.nome)}</b> <span class="mu peq">${esc(f.texto)}</span></span><button class="btn peq" data-fatia="${f.id}">Gerar .zip</button></div>`).join("")}<div id="eFat" class="peq" style="margin-top:8px"></div>` : ""}
        <div class="mu peq" style="margin-top:10px">Pasta: <span class="mono">${esc(ex.pasta)}</span></div>
        <div id="eJob"></div></div>
      ${ex.credito ? `<div class="cartao"><h2>Crédito</h2><div class="peq">${esc(ex.credito)}</div><div class="mu peq" style="margin-top:6px">Lembre de manter o crédito e a licença ao publicar.</div></div>` : ""}
    </div></div>`;
  ligarTema();
  $("#eAbrir").onclick = async () => { const r = await api(`/api/obras/${enc(obra)}/abrir-pasta`, { method: "POST" }); if (!r.ok) aviso(`Abra manualmente: ${r.pasta}`, true); };
  $$("[data-fatia]").forEach((b) => (b.onclick = async () => {
    $$("[data-fatia]").forEach((x) => (x.disabled = true)); b.textContent = "Gerando…";
    try {
      const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/fatias/${b.dataset.fatia}`, { method: "POST" });
      if (r.avisos.length) alert(`${r.imagens} imagens, ${tam(r.tamanho)}.\n\nAtenção: ${r.avisos.join("; ")}.`); else aviso(`${r.imagens} imagens, ${tam(r.tamanho)}`);
      rota();
    } catch (e) { aviso(e.message, true); $$("[data-fatia]").forEach((x) => (x.disabled = false)); b.textContent = "Gerar .zip"; }
  }));
  $("#eGerar").onclick = async () => {
    $("#eGerar").disabled = true;
    let j = await api(`/api/obras/${enc(obra)}/cap/${cap}/renderizar`, { method: "POST", body: {} });
    const vig = async () => {
      j = await api(`/api/jobs/${j.id}`);
      $("#eJob").innerHTML = `<div class="barra" style="margin-top:12px"><i style="width:${j.estado === "concluído" ? 100 : 50}%"></i></div><div class="mu peq" style="margin-top:4px">${esc(j.etapa)}</div>`;
      if (["rodando", "na fila"].includes(j.estado)) { vig.t = setTimeout(vig, 1200); return; }
      j.estado === "concluído" ? (aviso("Arquivos gerados"), rota()) : aviso(`Falhou: ${j.etapa}`, true);
    };
    vig(); limpar = () => clearTimeout(vig.t);
  };
}

rota();
