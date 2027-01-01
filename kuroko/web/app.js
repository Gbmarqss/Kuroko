// Kuroko — interface local (sem build). Rotas e telas Início, Obra e Exportar; o editor fica em editor.js.
import { $, $$, esc, enc, LANGS, ETAPA, api, aviso, modal, fecharModal, perguntar, menu, escolherArquivos, trocarTermo, ligarTema, verVersao, janelaVersao, atualizando, topo, quando, ICO, passos, duracao, capsDe, verAndando, pref, mudarPref, medidores, campoPasta, ligarPasta, caixasTipos, tiposMarcados, aHora } from "./comum.js";
import { telaEditor, saindo } from "./editor.js";
import { alternarAuditoria } from "./auditoria.js";
import { importar, areaDeSoltar, ligarArea, soltarNaTela } from "./importar.js";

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
    if (h[0] === "obra" && h[2] === "cap") return void (limpar = await telaEditor(h[1], h[3], () => vigente(n)));
    if (h[0] === "obra") return await telaObra(h[1], n);
    if (h[0] === "ajustes") return await telaAjustes(n);
    return await telaInicio(n);
  } catch (e) {
    if (e instanceof Obsoleta || n !== rotaN) return; $("#app").innerHTML = topo("") + `<div class="pagina"><div class="miolo"><div class="cartao vazio">${esc(e.message)}<br><br><a href="#/">Voltar ao início</a></div></div></div>`; ligarTema(); }
}
addEventListener("hashchange", rota);
// instalado no Windows, o programa vive enquanto houver uma janela aberta. Uma aba só segura o sinal (o navegador limita as conexões)
api("/api/app").then((a) => a.janela && navigator.locks.request("kuroko-vivo", () => new Promise(() => {
  const s = new EventSource("/api/vivo"); let caiu;
  s.onopen = () => clearTimeout(caiu);
  s.onerror = () => { clearTimeout(caiu); caiu = setTimeout(async () => { try { await api("/api/app"); } catch { if (!atualizando) modal(`<h2>O Kuroko foi encerrado</h2><p>O que você fez está salvo. Abra de novo pelo atalho.</p>`); } }, 4000); };
}))).catch(() => {});
verAndando(); setInterval(verAndando, 2500); setTimeout(verVersao, 9000); setInterval(verVersao, 1800e3);      // quem pergunta ao GitHub é o servidor, uma vez a cada seis horas

// ---------------------------------------------------------------- o limite da IA acabou no meio
const outrasIAs = (sis, atual) => sis.provedores.filter((p) => p.pronto && !["manual", atual].includes(p.id));
const cartaoLimite = (j) => { const l = j.limite, volta = l.volta && l.volta * 1000 > Date.now(); return `<div class="limite">${ICO.alerta}<div><b>${esc(l.texto)}</b>
  <div class="mu">${l.esperar ? `Continua sozinho ${aHora(l.tentar)}, com o Kuroko aberto.` : "O que já foi lido e traduzido está guardado."}</div>
  <div class="linha">${l.esperar ? `<button class="btn peq" data-retomar="${j.id}">Tentar agora</button>` : `<button class="btn peq pri" data-lim="esperar" data-j="${j.id}">${volta ? `Esperar e continuar ${aHora(l.volta)}` : "Esperar e tentar a cada 30 min"}</button>`}
    <button class="btn peq" data-lim="trocar" data-j="${j.id}">Trocar de IA</button>${l.esperar ? "" : `<button class="btn peq fant" data-retomar="${j.id}">Tentar agora</button>`}<button class="btn peq fant" data-lim="parar" data-j="${j.id}">Parar</button></div></div></div>`; };
function ligarLimite(js, sis, depois) {
  $$("[data-lim]").forEach((b) => (b.onclick = () => {
    const j = js.find((x) => x.id === b.dataset.j), manda = async (body) => { try { await api(`/api/jobs/${j.id}/limite`, { method: "POST", body }); } catch (e) { aviso(e.message, true); } depois(); };
    if (b.dataset.lim !== "trocar") return manda({ acao: b.dataset.lim });
    const r = b.getBoundingClientRect(), ias = outrasIAs(sis, j.provedor);
    menu(r.left, r.bottom + 6, ias.length ? ias.map((p) => [`${p.nome}${p.paga ? " (cobra por uso)" : ""}`, () => manda({ acao: "trocar", provedor: p.id }), false, "ia"]) : [["Conectar outra IA em Ajustes", () => (location.hash = "#/ajustes"), false, "ajustes"]]);
  }));
}

// ================================================================ INÍCIO
const capa = (o) => `<span class="capa">${o.capa ? `<img src="${esc(o.capa)}" alt="" loading="lazy">` : `<i>${esc([...o.nome][0] || "")}</i>`}</span>`;
async function telaInicio(n) {
  const [sis, obras] = await Promise.all([api("/api/sistema"), api("/api/obras")]);
  vigente(n);
  const semIA = !sis.provedores.some((p) => p.pronto && p.id !== "manual");
  $("#app").innerHTML = topo("<b>Início</b>") + `<div class="pagina"><div class="miolo">
    ${semIA ? '<div class="faixa"><span>Conecte uma IA para começar a traduzir.</span><span class="espaco"></span><a class="btn peq pri" href="#/ajustes">Conectar</a></div>' : ""}
    <div class="cab"><h1>Obras</h1><span class="espaco"></span>${obras.length > 8 ? '<input type="text" id="busca" placeholder="Procurar obra" aria-label="Procurar obra" style="width:220px">' : ""}<button class="btn ${obras.length ? "" : "fant"}" id="bNova" title="Criar uma obra vazia e escolher formato, leitura e crédito">${ICO.mais}Nova obra</button>${obras.length ? `<button class="btn pri" id="bImp">${ICO.trazer}Importar</button>` : ""}</div>
    ${obras.length ? `<div class="estante">${obras.map((o) => `<a class="obra" href="#/obra/${enc(o.id)}" data-nome="${esc(o.nome.toLowerCase())}">${capa(o)}<b title="${esc(o.nome)}">${esc(o.nome)}</b>
        <span class="mu peq" title="Alterada em ${quando(o.alterado)}">${o.capitulos} ${o.capitulos === 1 ? "capítulo" : "capítulos"} · ${LANGS[o.lang] || o.lang}</span></a>`).join("")}</div>`
      : areaDeSoltar}
  </div></div>`;
  ligarTema(); $("#bNova").addEventListener("click", novaObra); limpar = soltarNaTela();
  $("#bImp") ? ($("#bImp").onclick = () => importar()) : ligarArea($("#app"));
  $("#busca") && ($("#busca").oninput = (e) => $$(".obra").forEach((a) => (a.hidden = !a.dataset.nome.includes(e.target.value.trim().toLowerCase()))));
}

// ================================================================ KUROKO PRO
// sem venda ligada (o normal no código aberto) nada disto aparece
const dia = (d) => d.split("-").reverse().join("/");
const selo = (lic) => (lic.liberado ? "" : ' <span class="tag pro">Pro</span>');
async function temPro(qual) {
  const lic = await api("/api/licenca"); if (lic.liberado) return true;
  janelaPro(lic, qual); return false;
}
function janelaPro(lic, qual) {
  modal(`<h2>${ICO.chave}Kuroko Pro</h2>${lic.licenca?.vencida ? `<p>A licença de ${esc(lic.licenca.nome)} venceu em ${dia(lic.licenca.ate)}.</p>` : qual ? `<p><b>${esc(lic.pro[qual])}</b> faz parte do Pro.</p>` : ""}
      <p class="mu">O Pro libera:</p><ul class="lista-pro">${Object.values(lic.pro).map((t) => `<li>${ICO.visto}${esc(t)}</li>`).join("")}</ul>
      <label class="campo"><span>Chave da licença</span><textarea id="lcT" rows="3" class="mono" placeholder="KUROKO-…" spellcheck="false"></textarea></label>
      <div class="rodape">${lic.loja ? `<a class="btn" href="${esc(lic.loja)}" target="_blank" rel="noopener">Comprar</a><span class="espaco"></span>` : ""}<button class="btn" id="lcX">Agora não</button><button class="btn pri" id="lcA">Ativar</button></div>`, (j) => {
    $("#lcX", j).onclick = fecharModal;
    $("#lcA", j).onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try { const r = await api("/api/licenca", { method: "POST", body: { chave: $("#lcT", j).value } }); fecharModal(); aviso(`Pro ativado para ${r.licenca.nome}`); rota(); } catch (x) { aviso(x.message, true); b.disabled = false; }
    };
  });
}

// ================================================================ AJUSTES
const VISTAS = [["ultima", "A última vista usada"], ["lado", "Lado a lado"], ["trad", "Só a tradução"], ["orig", "Só o original"]];
const MODELOS = {};         // o que cada IA oferece, guardado enquanto o programa está aberto
const listaModelos = (p, sis) => { const ms = (MODELOS[p] || []).map((m) => [m.id, esc(m.nome)]), eu = sis.modelos[p]; return [...(sis.servicos.some((s) => s.id === p) ? [] : [["", "Automático"]]), ...ms, ...(eu && !ms.some(([id]) => id === eu) ? [[eu, eu]] : [])]; };
let testando = false;      // a tela não se refaz no meio de um teste da IA
async function telaAjustes(n) {
  const [sis, lic] = await Promise.all([api("/api/sistema"), api("/api/licenca")]);
  vigente(n);
  AJUDA.manual = AJUDA.manual.replace("claude mcp add kuroko -- python -m kuroko.mcp", esc(sis.mcp));
  const prov = (p) => `
    <div class="prov">
      <input type="radio" name="prov" value="${p.id}" ${sis.provedor_padrao === p.id ? "checked" : ""} title="Usar por padrão">
      <div style="flex:1;min-width:0">
        <div class="linha"><span class="nome">${esc(p.nome)}</span>${p.experimental ? '<span class="tag av">experimental</span>' : ""}
          <span class="espaco"></span><span class="ponto ${p.pronto ? "ok" : ""}" title="${p.pronto ? "Pronto" : "Não configurado"}"></span></div>
        <div class="mu peq">${esc(p.detalhe)}</div>
        ${p.nota ? `<div class="mu peq" style="margin-top:2px">${esc(p.nota)}</div>` : ""}
        <div class="acoes">${p.pronto && p.id !== "manual" ? `<button class="btn peq" data-testar="${p.id}" title="Manda uma fala curta e mostra a resposta. Gasta muito pouco da sua cota.">Testar</button>` : ""}${acoesProv(p)}</div><div class="mu peq" data-teste="${p.id}" aria-live="polite"></div>
        ${p.pronto && p.id !== "manual" ? `<div class="ajuste" style="padding-bottom:0"><span class="peq">Modelo</span><select data-modelo="${p.id}" aria-label="Modelo de ${esc(p.nome)}">${ops(listaModelos(p.id, sis), sis.modelos[p.id] || "")}</select></div><div data-uso="${p.id}"></div>` : ""}
      </div>
    </div>`;
  // à vista: a escolhida e as prontas. O MCP está sempre "pronto", mas só interessa a quem já usa
  const [vista, resto] = sis.provedores.reduce((r, p) => (r[p.id === sis.provedor_padrao || (p.pronto && p.id !== "manual") ? 0 : 1].push(p), r), [[], []]);
  const nenhuma = !vista.some((p) => p.pronto), gpu = sis.aceleradores.filter((a) => a.id !== "CPUExecutionProvider");
  $("#app").innerHTML = topo('<a href="#/">Início</a> / <b>Ajustes</b>') + `<div class="pagina"><div class="miolo estreito">
      <div class="cartao"><h2>${ICO.ia}Quem traduz</h2>${vista.map(prov).join("")}
        ${resto.length ? `<details ${nenhuma ? "open" : ""}><summary class="mais-prov">Conectar outra</summary>${resto.map(prov).join("")}</details>` : ""}
        <button class="btn peq" id="bServ" style="margin-top:10px" title="NVIDIA, OpenAI, Groq, DeepSeek, Mistral e qualquer serviço compatível com a API da OpenAI">${ICO.chave}Adicionar por chave de API</button>
        <label class="campo" style="margin-top:12px" title="A IA recebe só texto. O recorte de um balão vai junto quando o programa não conseguiu ler"><span>Mostrar imagem à IA</span><select id="imgs">${ops([["auto", "Só o balão que não deu para ler"], ["nunca", "Nunca (gasta menos)"]], sis.imagens)}</select></label>
        <label class="campo"><span>Quando o limite da IA acabar</span><select id="limA">${ops([["perguntar", "Parar e me perguntar"], ["esperar", "Esperar voltar e continuar"], ["trocar", "Trocar de IA sozinho"]], sis.limite.acao)}</select></label><div id="limI"></div></div>
      <div class="cartao"><h2>${ICO.lapis}Editor e tela</h2>
        ${[["interface", "Tamanho da interface", [["90", "90%"], ["100", "100%"], ["110", "110%"], ["125", "125%"], ["150", "150%"]]],
          ["abrir", "Abrir o capítulo em", [["ultimo", "O último modo usado"], ["trad", "Tradução"], ["rev", "Revisão"], ["let", "Letreiramento"], ["qc", "QC"]]],
          ["vista_rev", "Ao revisar, mostrar", VISTAS], ["vista", "Nos outros modos, mostrar", VISTAS],
          ["caixas", "Contorno das caixas", [["sim", "Mostrar"], ["nao", "Esconder"]]]]
          .map(([k, nome, op]) => `<label class="ajuste"><span>${nome}</span><select data-pref="${k}">${ops(op, pref(k))}</select></label>`).join("")}</div>
      <div class="cartao"><h2>${ICO.exportar}Exportar</h2>
        <div class="campo"><span>Pasta de exportação</span>${campoPasta("pExp", sis.pasta_exportar, "Ex.: D:\\Mangás ou \\\\servidor\\obras")}</div>
        <div class="mu peq" style="margin:-5px 0 12px">Cada obra ganha uma subpasta. Pode ser pasta da rede. Em branco, os arquivos ficam na biblioteca.</div>
        <div class="campo"><span>O que enviar para a pasta</span>${caixasTipos(pref("tipos"))}</div></div>
      <div class="cartao"><h2>${ICO.maquina}Esta máquina</h2>
        ${gpu.length ? `<label class="campo"><span>Achar balões e limpar a arte com</span><select id="disp" ${sis.fixo ? 'disabled title="Definido por MANGA_DEVICE"' : ""}>${ops([["auto", "Automático (placa de vídeo, se funcionar)"], ["cpu", "Processador"]], sis.escolhido)}</select></label>
          <div class="linha"><span class="mu peq" id="medida">${gpu.map((a) => esc(a.nome)).join(" · ")}</span><span class="espaco"></span>${sis.fixo ? "" : '<button class="btn peq" id="bMedir" title="Mede as duas opções nesta máquina e fica com a mais rápida">Testar velocidade</button>'}</div>`
        : '<div>Usa o processador (sem placa de vídeo compatível).</div>'}
        <div class="mu peq" style="margin-top:8px">Biblioteca: <span class="mono">${esc(sis.biblioteca)}</span></div>
        <div class="linha" style="margin-top:4px"><span class="mu peq">Kuroko ${esc(sis.versao)}</span><span class="espaco"></span><button class="btn peq fant" id="bAud" title="Consumo da máquina e da IA, e os últimos erros (Ctrl+Shift+S)">${ICO.maquina}Auditoria</button><button class="btn peq fant" id="bVer">${ICO.atualizar}Procurar atualização</button></div>
      </div>${lic.venda ? `<div class="cartao"><h2>${ICO.chave}Kuroko Pro</h2><div class="linha"><span>${lic.licenca ? `${esc(lic.licenca.nome)}<span class="mu peq"> · ${lic.licenca.ate ? `${lic.licenca.vencida ? "venceu" : "vale até"} ${dia(lic.licenca.ate)}` : "sem prazo"}</span>` : '<span class="mu">Sem licença neste computador.</span>'}</span>
        <span class="espaco"></span>${lic.liberado ? '<button class="btn peq perigo" id="bLicX">Remover deste computador</button>' : '<button class="btn peq" id="bLic">Ativar licença</button>'}</div></div>` : ""}</div></div>`;
  ligarTema();
  // a tela aparece com o que já se sabe; o que é lento (abrir os programas, achar o LLM local) é conferido depois e ao voltar para a janela
  const conferir = async () => {
    try { const s = await api("/api/sistema?conferir=true"); if (n === rotaN && !testando && $("#modal").hidden && JSON.stringify(s.provedores) !== JSON.stringify(sis.provedores)) telaAjustes(n); } catch { /* fica como está */ }
  };
  limpar(); addEventListener("focus", conferir); limpar = () => removeEventListener("focus", conferir); conferir();
  $("#bLic") && ($("#bLic").onclick = () => janelaPro(lic));
  $("#bLicX") && ($("#bLicX").onclick = async () => { if (await perguntar("Remover a licença?", "Guarde a chave: para ativar de novo, aqui ou em outro computador, é preciso colar.", [["ok", "Remover", "perigo"]])) { await api("/api/licenca", { method: "DELETE" }); rota(); } });
  $("#bVer").onclick = async (e) => {
    e.target.disabled = true;
    try { const v = await api("/api/atualizacao?agora=true"); await verVersao(); if (v.nova) janelaVersao(); else aviso("Você já usa a versão mais nova"); } catch (x) { aviso(x.message, true); }
    e.target.disabled = false;
  };
  const dispositivo = (v) => api("/api/config", { method: "POST", body: { dispositivo: v } });
  $("#disp") && ($("#disp").onchange = async (e) => { try { await dispositivo(e.target.value); aviso("Salvo"); } catch (x) { aviso(x.message, true); } });
  $("#bServ").onclick = () => janelaServico(sis);
  $$("[data-servico]").forEach((b) => (b.onclick = () => janelaServico(sis, b.dataset.servico)));
  $("#imgs").onchange = async (e) => { try { await api("/api/config", { method: "POST", body: { imagens: e.target.value } }); aviso("Salvo"); } catch (x) { aviso(x.message, true); } };
  const limite = async (m) => { Object.assign(sis.limite, m); pintaLim(); try { await api("/api/config", { method: "POST", body: { limite: sis.limite } }); aviso("Salvo"); } catch (x) { aviso(x.message, true); } };
  const pintaLim = () => {
    const ias = sis.provedores.filter((p) => p.pronto && p.id !== "manual"), usa = (p) => (sis.limite.ias ? sis.limite.ias.includes(p.id) : !p.paga);
    $("#limI").innerHTML = sis.limite.acao !== "trocar" ? "" : `<div class="campo" title="Antes de trocar, o Kuroko manda uma fala curta para conferir se a outra IA responde"><span>Pode trocar para</span><div class="tipos">${ias.map((p) => `<label><input type="checkbox" data-lia="${p.id}" ${usa(p) ? "checked" : ""}>${esc(p.nome)}${p.paga ? ' <span class="tag av">cobra por uso</span>' : ""}</label>`).join("")}</div>
      ${ias.length < 2 ? '<div class="mu peq" style="margin-top:6px">Só há uma IA pronta. Conecte outra para a troca funcionar.</div>' : ""}</div>`;
    $$("[data-lia]").forEach((c) => (c.onchange = () => limite({ ias: [...(sis.limite.ias || []).filter((i) => !ias.some((p) => p.id === i)), ...$$("[data-lia]").filter((x) => x.checked).map((x) => x.dataset.lia)] })));
  };
  pintaLim(); $("#limA").onchange = (e) => limite({ acao: e.target.value }); $("#bAud").onclick = () => alternarAuditoria();
  const salvo = (f) => async (e) => { try { await f(e.target); aviso("Salvo"); } catch (x) { aviso(x.message, true); } };
  $$("[data-pref]").forEach((s) => (s.onchange = salvo((t) => mudarPref(t.dataset.pref, t.value))));
  ligarPasta("pExp", async (v) => { try { const r = await api("/api/config", { method: "POST", body: { pasta_exportar: v } }); $("#pExp").value = sis.pasta_exportar = r.pasta_exportar; aviso("Salvo"); } catch (x) { aviso(x.message, true); } });
  $$("[data-tipo]").forEach((c) => (c.onchange = () => { const v = tiposMarcados(); if (!v.length) { c.checked = true; return aviso("Deixe pelo menos um tipo", true); } salvo(() => mudarPref("tipos", v))({ target: c }); }));
  $$("[data-modelo]").forEach(async (s) => {
    const p = s.dataset.modelo; s.onchange = salvo(async (t) => { const r = await api("/api/config", { method: "POST", body: { modelo: { provedor: p, id: t.value } } }); sis.modelos = r.modelos; });
    if (MODELOS[p]) return;
    const r = await api(`/api/modelos/${p}`).catch(() => null); if (!r?.modelos.length || n !== rotaN) return;
    MODELOS[p] = r.modelos; const el = $(`[data-modelo="${p}"]`); if (el && el !== document.activeElement) el.innerHTML = ops(listaModelos(p, sis), sis.modelos[p] || "");
  });
  $$("[data-uso]").forEach(async (el) => { const u = await api(`/api/uso/${el.dataset.uso}`).catch(() => null), d = $(`[data-uso="${el.dataset.uso}"]`); if (u?.informa && d) d.innerHTML = medidores(u); });
  $("#bMedir") && ($("#bMedir").onclick = async (e) => {
    e.target.disabled = true; $("#medida").textContent = "Testando... na primeira vez, baixa o modelo.";
    try {
      const r = await api("/api/medir", { method: "POST" }), bons = r.filter((x) => x.ms).sort((a, b) => a.ms - b.ms), v = bons[0]?.id === "cpu" ? "cpu" : "auto";
      if (!$("#medida")) return;
      $("#medida").textContent = r.map((x) => `${x.nome}: ${x.ms ? `${(x.ms / 1000).toLocaleString("pt-BR", { maximumFractionDigits: 2 })} s por página` : "não funcionou"}`).join(" · ");
      await dispositivo(v); $("#disp").value = v; aviso(v === "cpu" ? "O processador é mais rápido aqui" : "A placa de vídeo é mais rápida aqui");
    } catch (x) { aviso(x.message, true); }
    if ($("#bMedir")) $("#bMedir").disabled = false;
  });
  $$('input[name=prov]').forEach((r) => r.addEventListener("change", async () => { await api("/api/config", { method: "POST", body: { provedor: r.value } }); aviso("Provedor padrão salvo"); }));
  $$("[data-testar]").forEach((b) => (b.onclick = async () => {
    const s = $(`[data-teste="${b.dataset.testar}"]`), ini = Date.now(), rel = setInterval(() => (s.textContent = `Esperando a resposta há ${duracao(Math.round((Date.now() - ini) / 1000))}`), 500);
    b.disabled = true; s.className = "mu peq"; s.textContent = "Mandando uma fala curta"; testando = true;
    try { const r = await api(`/api/ia/${b.dataset.testar}/testar`, { method: "POST" }); s.className = "peq ok-txt"; s.textContent = `Funcionou em ${String(r.segundos).replace(".", ",")} s: “${r.texto}”`; }
    catch (x) { s.className = "erro-txt"; s.textContent = `Não funcionou: ${x.message}`; }
    clearInterval(rel); b.disabled = false; testando = false;
  }));
  $$("[data-acao]").forEach((b) => b.addEventListener("click", () => acaoProv(b.dataset.acao, b.dataset.p)));
}
function acoesProv(p) {
  if (p.id === "openrouter") return p.pronto ? `<button class="btn peq perigo" data-acao="sair" data-p="openrouter">Desconectar</button>` : `<a class="btn peq" href="/api/login/openrouter" target="_blank">Entrar pelo navegador</a><button class="btn peq" data-acao="chave" data-p="openrouter">Colar chave</button>`;
  if (p.servico) return `<button class="btn peq" data-servico="${p.id}">Mudar chave</button><button class="btn peq perigo" data-acao="tirar" data-p="${p.id}">Remover</button>`;
  if (p.id === "gemini" || p.id === "anthropic") return p.pronto ? `<button class="btn peq perigo" data-acao="sair" data-p="${p.id}">Apagar chave</button>` : `<button class="btn peq" data-acao="chave" data-p="${p.id}">Colar chave</button>`;
  if (p.id === "claude-code" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="claude-code">Como conectar</button>`;
  if (p.id === "claude-code") return `<button class="btn peq" data-acao="ajuda" data-p="claude-code">Sobre este modo</button>`;
  if (p.id === "antigravity" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="antigravity">Como conectar</button>`;
  if (p.id === "codex" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="codex">Como conectar</button>`;
  if (p.id === "manual") return `<button class="btn peq" data-acao="ajuda" data-p="manual">Como configurar</button>`;
  if (p.id === "local" && !p.pronto) return `<button class="btn peq" data-acao="ajuda" data-p="local">Como instalar</button>`;
  return "";
}
const AJUDA = {
  "claude-code": `<h2>Claude pela sua assinatura</h2><p>Instale o Claude Code e entre com a sua conta uma vez:</p><p class="mono">npm install -g @anthropic-ai/claude-code<br>claude   (e use /login)</p>
    <p>O Kuroko chama o <b>programa oficial</b>; ele não lê nem guarda o seu login.</p>
    <p>A tradução sai do <b>limite normal do plano</b>, o mesmo da conversa. É o que a Anthropic informou em outubro de 2026; ela já anunciou e pausou uma cobrança separada, então pode mudar.</p><p class="mu">Experimental: a Anthropic permite entrar com a sua conta no Claude Code oficial, mas não quer que outros programas usem o plano em nome das pessoas. O caminho sem dúvida é o Claude Code via MCP, em que você pede a tradução por lá.</p>`,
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
const CHAVE_DE = { gemini: ["do Gemini (AI Studio)", "Crie grátis em aistudio.google.com/apikey."], anthropic: ["da API da Anthropic", "Crie em console.anthropic.com."], openrouter: ["do OpenRouter", "Crie em openrouter.ai/keys."] };
// serviço por chave: a lista de modelos vem do próprio serviço; ao salvar, a tela já faz o teste
function janelaServico(sis, id) {
  const tem = sis.provedores.find((p) => p.id === id), ser = (i) => sis.servicos.find((s) => s.id === i);
  modal(`<h2>${ICO.chave}${tem ? esc(tem.nome) : "Adicionar por chave de API"}</h2>
    ${tem ? "" : `<label class="campo"><span>Serviço</span><select id="svI">${ops(sis.servicos.map((s) => [s.id, esc(s.nome)]), sis.servicos[0].id)}</select></label>`}
    <label class="campo" id="svUC"><span>Endereço (API compatível com a da OpenAI)</span><input type="text" id="svU" value="${esc(id === "outra" ? tem.detalhe : "")}" placeholder="https://api.exemplo.com/v1" autocomplete="off" spellcheck="false"></label>
    <label class="campo"><span>Chave</span><input type="password" id="svC" autocomplete="off" placeholder="${tem ? "Em branco, continua a guardada" : ""}"></label>
    <div class="mu peq" id="svD"></div>
    <div id="svM"></div><div class="erro-txt" id="svE" aria-live="polite"></div>
    <div class="rodape"><button class="btn" id="svX">Cancelar</button><button class="btn pri" id="svS">Ver modelos</button></div>`, (j) => {
    const qual = () => id || $("#svI", j).value, dados = () => ({ id: qual(), url: $("#svU", j).value, chave: $("#svC", j).value }), b = $("#svS", j);
    const volta = () => { $("#svM", j).innerHTML = ""; $("#svE", j).textContent = ""; b.textContent = "Ver modelos"; };
    const muda = () => { const s = ser(qual()); $("#svUC", j).hidden = s.id !== "outra"; $("#svD", j).textContent = `${s.pagina ? `Crie a chave em ${s.pagina}. ` : "Em branco, se o serviço não pedir chave. "}Fica guardada no cofre do sistema.`; volta(); };
    muda(); if (!id) $("#svI", j).onchange = muda; $("#svU", j).oninput = $("#svC", j).oninput = volta; $("#svX", j).onclick = fecharModal;
    b.onclick = async () => {
      b.disabled = true; $("#svE", j).textContent = "";
      try {
        if (!$("#svMo", j)) {
          const r = await api("/api/servicos/modelos", { method: "POST", body: dados() }), atual = sis.modelos[qual()] || "";
          $("#svM", j).innerHTML = `<label class="campo" style="margin-top:10px"><span>Modelo</span>${r.modelos.length ? `<select id="svMo">${ops([["", "Escolha"], ...r.modelos.map((m) => [esc(m), esc(m)])], esc(atual))}</select>` : `<input type="text" id="svMo" value="${esc(atual)}" placeholder="Nome do modelo, como no site do serviço" spellcheck="false">`}</label>`;
          if (r.erro) $("#svE", j).textContent = `A lista de modelos não veio: ${r.erro}`;
          $("#svMo", j).oninput = () => ($("#svE", j).textContent = ""); b.textContent = "Salvar e testar";
        } else {
          const i = qual(); await api("/api/servicos", { method: "POST", body: { ...dados(), modelo: $("#svMo", j).value } });
          delete MODELOS[i]; fecharModal(); await rota(); $(`[data-testar="${i}"]`)?.click();
        }
      } catch (x) { $("#svE", j).textContent = x.message; }
      b.disabled = false;
    };
  });
}
async function acaoProv(acao, p) {
  if (acao === "tirar") { await api(`/api/servicos/${p}`, { method: "DELETE" }); delete MODELOS[p]; aviso("Removido"); return rota(); }
  if (acao === "ajuda") return modal(AJUDA[p] + `<div class="rodape"><button class="btn" onclick="document.getElementById('modal').hidden=true">Fechar</button></div>`);
  if (acao === "sair") { await api(`/api/chaves/${p}`, { method: "DELETE" }); aviso("Removido"); return rota(); }
  if (acao === "chave") modal(`<h2>Chave ${CHAVE_DE[p][0]}</h2>
      <p class="mu peq">${CHAVE_DE[p][1]} Fica guardada no cofre do sistema, nunca no projeto.</p>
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
function renomearObra(o) {
  modal(`<h2>Mudar o nome da obra</h2><label class="campo"><span>Nome</span><input type="text" id="oN" value="${esc(o.nome)}"></label>
    <div class="mu peq">A pasta e os arquivos já exportados mudam junto.</div>
    <div class="rodape"><button class="btn" id="oC">Cancelar</button><button class="btn pri" id="oS">Salvar</button></div>`, (j) => {
    const salvar = async () => {
      try { const r = await api(`/api/obras/${enc(o.id)}`, { method: "PUT", body: { nome: $("#oN", j).value } }); fecharModal(); aviso("Nome mudado"); if (r.id === o.id) rota(); else location.replace(`#/obra/${enc(r.id)}`); }
      catch (e) { aviso(e.message, true); }
    };
    $("#oC", j).onclick = fecharModal; $("#oS", j).onclick = salvar; $("#oN", j).onkeydown = (e) => { if (e.key === "Enter") salvar(); };
  });
}
function mudarFormato(o) {
  modal(`<h2>Formato da obra</h2><label class="campo"><span>Vale para os capítulos ainda não traduzidos</span><select id="fmtSel">${Object.entries(FORMATOS).map(([k, v]) => `<option value="${k}" ${k === o.formato ? "selected" : ""}>${v}</option>`).join("")}</select></label>
    <div class="rodape"><button class="btn" id="oC">Cancelar</button><button class="btn pri" id="oS">Salvar</button></div>`, (j) => {
    $("#oC", j).onclick = fecharModal;
    $("#oS", j).onclick = async () => { try { await api(`/api/obras/${enc(o.id)}/formato`, { method: "PUT", body: { formato: $("#fmtSel", j).value } }); fecharModal(); aviso("Formato salvo"); rota(); } catch (x) { aviso(x.message, true); } };
  });
}
function apagarObra(o) {
  modal(`<h2>Apagar “${esc(o.nome)}”?</h2><div>${o.capitulos.length ? `Somem ${o.capitulos.length} capítulo(s), com as páginas, as traduções, as edições e os arquivos exportados.` : "A obra está vazia."} Não dá para desfazer.</div>
    <label class="campo" style="margin-top:12px"><span>Para confirmar, digite o nome da obra</span><input type="text" id="oN" autocomplete="off"></label>
    <div class="rodape"><button class="btn" id="oC">Cancelar</button><button class="btn perigo" id="oA" disabled>Apagar tudo</button></div>`, (j) => {
    $("#oC", j).onclick = fecharModal; $("#oN", j).oninput = (e) => ($("#oA", j).disabled = e.target.value.trim() !== o.nome.trim());
    $("#oA", j).onclick = async () => { try { await api(`/api/obras/${enc(o.id)}`, { method: "DELETE" }); fecharModal(); aviso("Obra apagada"); location.hash = "#/"; } catch (e) { aviso(e.message, true); } };
  });
}

const ops = (lista, sel) => lista.map(([v, t]) => `<option value="${v}" ${v === (sel || "") ? "selected" : ""}>${t}</option>`).join("");
const dolar = (v) => (v < 0.01 ? "menos de US$ 0,01" : `cerca de US$ ${v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`);
function previsao(e) {
  if (!e.paginas) return "A IA já respondeu estes capítulos: não gasta de novo.";
  const pags = `${e.paginas} ${e.paginas === 1 ? "página" : "páginas"}`;
  if (e.tipo === "api") return e.usd == null ? `${pags} para a IA, sem preço conhecido para este modelo` : `${pags} para a IA, ${dolar(e.usd)}`;
  return `${pags} para ${{ plano: "a IA, no limite do seu plano", chave: "a IA, na cota da sua chave", local: "a IA local, sem custo", manual: "responder" }[e.tipo]}`;
}
async function telaObra(id, n) {
  const [o, sis] = await Promise.all([api(`/api/obras/${enc(id)}`), api("/api/sistema")]);
  const jp = o.lang === "ja" ? await api("/api/japones") : { instalado: true };
  vigente(n);
  const prontos = sis.provedores.filter((p) => p.pronto); let andam = o.jobs.filter((j) => ["rodando", "na fila"].includes(j.estado)), marcados = null;
  // o próximo passo de cada capítulo, num botão só
  const linhas = () => o.capitulos.map((c) => {
    const [cl, nome] = ETAPA[c.etapa] || ["", c.etapa];
    const abrir = `#/obra/${enc(o.id)}/cap/${c.id}`;
    const ir = c.revisar && c.textos ? "?modo=rev" : "", novo = c.etapa === "novo" || c.etapa === "pendente", j = andam.find((x) => x.capitulos.slice(x.feitos).includes(c.id)), ativo = j && (j.estado === "rodando" && j.capitulos[j.feitos] === c.id ? "Traduzindo" : "Na fila");
    return `<tr class="clic" data-ir="${abrir}${ir}"><td><input type="checkbox" class="selc" aria-label="Selecionar capítulo ${esc(c.numero)}" value="${c.id}" ${marcados ? (marcados.has(c.id) ? "checked" : "") : novo && !ativo ? "checked" : ""}></td>
      <td><a class="forte" href="${abrir}${ir}">Cap. ${esc(c.numero)}</a></td><td class="mu">${c.paginas}</td>
      <td>${ativo ? `<span class="tag ac">${ativo}</span>` : c.revisar && !novo ? `<span class="tag av">${c.revisar} para revisar</span>` : `<span class="tag ${cl}">${nome}</span>`}${c.qc_abertos ? ` <a class="tag er" href="${abrir}?modo=qc" title="Abrir os apontamentos">${c.qc_abertos} ${c.qc_abertos === 1 ? "apontamento" : "apontamentos"}</a>` : ""}</td>
      <td style="text-align:right;white-space:nowrap">${ativo ? "" : novo ? (prontos.length ? `<button class="btn peq" data-trad="${c.id}">${ICO.traduzir}Traduzir</button>` : "") : c.revisar ? `<a class="btn peq" href="${abrir}?modo=rev">${ICO.revisar}Revisar</a>` : `<a class="btn peq" href="${abrir}/exportar">${ICO.exportar}Exportar</a>`}
        <button class="btn peq fant ico" data-mais="${c.id}" title="Opções do capítulo" aria-label="Opções do capítulo ${esc(c.numero)}">${ICO.pontos}</button></td></tr>`;
  }).join("");
  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <b>${esc(o.nome)}</b>`) + `<div class="pagina"><div class="miolo">
    <div class="rosto">${capa(o)}<div class="dados"><h1>${esc(o.nome)}</h1><div class="mu">${LANGS[o.lang] || o.lang} → ${LANGS[o.to] || o.to} · ${FORMATOS[o.formato]}</div>${o.credito ? `<div class="mu peq">${esc(o.credito)}</div>` : ""}</div>
      <span class="espaco"></span><button class="btn" id="bAdd">${ICO.mais}Adicionar capítulos</button><button class="btn ico" id="bObra" title="Opções da obra" aria-label="Opções da obra">${ICO.pontos}</button></div>
    <div class="grade"><div>
      ${jp.instalado ? "" : '<div class="sugestao" id="jp"></div>'}
      <div class="cartao rente">
        ${o.capitulos.length ? `<table class="lista"><thead><tr><th style="width:26px"><input type="checkbox" id="todos" aria-label="Selecionar todos"></th><th>Capítulo</th><th>Páginas</th><th>Situação</th><th></th></tr></thead><tbody id="caps"></tbody></table>`
          : areaDeSoltar}
        ${o.capitulos.length ? `<div class="linha acoes-cap">
          <select id="provSel" style="width:auto" title="Quem traduz" ${prontos.length > 1 ? "" : "hidden"}>${sis.provedores.map((p) => `<option value="${p.id}" ${p.id === sis.provedor_padrao ? "selected" : ""} ${p.pronto ? "" : "disabled"}>${esc(p.nome)}${p.pronto ? "" : " (não configurado)"}</option>`).join("")}</select>
          <button class="btn pri" id="bTrad" ${prontos.length ? "" : "disabled"}>${ICO.traduzir}Traduzir selecionados</button><button class="btn ico" id="bSel" title="Mais ações com os selecionados" aria-label="Mais ações com os selecionados">${ICO.pontos}</button></div>
          <div id="uso"></div><div class="mu peq" id="est">${prontos.length ? "" : '<a href="#/ajustes">Conecte uma IA</a> para traduzir.'}</div>` : ""}
      </div>
      <div class="cartao" id="expC" hidden></div>
      <div class="cartao" id="filaC" hidden><h2>Andamento</h2><div id="fila" class="mu"></div></div>
    </div>
    <div class="cartao">
      <div class="seg cheio" id="abas"><button data-aba="estilo">${ICO.ia}Estilo</button><button data-aba="glos">${ICO.livro}Glossário${o.glossario.length ? ` (${o.glossario.length})` : ""}</button></div>
      <div data-painel="estilo">
        ${o.to === "pt-br" ? `<label class="campo"><span>Tratamento</span><select data-est="tratamento">${ops([["", "A IA decide"], ["voce", "Você"], ["tu", "Tu"]], o.estilo.tratamento)}</select></label>` : ""}
        <label class="campo"><span>Honoríficos (-san, -kun, -nim)</span><select data-est="honorificos">${ops([["", "A IA decide"], ["manter", "Manter"], ["adaptar", "Trocar pelo tom ou por um tratamento"]], o.estilo.honorificos)}</select></label>
        <label class="campo"><span>Recado para a IA</span><textarea data-est="recado" rows="2" maxlength="600" placeholder="Ex.: sem palavrão; a Mika fala gíria">${esc(o.estilo.recado || "")}</textarea></label>
        <div class="linha mu peq">${o.correcoes ? `<span>Você corrigiu ${o.correcoes} ${o.correcoes === 1 ? "tradução" : "traduções"}. A IA aprende com as últimas.</span><span class="espaco"></span><button class="btn peq fant" id="bCorr">Ver</button>` : "<span>As correções que você fizer no editor viram exemplo para a IA.</span>"}</div></div>
      <div data-painel="glos" hidden><div class="cab"><span class="mu peq">Nomes e termos fixos, enviados à IA em todo capítulo.</span><span class="espaco"></span><button class="btn peq" id="gAdd">${ICO.mais}Adicionar</button>
          <button class="btn ico peq fant" id="gMais" title="Glossário em planilha" aria-label="Glossário em planilha">${ICO.pontos}</button></div>
        <div id="glos"></div><button class="btn peq pri" id="gSalvar" style="margin-top:8px" hidden>Salvar glossário</button></div>
    </div></div></div></div>`;
  ligarTema();
  const aba = (a) => { sessionStorage.setItem("kuroko.aba", a); $$("[data-aba]").forEach((b) => b.classList.toggle("on", b.dataset.aba === a)); $$("[data-painel]").forEach((p) => (p.hidden = p.dataset.painel !== a)); };
  $$("[data-aba]").forEach((b) => (b.onclick = () => aba(b.dataset.aba))); aba(sessionStorage.getItem("kuroko.aba") || "estilo");
  // glossário
  let glos = o.glossario.map((g) => ({ ...g, pt: g.pt || g.translation || "" }));
  const pintaGlos = () => {
    $("#glos").innerHTML = glos.length ? glos.map((g, i) => `<div class="linha" style="margin-bottom:6px"><input type="text" value="${esc(g.term)}" data-i="${i}" data-k="term" placeholder="Original">
      <input type="text" value="${esc(g.pt)}" data-i="${i}" data-k="pt" placeholder="Tradução"><button class="btn ico peq fant perigo" data-rm="${i}" title="Remover">${ICO.fechar}</button></div>`).join("") : '<div class="mu peq">Vazio. A IA vai sugerindo termos a cada capítulo.</div>';
    $$("#glos input").forEach((inp) => inp.addEventListener("input", () => { glos[inp.dataset.i][inp.dataset.k] = inp.value; $("#gSalvar").hidden = false; }));
    $$("#glos [data-rm]").forEach((b) => b.addEventListener("click", () => { glos.splice(+b.dataset.rm, 1); $("#gSalvar").hidden = false; pintaGlos(); }));
  };
  pintaGlos();
  $("#gAdd").onclick = () => { glos.push({ term: "", pt: "" }); pintaGlos(); $("#gSalvar").hidden = false; $$("#glos input").at(-2)?.focus(); };
  let salvo = glos.map((g) => ({ ...g }));
  $("#gSalvar").onclick = async () => {
    try {
      await api(`/api/obras/${enc(id)}/glossario`, { method: "PUT", body: glos }); $("#gSalvar").hidden = true; aviso("Glossário salvo");
      const mudou = glos.flatMap((g) => { const v = salvo.find((x) => x.term === g.term); return v?.pt && g.pt && v.pt !== g.pt ? [{ term: g.term, de: v.pt, para: g.pt }] : []; });
      salvo = glos.map((g) => ({ ...g }));
      for (const t of mudou) { const r = await trocarTermo(id, t); if (r?.jobs.length) { aviso(`Trocado em ${r.textos.length} texto(s)`); acompanhar(); } }
    } catch (e) { aviso(e.message, true); }
  };
  const leitorJapones = (r) => {
    const el = $("#jp"); if (!el) return;
    if (r.instalado && !r.estado) { el.remove(); return aviso("Leitor de japonês instalado"); }
    const indo = r.estado === "instalando";
    el.innerHTML = `<div class="linha"><div style="flex:1"><b>${indo ? "Instalando o leitor de japonês..." : "Falta o leitor de japonês"}</b>
      <div class="mu peq" style="overflow-wrap:anywhere">${indo ? esc(r.linha) : r.estado === "erro" ? `Não deu certo: ${esc(r.linha)}` : "Baixa cerca de 650 MB, uma vez só: parte agora, parte na primeira leitura. Reserve 2,5 GB livres."}</div></div>
      ${indo ? "" : `<button class="btn pri" id="jpI">${r.estado === "erro" ? "Tentar de novo" : "Instalar"}</button>`}</div>`;
    if (indo) setTimeout(async () => { if ($("#jp") === el) leitorJapones(await api("/api/japones").catch(() => r)); }, 1500);
    else $("#jpI").onclick = async () => { try { leitorJapones(await api("/api/japones", { method: "POST" })); } catch (e) { aviso(e.message, true); } };
  };
  if (!jp.instalado) leitorJapones(jp);
  // estilo: salvo a cada mudança
  $$("[data-est]").forEach((c) => (c.onchange = async () => {
    try { await api(`/api/obras/${enc(id)}/estilo`, { method: "PUT", body: Object.fromEntries($$("[data-est]").map((x) => [x.dataset.est, x.value])) }); aviso("Estilo salvo. Vale para o que for traduzido daqui para a frente"); }
    catch (e) { aviso(e.message, true); }
  }));
  $("#bCorr") && ($("#bCorr").onclick = async () => {
    const cs = await api(`/api/obras/${enc(id)}/correcoes`);
    modal(`<h2>O que a IA recebe como exemplo</h2><div class="rolagem">${cs.map((c) => `<div class="mudanca" style="grid-template-columns:1fr"><div><div class="mu peq">${esc(c.original)}</div><del>${esc(c.ia)}</del><div>${esc(c.voce)}</div></div></div>`).join("")}</div>
      <div class="rodape"><button class="btn" id="cX">Fechar</button></div>`, (j) => ($("#cX", j).onclick = fecharModal));
  });
  const trazerGlos = async () => {
    const [f] = await escolherArquivos(false, ".csv,.docx"); if (!f) return;
    const fd = new FormData(); fd.append("arquivo", f);
    try {
      let novos = 0, mudados = 0;
      (await api(`/api/obras/${enc(id)}/glossario/ler`, { method: "POST", body: fd })).termos.forEach((t) => {
        const g = glos.find((x) => x.term.trim().toLowerCase() === t.term.toLowerCase());
        if (!g) { glos.push(t); novos++; } else if (t.pt && g.pt !== t.pt) { g.pt = t.pt; mudados++; }
      });
      if (!novos && !mudados) return aviso("O glossário já estava igual ao arquivo");
      pintaGlos(); $("#gSalvar").hidden = false; aviso(`${novos} termo(s) novo(s), ${mudados} mudado(s). Confira e salve.`);
    } catch (e) { aviso(e.message, true); }
  };
  $("#gMais").onclick = (e) => { const r = e.currentTarget.getBoundingClientRect(); menu(r.right - 190, r.bottom + 6, [["Baixar planilha (CSV)", () => (location.href = `/api/obras/${enc(id)}/glossario.csv`), false, "baixar"], ["Trazer de uma planilha…", trazerGlos, false, "trazer"]]); };
  // obra
  $("#bObra").onclick = (e) => { const r = e.currentTarget.getBoundingClientRect(); menu(r.right - 180, r.bottom + 6, [["Abrir a pasta", () => abrirPasta(id), false, "pasta"], ["Pasta de exportação…", () => pedirPasta(o), false, "exportar"], ["Mudar o nome…", () => renomearObra(o), false, "lapis"], ["Mudar o formato…", () => mudarFormato(o), false, "formato"], ["Apagar a obra…", () => apagarObra(o), true, "apagar"]]); };
  // capítulos
  const soEsta = { id: o.id, nome: o.nome }, semSoltar = soltarNaTela(soEsta); $("#bAdd").onclick = () => importar(soEsta); ligarArea($("#app"), soEsta);
  // limite do plano: conferido ao abrir, ao trocar de IA e depois das chamadas de uma tradução
  let limite = null, visto = 0;
  const verUso = async (p = $("#provSel")?.value) => {
    if (!p || !$("#uso")) return; visto = Date.now(); const u = await api(`/api/uso/${p}`).catch(() => null); if (!$("#uso") || n !== rotaN) return;
    limite = u; $("#uso").innerHTML = u?.linhas.length ? medidores(u) : "";
  };
  const selec = () => $$(".selc").filter((c) => c.checked).map((c) => c.value);
  let pedido = 0;
  const estimar = async () => {
    const caps = selec(), el = $("#est"), k = ++pedido; if (!el || !prontos.length) return;
    if (!caps.length) return void (el.textContent = "");
    try { const e = await api(`/api/obras/${enc(id)}/estimar`, { method: "POST", body: { capitulos: caps, provedor: $("#provSel").value } }); if (k === pedido) { el.textContent = previsao(e); el.title = e.tipo === "api" ? (e.medido ? "Pela média do que você já gastou com este modelo" : "Pela média de tokens por página") : ""; } }
    catch { el.textContent = ""; }
  };
  $("#todos") && ($("#todos").onchange = (e) => { $$(".selc").forEach((c) => (c.checked = e.target.checked)); estimar(); });
  $("#provSel") && ($("#provSel").onchange = () => { estimar(); $("#uso").innerHTML = ""; limite = null; verUso(); }); if (prontos.length) verUso();
  const apagarCap = async (c) => {
    if (await perguntar(`Apagar o capítulo ${esc(c.slice(3))}?`, "As páginas, as traduções e as edições dele somem. Não dá para desfazer.", [["ok", "Apagar", "perigo"]]) !== "ok") return;
    try { await api(`/api/obras/${enc(id)}/capitulos/${c}`, { method: "DELETE" }); rota(); } catch (e) { aviso(e.message, true); }
  };
  const aprovar = async (caps) => {
    const cs = o.capitulos.filter((c) => caps.includes(c.id) && c.textos), duvida = cs.reduce((n, c) => n + c.revisar, 0); if (!cs.length) return aviso("Traduza antes de aprovar", true);
    if (duvida && await perguntar(cs.length === 1 ? `Aprovar o capítulo ${esc(cs[0].numero)}?` : `Aprovar ${cs.length} capítulos?`, `${duvida === 1 ? "Há 1 texto" : `Há ${duvida} textos`} para revisar. Ao aprovar, ${duvida === 1 ? "ele sai" : "eles saem"} da fila como ${duvida === 1 ? "está" : "estão"}.`, [["ok", "Aprovar", "pri"]]) !== "ok") return;
    try { for (const c of cs) await api(`/api/obras/${enc(id)}/cap/${c.id}/aprovar`, { method: "POST", body: {} }); aviso(cs.length === 1 ? "Capítulo aprovado" : `${cs.length} capítulos aprovados`); } catch (e) { aviso(e.message, true); }
    rota();
  };
  const traduzir = async (capitulos, reler = false) => {
    if (!capitulos.length) return aviso("Marque ao menos um capítulo", true);
    const cheio = limite?.linhas.filter((l) => l.usado >= 90).sort((a, b) => b.usado - a.usado)[0];
    if (cheio && await perguntar("O limite do seu plano está perto do fim", `${medidores({ linhas: [cheio] })}<br>Se ele acabar no meio, o que já foi traduzido fica guardado e dá para continuar depois.`, [["ok", "Traduzir assim mesmo", "pri"]]) !== "ok") return;
    try { await api(`/api/obras/${enc(id)}/traduzir`, { method: "POST", body: { capitulos, provedor: $("#provSel").value, reler } }); aviso("Na fila"); acompanhar(); verAndando(); $("#filaC").scrollIntoView({ block: "nearest" }); }
    catch (e) { aviso(e.message, true); }
  };
  const redesenhar = async (c) => {
    try { await api(`/api/obras/${enc(id)}/cap/${c}/renderizar`, { method: "POST", body: {} }); aviso("Na fila"); acompanhar(); verAndando(); } catch (e) { aviso(e.message, true); }
  };
  const aprovados = () => o.capitulos.filter((c) => c.etapa === "aprovado").map((c) => c.id);
  const exportar = async (caps) => {
    const cs = o.capitulos.filter((c) => caps.includes(c.id)); if (!cs.length) return aviso("Nenhum capítulo para exportar", true);
    if (lote?.ativo) return aviso("Espere a exportação atual terminar", true);
    if (!o.destino && !(await pedirPasta(o))) return;
    exportarLote(o, cs);
  };
  pintaLote(o.id);
  const pintaCaps = () => {
    const el = $("#caps"); if (!el) return; if (el.children.length) marcados = new Set(selec()); el.innerHTML = linhas();
    $$("[data-ir]", el).forEach((tr) => tr.addEventListener("click", (e) => { if (!e.target.closest("a,button,input")) location.hash = tr.dataset.ir; }));
    $$(".selc", el).forEach((c) => (c.onchange = estimar)); $$("[data-trad]", el).forEach((b) => (b.onclick = () => traduzir([b.dataset.trad])));
    $$("[data-mais]", el).forEach((b) => (b.onclick = () => { const r = b.getBoundingClientRect(), c = o.capitulos.find((x) => x.id === b.dataset.mais), ir = (x) => () => (location.hash = `#/obra/${enc(o.id)}/cap/${c.id}${x}`); menu(r.right - 190, r.bottom + 6, [["Abrir no editor", ir(""), false, "lapis"],
      ...(c.textos ? [["Aprovar o capítulo", () => aprovar([c.id]), false, "certo"], ["Exportar…", ir("/exportar"), false, "exportar"], ["Enviar para a pasta", () => exportar([c.id]), false, "pasta"], ["Redesenhar sem IA", () => redesenhar(c.id), false, "atualizar"]] : []), ["Apagar o capítulo…", () => apagarCap(c.id), true, "apagar"]]); }));
  };
  pintaCaps(); estimar();
  $("#bTrad") && ($("#bTrad").onclick = () => traduzir(selec()));
  $("#bSel") && ($("#bSel").onclick = (e) => { const r = e.currentTarget.getBoundingClientRect(); menu(r.right - 230, r.bottom + 6, [["Aprovar selecionados", () => aprovar(selec()), false, "certo"], ["Exportar selecionados", () => exportar(selec()), false, "exportar"],
    [`Exportar aprovados (${aprovados().length})`, () => exportar(aprovados()), false, "exportar"], ...(prontos.length ? [["Ler as páginas de novo e traduzir", () => traduzir(selec(), true), false, "atualizar"]] : [])]); });
  // fila
  let ultimo = "";
  const acompanhar = async () => {
    const js = (await api("/api/jobs")).filter((j) => j.obra === o.id).slice(-4).reverse();
    const ativos = js.some((j) => ["rodando", "na fila"].includes(j.estado));
    const abertos = new Set($$("#fila details[open]").map((d) => d.dataset.reg));
    $("#filaC").hidden = !js.length; $("#fila").innerHTML = js.length ? js.map((j) => {
      const ativo = ["rodando", "na fila"].includes(j.estado), falta = j.estado === "concluído" && j.aviso;
      const cor = falta ? "av" : { "concluído": "ok", erro: "er", cancelado: "", rodando: "ac", "na fila": "", interrompido: "av", pausado: "av" }[j.estado];
      return `<div style="margin-bottom:14px"><div class="linha"><b>${j.tipo === "redesenhar" ? "Redesenhar" : "Traduzir"} ${capsDe(j)}</b>
        <span class="tag ${cor}">${falta ? "faltou texto" : j.estado === "pausado" ? "limite da IA" : j.estado}</span><span class="mu peq">${esc((sis.provedores.find((p) => p.id === j.provedor) || {}).nome || j.provedor)} · ${duracao(j.segundos)}${j.usd ? ` · custou ${dolar(j.usd).replace("cerca de ", "")}` : ""}</span><span class="espaco"></span>
        ${ativo ? `<b class="pct">${j.pct}%</b><button class="btn peq perigo" data-cancel="${j.id}">Cancelar</button>` : j.estado === "pausado" ? "" : j.estado !== "concluído" || falta ? `<button class="btn peq" data-retomar="${j.id}">${falta ? "Pedir o que faltou" : j.estado === "erro" ? "Tentar de novo" : "Continuar"}</button>` : ""}
        ${j.estado === "concluído" ? `<a class="btn peq" href="#/obra/${enc(o.id)}/cap/${j.capitulos[0]}?modo=rev">${j.capitulos.length > 1 ? "Revisar o primeiro" : "Revisar"}</a>` : ""}</div>
        ${ativo ? `<div class="barra" style="margin-top:6px"><i style="width:${j.pct}%"></i></div>${passos(j)}` : j.estado === "pausado" ? cartaoLimite(j) : j.estado === "erro" ? `<div class="erro-txt">${esc(j.etapa)}</div>` : falta ? `<div class="alerta-txt">${esc(j.aviso)}</div>` : ""}
        ${j.trocas.length ? `<div class="mu peq">O limite acabou e a IA foi trocada: ${esc(j.trocas.join(", "))}</div>` : ""}
        <details data-reg="${j.id}" ${abertos.has(j.id) ? "open" : ""}><summary class="mu peq" style="cursor:pointer">Registro</summary><div class="log mono">${esc(j.log.join("\n"))}</div></details></div>`;
    }).join("") : "";
    $$("[data-cancel]").forEach((b) => (b.onclick = async () => { await api(`/api/jobs/${b.dataset.cancel}/cancelar`, { method: "POST" }); acompanhar(); }));
    $$("[data-retomar]").forEach((b) => (b.onclick = async () => {
      try { await api(`/api/jobs/${b.dataset.retomar}/retomar`, { method: "POST" }); } catch (e) { aviso(e.message, true); }
      clearTimeout(acompanhar.t); acompanhar();
    }));
    ligarLimite(js, sis, () => { clearTimeout(acompanhar.t); acompanhar(); verAndando(); });
    const assin = js.map((j) => j.id + j.estado + j.feitos).join();
    if (assin !== ultimo) {                                  // um capítulo ficou pronto ou começou: só a lista muda
      andam = js.filter((j) => ["rodando", "na fila"].includes(j.estado));
      if (ultimo && ativos) { const nv = await api(`/api/obras/${enc(id)}`).catch(() => null); if (n !== rotaN) return; if (nv) o.capitulos = nv.capitulos; }
      if (ativos) pintaCaps();
    }
    if (ultimo && assin !== ultimo && !ativos) { ultimo = assin; return rota(); }
    ultimo = assin;
    if (ativos) { if (Date.now() - visto > 46000) verUso(js.find((j) => j.estado === "rodando")?.provedor); acompanhar.t = setTimeout(acompanhar, 1500); }
    else if (js.some((j) => j.estado === "pausado") && !$(".menu")) acompanhar.t = setTimeout(acompanhar, 5000);
  };
  acompanhar();
  limpar = () => { semSoltar(); clearTimeout(acompanhar.t); };
}
// pasta de exportação de uma obra. Devolve true se ficou definida
async function pedirPasta(o) {
  let ok = false; const so = !!o.pasta_exportar;
  await new Promise((fim) => modal(`<h2>Pasta de exportação</h2><div class="campo"><span>Enviar os capítulos prontos para</span>${campoPasta("oExp", o.pasta_exportar || "", o.destino || "Ex.: D:\\Mangás ou \\\\servidor\\obras")}</div>
    <div class="campo"><span>Usar esta pasta</span><select id="oOnde">${ops([["obra", "Só nesta obra"], ["geral", "Em todas as obras, uma subpasta para cada"]], so || o.destino ? "obra" : "geral")}</select></div>
    <div class="rodape">${so ? '<button class="btn" id="oTira">Usar a pasta geral</button><span class="espaco"></span>' : ""}<button class="btn" id="oX">Cancelar</button><button class="btn pri" id="oS">Salvar</button></div>`, (j) => {
    ligarPasta("oExp");
    const salvar = async (pasta, geral) => {
      try {
        if (geral) await api("/api/config", { method: "POST", body: { pasta_exportar: pasta } });
        const r = await api(`/api/obras/${enc(o.id)}/pasta-exportar`, { method: "PUT", body: { pasta: geral ? "" : pasta } });
        o.pasta_exportar = r.pasta; o.destino = r.destino; ok = !!r.destino; fecharModal(); aviso(r.destino ? "Pasta salva" : "Sem pasta de exportação");
      } catch (e) { aviso(e.message, true); }
    };
    $("#oX", j).onclick = fecharModal; $("#oTira", j) && ($("#oTira", j).onclick = () => salvar("", false));
    $("#oS", j).onclick = () => { const v = $("#oExp", j).value.trim(); v ? salvar(v, $("#oOnde", j).value === "geral") : aviso("Escolha uma pasta", true); };
  }, fim));
  return ok;
}
// exportação de vários capítulos: segue em segundo plano, mesmo mudando de tela
let lote = null;
const pausa = (ms) => new Promise((ok) => setTimeout(ok, ms));
async function emDia(obra, cap, parou = () => false) {
  for (;;) {
    if (parou()) throw new Error("exportação parada");
    const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/arquivos`, { method: "POST" });
    if (r.ocupado) { await pausa(3000); continue; }
    if (!r.job) return;
    let j = r.job; while (["rodando", "na fila"].includes(j.estado)) { await pausa(1200); j = await api(`/api/jobs/${j.id}`); }
    if (j.estado !== "concluído") throw new Error(j.etapa || "não deu para gerar os arquivos");
  }
}
async function exportarLote(o, cs) {
  lote = { obra: o.id, destino: o.destino, ativo: true, parar: false, caps: cs.map((c) => ({ id: c.id, numero: c.numero, falta: !c.textos, estado: "" })) };
  for (const c of lote.caps) {
    if (lote.parar) break;
    if (c.falta) { c.estado = "erro"; c.texto = "ainda não foi traduzido"; continue; }
    c.estado = "indo"; pintaLote();
    try { await emDia(o.id, c.id, () => lote.parar); const r = await api(`/api/obras/${enc(o.id)}/cap/${c.id}/entregar`, { method: "POST", body: { tipos: pref("tipos") } }); c.estado = "ok"; c.texto = r.arquivos.join(", "); lote.destino = r.pasta; }
    catch (e) { c.estado = "erro"; c.texto = e.message; }
  }
  lote.ativo = false; pintaLote(); const ok = lote.caps.filter((c) => c.estado === "ok").length, mal = lote.caps.filter((c) => c.estado === "erro").length;
  aviso(`${ok} ${ok === 1 ? "capítulo exportado" : "capítulos exportados"}${mal ? `, ${mal} com problema` : ""}`, !!mal);
}
function pintaLote(obra = lote?.obra) {
  const el = $("#expC"); if (!el || !lote || lote.obra !== obra || !location.hash.startsWith(`#/obra/${enc(obra)}`)) return;
  const feitos = lote.caps.filter((c) => ["ok", "erro"].includes(c.estado)).length; el.hidden = false;
  el.innerHTML = `<div class="cab"><h2>Exportação</h2><span class="mu peq">${feitos} de ${lote.caps.length}</span><span class="espaco"></span>${lote.ativo ? '<button class="btn peq" id="xPara">Parar</button>' : `<button class="btn peq" id="xAbre">${ICO.pasta}Abrir pasta</button><button class="btn ico peq fant" id="xFecha" title="Fechar" aria-label="Fechar">${ICO.fechar}</button>`}</div>
    <div class="barra"><i style="width:${Math.round(100 * feitos / lote.caps.length)}%"></i></div>
    ${lote.caps.filter((c) => c.estado).map((c) => `<div class="check"><span class="ponto ${{ ok: "ok", erro: "er" }[c.estado] || "av"}"></span><span style="flex:1;min-width:0;overflow-wrap:anywhere"><b>Cap. ${esc(c.numero)}</b> <span class="${c.estado === "erro" ? "erro-txt" : "mu"} peq">${esc(c.texto || "exportando")}</span></span></div>`).join("")}
    <div class="mu peq" style="margin-top:8px">Pasta: <span class="mono">${esc(lote.destino)}</span></div>`;
  $("#xPara") && ($("#xPara").onclick = (e) => { lote.parar = true; e.currentTarget.disabled = true; });
  $("#xAbre") && ($("#xAbre").onclick = () => abrirPasta(obra, true)); $("#xFecha") && ($("#xFecha").onclick = () => { lote = null; el.hidden = true; });
}
async function abrirPasta(obra, entregues = false) { const r = await api(`/api/obras/${enc(obra)}/abrir-pasta${entregues ? "?entregues=true" : ""}`, { method: "POST" }); if (!r.ok) aviso(`Abra manualmente: ${r.pasta}`, true); }

// ================================================================ EXPORTAR
async function telaExportar(obra, cap, n) {
  await saindo;                                              // a última edição do editor já está gravada
  let [ex, o, lic] = await Promise.all([api(`/api/obras/${enc(obra)}/cap/${cap}/exportar`), api(`/api/obras/${enc(obra)}`), api("/api/licenca")]);
  vigente(n);
  const c = o.capitulos.find((x) => x.id === cap);
  const tam = (b) => (b > 1e6 ? (b / 1e6).toFixed(1) + " MB" : Math.round(b / 1e3) + " KB");
  const okTodos = ex.checks.every((k) => k.ok);
  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <a href="#/obra/${enc(obra)}">${esc(o.nome)}</a> / <a href="#/obra/${enc(obra)}/cap/${cap}">Cap. ${esc(c.numero)}</a> / <b>Exportar</b>`) + `
    <div class="pagina"><div class="miolo estreito">
      ${okTodos ? "" : `<div class="cartao"><div class="cab"><h2>Antes de publicar</h2><span class="espaco"></span><a class="btn peq" href="#/obra/${enc(obra)}/cap/${cap}">Voltar ao editor</a></div>
        ${ex.checks.filter((k) => !k.ok).map((k) => `<div class="check"><span class="ponto av"></span><span style="flex:1">${esc(k.texto)}</span>${k.acao ? `<button class="btn peq" data-apr>Aprovar todas</button>` : k.modo ? `<a class="peq" href="#/obra/${enc(obra)}/cap/${cap}?modo=${k.modo}">${esc(k.detalhe)}</a>` : `<span class="mu peq">${esc(k.detalhe)}</span>`}</div>`).join("")}</div>`}
      <div class="cartao"><div class="cab"><h2>Arquivos</h2><span id="eEst" aria-live="polite"></span><span class="espaco"></span><button class="btn" id="eAbrir">${ICO.pasta}Abrir pasta</button></div>
        <div id="eArq"></div>
        ${ex.fatias.length && ex.traduzido ? `<h3>Fatiar para publicar</h3><div class="mu peq" style="margin-bottom:8px">O corte procura o espaço entre os quadros e não passa por cima de balão.</div>
          ${ex.fatias.map((f) => `<div class="check"><span style="flex:1"><b>${esc(f.nome)}</b> <span class="mu peq">${esc(f.texto)}</span></span><button class="btn peq" data-fatia="${f.id}">Gerar .zip</button></div>`).join("")}<div id="eFat" class="peq" style="margin-top:8px"></div>` : ""}
        <div class="mu peq" style="margin-top:10px">Pasta: <span class="mono">${esc(ex.pasta)}</span></div>
        ${ex.traduzido ? `<h3>Pasta de exportação</h3><div class="linha"><span class="mono peq" style="flex:1;min-width:0;overflow-wrap:anywhere" id="eDest">${esc(ex.destino || "Nenhuma escolhida")}</span><button class="btn peq fant" id="eMuda">Mudar…</button><button class="btn" id="eEnvia">${ICO.enviar}Enviar para a pasta</button></div><div class="mu peq" id="eFoi" aria-live="polite"></div>` : ""}
        <div id="eJob"></div></div>
      ${ex.traduzido ? '<div class="cartao" id="prova"></div>' : ""}
      ${ex.traduzido ? `<div class="cartao"><h2>Continuar em outro programa</h2>
        <div class="check"><span style="flex:1"><b>Páginas em PSD</b>${selo(lic)}<div class="mu peq">Photoshop ou Photopea. Cada fala é uma camada de texto editável; a limpeza e o original ficam separados.</div></span><button class="btn peq" id="ePsd">Gerar .zip</button></div>
        <div class="check"><span style="flex:1"><b>Roteiro</b><div class="mu peq">Original e tradução numa tabela, para revisar no Word ou na planilha e trazer de volta.</div></span>
          <a class="btn peq" href="/api/obras/${enc(obra)}/cap/${cap}/roteiro.docx">${ICO.baixar}Word</a><a class="btn peq" href="/api/obras/${enc(obra)}/cap/${cap}/roteiro.csv">${ICO.baixar}Planilha</a><button class="btn peq" id="eRot">${ICO.trazer}Trazer de volta…${selo(lic)}</button></div>
        <div id="eJob2"></div></div>` : ""}
      ${ex.credito ? `<div class="cartao"><h2>Crédito</h2><div class="peq">${esc(ex.credito)}</div><div class="mu peq" style="margin-top:6px">Lembre de manter o crédito e a licença ao publicar.</div></div>` : ""}
    </div></div>`;
  ligarTema();
  $("#eAbrir").onclick = () => abrirPasta(obra);
  const mudarPasta = async () => { const ok = await pedirPasta(o); if ($("#eDest")) $("#eDest").textContent = o.destino || "Nenhuma escolhida"; return ok; };
  if ($("#eMuda")) $("#eMuda").onclick = mudarPasta;
  if ($("#eEnvia")) $("#eEnvia").onclick = async (e) => {
    const b = e.currentTarget; if (!o.destino && !(await mudarPasta())) return; b.disabled = true;
    try { await emDia(obra, cap); const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/entregar`, { method: "POST", body: { tipos: pref("tipos") } }); aviso("Enviado para a pasta"); if ($("#eFoi")) $("#eFoi").textContent = `Enviado: ${r.arquivos.join(", ")}`; }
    catch (x) { aviso(x.message, true); }
    b.disabled = false;
  };
  $("[data-apr]") && ($("[data-apr]").onclick = async () => { try { await api(`/api/obras/${enc(obra)}/cap/${cap}/aprovar`, { method: "POST", body: {} }); rota(); } catch (e) { aviso(e.message, true); } });
  // CBZ e PDF acompanham as edições sozinhos: ao entrar aqui, o que ficou para trás é refeito (sem IA)
  const principal = (f) => f.tipo === "CBZ" || f.tipo === "PDF de prova";
  const pintaArq = (pronto) => {
    const fs = [...ex.arquivos].sort((a, b) => principal(b) - principal(a) || (b.tipo === "CBZ") - (a.tipo === "CBZ"));
    $("#eArq").innerHTML = fs.length ? `<table class="lista"><tbody>${fs.map((f) => `<tr><td><b>${esc(f.nome)}</b><div class="mu peq">${f.tipo} · ${tam(f.tamanho)} · ${quando(f.quando)}${f.desatualizado && !principal(f) ? ' · <span class="tag av">de antes das últimas edições, gere outra vez</span>' : ""}</div></td>
      <td style="text-align:right"><a class="btn peq ${f.tipo === "CBZ" ? "pri" : ""}" ${pronto || !principal(f) ? `href="/api/obras/${enc(obra)}/arquivo/${enc(f.nome)}"` : 'aria-disabled="true"'}>${ICO.baixar}Baixar</a></td></tr>`).join("")}
      <tr><td><b>Páginas em PNG</b><div class="mu peq">${ex.paginas} ${ex.paginas === 1 ? "imagem solta" : "imagens soltas"}</div></td>
      <td style="text-align:right"><a class="btn peq" ${pronto ? `href="/api/obras/${enc(obra)}/cap/${cap}/png.zip" download` : 'aria-disabled="true"'}>${ICO.baixar}Baixar .zip</a></td></tr></tbody></table>`
      : `<div class="vazio">${ex.traduzido ? "Gerando os arquivos" : `Este capítulo ainda não foi traduzido. <a href="#/obra/${enc(obra)}">Voltar à obra</a>`}</div>`;
  };
  const estado = (cl, t) => { if ($("#eEst")) $("#eEst").innerHTML = t ? `<span class="tag ${cl}">${t}</span>` : ""; };
  const porEmDia = async () => {
    estado("ac", "Aplicando as suas edições"); pintaArq(false);
    try {
      const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/arquivos`, { method: "POST" }); if (n !== rotaN) return;
      if (r.ocupado) { estado("av", "Esperando a tradução deste capítulo"); em = setTimeout(porEmDia, 3000); return; }
      if (r.job) return seguir(r.job, "#eJob", "Arquivos prontos");
      if (r.refeito) { const nv = await api(`/api/obras/${enc(obra)}/cap/${cap}/exportar`); if (n !== rotaN) return; ex = nv; }
      estado("ok", "Em dia"); pintaArq(true);
    } catch (e) { if (n !== rotaN) return; estado("er", "Não deu para atualizar"); pintaArq(true); $("#eJob").innerHTML = `<div class="linha erro-txt" style="margin-top:10px"><span style="flex:1">${esc(e.message)}</span><button class="btn peq" id="eDe">Tentar de novo</button></div>`; $("#eDe").onclick = () => { $("#eJob").innerHTML = ""; porEmDia(); }; }
  };
  let em; limpar = () => clearTimeout(em);
  $$("[data-fatia]").forEach((b) => (b.onclick = async () => {
    $$("[data-fatia]").forEach((x) => (x.disabled = true)); b.textContent = "Gerando…";
    try {
      const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/fatias/${b.dataset.fatia}`, { method: "POST" });
      if (r.avisos.length) await perguntar("Fatias prontas, com um aviso", `${r.imagens} imagens, ${tam(r.tamanho)}.<br><br>${r.avisos.map(esc).join("<br>")}`, [["ok", "Entendi", "pri"]], false); else aviso(`${r.imagens} imagens, ${tam(r.tamanho)}`);
      rota();
    } catch (e) { aviso(e.message, true); $$("[data-fatia]").forEach((x) => (x.disabled = false)); b.textContent = "Gerar .zip"; }
  }));
  const seguir = (j, onde, fim) => {
    const vig = async () => {
      j = await api(`/api/jobs/${j.id}`);
      $(onde).innerHTML = `<div class="barra" style="margin-top:12px"><i style="width:${j.pct}%"></i></div>${["rodando", "na fila"].includes(j.estado) ? passos(j) : ""}`;
      if (["rodando", "na fila"].includes(j.estado)) { vig.t = setTimeout(vig, 1200); return; }
      j.estado === "concluído" ? (aviso(fim), rota()) : aviso(j.estado === "pausado" ? `${j.etapa}. Na página da obra você espera ou troca de IA` : `Falhou: ${j.etapa}`, true);
    };
    vig(); limpar = () => clearTimeout(vig.t);
  };
  if ($("#prova")) cartaoProva(obra, cap, n, tam, lic);
  ex.traduzido ? porEmDia() : pintaArq(false);
  $("#ePsd") && ($("#ePsd").onclick = async (e) => {
    const b = e.currentTarget; if (!(await temPro("psd"))) return; b.disabled = true; b.textContent = "Gerando…"; b.title = "Leva cerca de um segundo por página";
    try { const r = await api(`/api/obras/${enc(obra)}/cap/${cap}/psd`, { method: "POST" }); aviso(`PSD pronto, ${tam(r.tamanho)}`); if (n === rotaN) rota(); }
    catch (x) { aviso(x.message, true); b.disabled = false; b.textContent = "Gerar .zip"; }
  });
  $("#eRot") && ($("#eRot").onclick = async () => {
    if (!lic.liberado) return void temPro("roteiro");            // sem espera: o seletor de arquivos exige um clique recente
    const [f] = await escolherArquivos(false, ".docx,.csv"); if (!f) return;
    const enviar = (aplicar) => { const fd = new FormData(); fd.append("arquivo", f); fd.append("aplicar", aplicar); return api(`/api/obras/${enc(obra)}/cap/${cap}/roteiro`, { method: "POST", body: fd }); };
    try {
      const r = await enviar(false), cod = (m) => `${+m.pagina} · ${m.rot}`;
      const fora = r.perdidas.length ? `<h3>Sem lugar na página (${r.perdidas.length})</h3><div class="mu peq">O texto original destas linhas não foi achado no capítulo. Elas ficam de fora.</div>
        ${r.perdidas.map((p) => `<div class="mudanca"><span class="mu peq">${esc(p.codigo)}</span><div>${esc(p.traducao)}</div></div>`).join("")}` : "";
      if (!r.mudam.length) return void modal(`<h2>Nada para mudar</h2><div>As traduções do arquivo são iguais às do capítulo.</div>${fora}<div class="rodape"><button class="btn" id="rX">Fechar</button></div>`, (j) => ($("#rX", j).onclick = fecharModal));
      modal(`<h2>${r.mudam.length} ${r.mudam.length === 1 ? "tradução muda" : "traduções mudam"}</h2><div class="rolagem">
        ${r.mudam.map((m) => `<div class="mudanca"><span class="mu peq">${cod(m)}</span><div><div class="mu peq">${esc(m.original)}</div>${m.antes ? `<del>${esc(m.antes)}</del>` : ""}<div>${esc(m.depois)}</div></div></div>`).join("")}${fora}</div>
        <div class="rodape"><button class="btn" id="rX">Cancelar</button><button class="btn pri" id="rA">Aplicar</button></div>`, (j) => {
        $("#rX", j).onclick = fecharModal;
        $("#rA", j).onclick = async () => { $("#rA", j).disabled = true; try { const x = await enviar(true); fecharModal(); if (x.job) seguir(x.job, "#eJob2", "Roteiro aplicado"); } catch (e) { fecharModal(); aviso(e.message, true); } };
      });
    } catch (e) { aviso(e.message, true); }
  });
}

// ---------------------------------------------------------------- prova para o cliente
async function cartaoProva(obra, cap, n, tam, lic) {
  const url = `/api/obras/${enc(obra)}/cap/${cap}/prova`; let p, t = 0;
  const resposta = (c) => {
    if (!c) return "";
    const [cl, nome] = { esperando: ["", "Esperando a resposta"], ajustes: ["av", "Pediu ajustes"], aprovado: ["ok", "Aprovou"] }[c.estado];
    return `<div class="check"><span style="flex:1"><span class="tag ${cl}">${nome}</span> <span class="mu peq">${c.nome ? `${esc(c.nome)} · ` : "prova feita em "}${esc(c.quando)}</span>
      ${c.recado ? `<div class="peq" style="margin-top:6px;white-space:pre-wrap;overflow-wrap:anywhere">${esc(c.recado)}</div>` : ""}
      ${c.estado === "aprovado" && c.mudou.length ? `<div class="peq" style="margin-top:6px;color:var(--warn)">${c.mudou.length === 1 ? "1 página mudou" : `${c.mudou.length} páginas mudaram`} depois da aprovação.</div>` : ""}</span>
      ${c.estado === "ajustes" ? `<a class="btn peq" href="#/obra/${enc(obra)}/cap/${cap}?modo=qc">Ver no editor</a>` : ""}</div>`;
  };
  const linkHtml = (l) => {
    if (!l) return `<button class="btn peq" id="pLink">${ICO.link}Criar link</button>`;
    if (l.estado === "erro") return `<button class="btn peq" id="pLink">Tentar de novo</button>`;
    return l.estado === "no ar" ? `<button class="btn peq" id="pFim">Encerrar</button>` : `<span class="mu peq">${l.estado === "baixando" ? `Baixando… ${l.pct}%` : "Abrindo o link…"}</span><button class="btn peq fant" id="pFim">Cancelar</button>`;
  };
  function pintar() {
    const l = p.link;
    $("#prova").innerHTML = `<div class="cab"><h2>Prova para o cliente</h2><span class="espaco"></span><button class="btn peq" id="pCola">${ICO.cliente}Colar resposta…</button></div>
      <div class="mu peq" style="margin-bottom:6px">O cliente comenta em cima da página e aprova, no celular ou no computador.</div>
      <div class="check"><span style="flex:1"><b>Arquivo</b><div class="mu peq">Funciona com o seu computador desligado. A resposta volta por mensagem.</div></span><button class="btn peq" id="pArq">${ICO.baixar}Gerar arquivo</button></div>
      ${p.disponivel ? `<div class="check"><span style="flex:1"><b>Link</b>${selo(lic)}<div class="mu peq">Vale enquanto o Kuroko estiver aberto. A resposta chega sozinha.</div>${l?.erro ? `<div class="peq" style="color:var(--err)">${esc(l.erro)}</div>` : ""}</span>${linkHtml(l)}</div>
        ${l?.url ? `<div class="linha" style="margin:4px 0 8px"><input id="pUrl" readonly value="${esc(l.url)}" class="mono" aria-label="Endereço da prova"><button class="btn pri" id="pCop">${ICO.copiar}Copiar</button><button class="btn" id="pAtu" title="Troca as páginas do link pelas de agora; o endereço continua o mesmo">Atualizar páginas</button></div>` : ""}` : ""}
      ${resposta(p.cliente)}`;
    $("#pArq").onclick = (e) => ocupar(e.currentTarget, "Gerando…", async () => { const r = await api(`${url}/arquivo`, { method: "POST" }); aviso(`Prova pronta, ${tam(r.tamanho)}`); location.href = `/api/obras/${enc(obra)}/arquivo/${enc(r.arquivo)}`; });
    $("#pCola").onclick = colar;
    if ($("#pLink")) $("#pLink").onclick = async (e) => {
      const b = e.currentTarget; if (!(await temPro("link"))) return;
      const ok = await perguntar("Criar link da prova?", `Quem tiver o link vê as páginas deste capítulo, e nada mais do seu computador.${p.instalado ? "" : `<br><br>Para isso o Kuroko baixa uma vez o <b>cloudflared</b> (${p.mb} MB), programa gratuito da Cloudflare. O serviço não garante ficar sempre no ar; para prazos longos, prefira o arquivo.`}`, [["ok", p.instalado ? "Criar" : "Baixar e criar", "pri"]]);
      if (ok) ocupar(b, "Preparando…", () => api(`${url}/link`, { method: "POST" }));
    };
    if ($("#pFim")) $("#pFim").onclick = (e) => ocupar(e.currentTarget, "Encerrando…", () => api(`${url}/link`, { method: "DELETE" }));
    if ($("#pCop")) $("#pCop").onclick = async () => { try { await navigator.clipboard.writeText(p.link.url); } catch (e) { $("#pUrl").select(); document.execCommand("copy"); } aviso("Link copiado"); };
    if ($("#pAtu")) $("#pAtu").onclick = (e) => ocupar(e.currentTarget, "Atualizando…", async () => { await api(`${url}/link`, { method: "POST" }); aviso("O link já mostra as páginas de agora"); });
  }
  async function ocupar(b, txt, fn) {
    const antes = b.innerHTML; b.disabled = true; b.textContent = txt;
    try { await fn(); } catch (e) { aviso(e.message, true); }
    b.disabled = false; b.innerHTML = antes; if (n === rotaN) ver();
  }
  const chegou = (r) => `${r.nome || "O cliente"} ${r.estado === "aprovado" ? "aprovou o capítulo" : `pediu ajustes${r.novos ? `: ${r.novos} ${r.novos === 1 ? "comentário" : "comentários"}` : ""}`}${r.perdidos ? `. ${r.perdidos} em página que não existe mais` : ""}`;
  function colar() {
    modal(`<h2>Colar a resposta do cliente</h2><textarea id="cT" rows="7" style="width:100%" placeholder="Cole aqui a mensagem inteira que o cliente mandou"></textarea><div class="rodape"><button class="btn" id="cX">Cancelar</button><button class="btn pri" id="cA">Receber</button></div>`, (j) => {
      $("#cX", j).onclick = fecharModal;
      $("#cA", j).onclick = async () => { try { const r = await api(`${url}/resposta`, { method: "POST", body: { texto: $("#cT", j).value } }); fecharModal(); aviso(chegou(r)); rota(); } catch (e) { aviso(e.message, true); } };
    });
  }
  async function ver() {
    clearTimeout(t); const antes = p?.link?.respostas, d = await api(url).catch(() => null); if (n !== rotaN) return;
    if (d) {
      if (d.link && antes != null && d.link.respostas > antes) { aviso(chegou(d.link.ultima)); return rota(); }
      const mudou = JSON.stringify(d) !== JSON.stringify(p); p = d; if (mudou) pintar();
    }
    if (p?.link) t = setTimeout(ver, ["no ar", "erro"].includes(p.link.estado) ? 5000 : 700);
  }
  ver();
}

rota();
