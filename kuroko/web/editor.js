// Editor do capítulo: rolagem contínua das páginas, 4 modos por papel, edição direta sobre a imagem.
// Toda edição é gravada na hora e a página é redesenhada pelo servidor; o que aparece aqui é a página final.
import { $, $$, esc, enc, ESTADOS, api, aviso, modal, fecharModal, perguntar, menu, escolherArquivos, trocarTermo, ligarTema, trocarTema, topo, ICO, pref, emCss } from "./comum.js";
import { criarPalco } from "./palco.js";
import { alternarAuditoria } from "./auditoria.js";

const MODOS = [["trad", "Tradução"], ["rev", "Revisão"], ["let", "Letreiramento"], ["qc", "QC"]];
const DESENHO = ["translation", "short", "action", "font", "quadro", "desl", "giro", "tamanho", "cor", "borda", "modo", "caixa"];
const PRONTOS = ["revisado", "aprovado"];

export let saindo = Promise.resolve();      // gravação que ainda corre depois de sair do editor
export async function telaEditor(obra, cap, vigente) {
  const base = `/api/obras/${enc(obra)}/cap/${cap}`;
  const [dados, fontes] = await Promise.all([api(base), api("/api/fontes")]);
  vigente();
  const st = { d: dados, pag: 0, sel: null, multi: new Set(), modo: pref("abrir") !== "ultimo" ? pref("abrir") : localStorage.getItem("kuroko.modo") || "trad", vista: "trad", filtro: "todos",
    zoom: dados.formato === "tira" ? "largura" : "ajustar", ferr: "sel", pinc: { modo: "apagar", r: 14, cor: "#ffffff" }, caixas: pref("caixas") === "sim", filaRev: true,
    sujo: false, salvando: 0, desenhando: false, lendo: false, segurando: false, job: null, qcSel: null };
  const pq = () => st.d.paginas[st.pag];
  const kDe = (pg) => st.d.paginas.findIndex((p) => p.id === pg);
  const itemDe = (pg, id) => st.d.paginas[kDe(pg)]?.itens.find((i) => i.id === id);
  const itemSel = () => pq()?.itens.find((i) => i.id === st.sel);
  const h = new URLSearchParams(location.hash.split("?")[1] || "");
  if (h.get("modo") && MODOS.some(([k]) => k === h.get("modo"))) st.modo = h.get("modo");
  // a vista de cada modo: a fixada em Ajustes ou a última usada ali
  const guardaVista = (m) => `kuroko.vista.${m === "rev" ? "rev" : "outros"}`;
  const vistaDe = (m) => { const v = pref(m === "rev" ? "vista_rev" : "vista"); return v === "ultima" ? localStorage.getItem(guardaVista(m)) || "trad" : v; };
  st.vista = vistaDe(st.modo);
  if (h.get("p")) st.pag = Math.max(0, kDe(h.get("p")));
  const tira = st.d.formato === "tira";

  const btn = (id, ico, dica) => `<button class="btn ico fant" id="${id}" title="${dica}" aria-label="${dica}">${ICO[ico]}</button>`;
  $("#app").innerHTML = topo(`<a href="#/">Início</a> / <a href="#/obra/${enc(obra)}">${esc(st.d.nome)}</a> / <b>Cap. ${esc(st.d.numero)}</b>`,
    `<div class="seg" id="modos">${MODOS.map(([k, n], i) => `<button data-m="${k}" title="${n} (${i + 1})">${ICO[{ trad: "traduzir", rev: "revisar", let: "letras", qc: "qc" }[k]]}<span>${n}</span></button>`).join("")}</div>
     <a class="btn pri" href="#/obra/${enc(obra)}/cap/${cap}/exportar">${ICO.exportar}Exportar</a>
     <button class="btn ico fant" id="bAjuda" title="Atalhos (?)" aria-label="Atalhos">${ICO.ajuda}</button>`) + `
    <div class="editor" id="ed">
      <aside class="lateral">
        <div class="filtros"><div class="seg" id="filtro" style="width:100%"></div></div>
        <div class="roteiro" id="roteiro"></div>
        <div class="pe-fila" id="peFila"><button class="btn" id="bTudo" title="Aprova todas as páginas de uma vez">${ICO.certo}Aprovar tudo</button></div>
        <div class="paginas-min" id="miniaturas"></div>
      </aside>
      <section class="centro" id="centro">
        <div class="ferramentas">
          <div class="grupo" id="ferrs">${btn("fSel", "sel", "Selecionar e mover (V)")}${btn("fNova", "nova", "Nova caixa de texto: arraste sobre a página (N)")}${btn("fPinc", "pincel", "Pincel de limpeza (P)")}</div>
          <div class="grupo">${btn("bDesf", "desfazer", "Desfazer")}${btn("bRef", "refazer", "Refazer")}</div>
          <div class="seg" id="vista"><button data-v="orig" title="Página original">Original</button><button data-v="trad" title="Página traduzida (segure Espaço para ver o original)">Tradução</button><button data-v="lado" title="Original e tradução lado a lado">Lado a lado</button>${tira ? '<button data-v="cel" title="Episódio inteiro na largura de um celular (C)">Celular</button>' : ""}</div>
          <div class="grupo">${btn("zMenos", "menos", "Diminuir (Ctrl + roda do mouse)")}<button class="btn fant" id="zNum" title="Escolher o tamanho" style="width:58px;padding:0;justify-content:center"></button>${btn("zMais", "mais", "Aumentar (Ctrl + roda do mouse)")}${btn("bCaixas", "caixas", "Mostrar ou esconder as caixas (B)")}</div>
        </div>
        <div class="palco" id="palco" tabindex="-1"></div>
      </section>
      <aside class="direita" id="painel"></aside>
    </div>
    <footer class="status" id="status"></footer>`;
  ligarTema();

  const precisa = (i) => i.conferir;      // decidido no servidor (duvidas.py), com os motivos em i.motivos
  const acaoDe = (i) => i.editado.action ?? ("translation" in i.editado && i.acao === "pendente" ? "translate" : i.acao);
  const textoAtual = (i) => i.editado.translation ?? i.traducao;
  const curtaAtual = (i) => i.editado.short ?? ("translation" in i.editado ? "" : i.curta);
  const visiveis = () => pq().itens.filter((i) => st.filtro === "todos" || st.modo === "rev" || (st.filtro === "revisar" ? precisa(i) : i.sfx || i.tipo === "text_free"));

  // o palco cuida do que é desenhado e arrastado sobre as páginas (palco.js)
  const palco = criarPalco($("#palco"), st, {
    base, tira, precisa, acaoDe,
    selecionar: (k, id, somar) => (somar ? marcar(k, id) : irItem(k, id)),
    limparSelecao: () => { if (st.sel != null || st.multi.size) selecionar(null); },
    paginaVista: (k) => trocarPagina(k),
    mudar: async (k, i, mud) => { await salvar(st.d.paginas[k].id, i.id, mud); if (st.sel === i.id && st.modo === "let") pintaPainel(); },
    novaCaixa, pincelada, novoQC,
    abrirQC: (id) => { st.qcSel = id; pintaPainel(); },
    pegarCor: (c) => { st.pinc.cor = c; st.pinc.modo = "cor"; pintaPainel(); palco.cursor(); },
    zoomMudou: () => { $("#zNum").textContent = `${Math.round(palco.escala() * 100)}%`; flutuante(); }, rolou: () => flutuante(),
  });

  const pintaModos = () => { $$("#modos button").forEach((b) => b.classList.toggle("on", b.dataset.m === st.modo)); $("#ed").dataset.modo = st.modo; };
  const pintaSegs = () => {
    $("#peFila").hidden = st.modo !== "rev" || !st.d.paginas.some((p) => p.traduzida && !p.aprovada);
    $$("#vista button").forEach((b) => b.classList.toggle("on", b.dataset.v === st.vista));
    const nFila = st.d.paginas.reduce((n, p) => n + p.itens.filter(precisa).length, 0);
    const fs = st.modo === "rev" ? [["fila", `Fila${nFila ? ` (${nFila})` : ""}`, "O que conferir no capítulo inteiro"], ["pagina", "Página", "Todos os textos da página"]]
      : [["todos", "Todos", "Todos os textos da página"], ["revisar", "Atenção", "Só os que precisam de atenção"], ["sfx", "SFX", "Só onomatopeias"]];
    const on = st.modo === "rev" ? (st.filaRev ? "fila" : "pagina") : st.filtro;
    $("#filtro").innerHTML = fs.map(([f, n, dica]) => `<button data-f="${f}" title="${dica}" class="${f === on ? "on" : ""}">${n}</button>`).join("");
    for (const [id, f] of [["fSel", "sel"], ["fNova", "nova"], ["fPinc", "pincel"]]) $("#" + id).classList.toggle("on", st.ferr === f);
    $("#ferrs").hidden = ["rev", "qc"].includes(st.modo) || st.vista === "cel";
    $("#bCaixas").classList.toggle("on", st.caixas);
    const [d, r] = st.d.desfazer;
    $("#bDesf").disabled = !d; $("#bDesf").title = d ? `Desfazer: ${d} (Ctrl+Z)` : "Nada para desfazer";
    $("#bRef").disabled = !r; $("#bRef").title = r ? `Refazer: ${r} (Ctrl+Shift+Z)` : "Nada para refazer";
  };

  // ================================================================ lista de textos e miniaturas
  function pintaRoteiro() {
    const p = pq(), faltam = st.d.paginas.filter((x) => !x.lida || !x.traduzida), its = naFila() ? fila() : visiveis().map((i) => ({ k: st.pag, i }));
    let pagAntes = -1;
    $("#roteiro").innerHTML = its.length ? its.map(({ k, i }) => {
      const t = textoAtual(i), ac = acaoDe(i), tags = [], m = i.motivos.find((x) => x.grave) || i.motivos[0], sep = naFila() && k !== pagAntes ? `<div class="sep-pag">Página ${+st.d.paginas[k].id}</div>` : "";
      pagAntes = k;
      if (precisa(i) && m) tags.push(`<span class="tag ${m.grave ? "er" : "av"}" title="${esc(i.motivos.map((x) => x.texto).join("; "))}">${esc(m.texto)}</span>`);
      if (i.sfx) tags.push('<span class="tag">SFX</span>');
      if (PRONTOS.includes(i.estado)) tags.push(`<span class="tag ok">${ESTADOS[i.estado]}</span>`);
      if (i.comentarios.length) tags.push(`<span class="tag ac">💬 ${i.comentarios.length}</span>`);
      const fim = { keep: "(mantém o original)", limpar: "(só apaga o original)" }[ac];
      return sep + `<div class="fala ${k === st.pag && (i.id === st.sel || st.multi.has(i.id)) ? "sel" : ""}" data-k="${k}" data-id="${i.id}"><span class="n">${i.rot}</span><div style="min-width:0">
        <div class="o">${esc(i.editado.ocr_fixed ?? i.ocr) || "—"}</div><div class="t ${t || fim ? "" : "vaz"}">${fim ? `<span class="mu">${fim}</span>` : esc(t) || "sem tradução"}</div>
        ${tags.length ? `<div class="tags">${tags.join("")}</div>` : ""}</div></div>`;
    }).join("") : naFila() && p.lida ? '<div class="vazio-painel">Fila vazia.</div>' : `<div class="vazio-painel">${st.modo !== "rev" && st.filtro !== "todos" ? "Nada com esse filtro." : p.lida ? "Nenhum texto nesta página." : "Esta página ainda não foi traduzida."}
        ${!p.lida && st.filtro === "todos" ? `<br><br><button class="btn" id="bTradPag" title="Lê os textos e pede a tradução à IA escolhida nos Ajustes">${faltam.length > 1 ? `Traduzir as ${faltam.length} páginas que faltam` : "Traduzir esta página"}</button>` : ""}</div>`;
    $$("#roteiro .fala").forEach((f) => f.addEventListener("click", (e) => (e.shiftKey || e.ctrlKey || e.metaKey ? marcar(+f.dataset.k, +f.dataset.id) : irItem(+f.dataset.k, +f.dataset.id))));
    $("#bTradPag") && ($("#bTradPag").onclick = () => tarefa({ paginas: faltam.map((x) => x.id) }));
    $("#roteiro .sel")?.scrollIntoView({ block: "nearest" });
  }
  function pintaMiniaturas() {
    const cont = $("#miniaturas"), x = cont.scrollLeft;
    cont.innerHTML = st.d.paginas.map((p, k) => `<div class="mini ${k === st.pag ? "on" : ""}" data-k="${k}" draggable="true" title="Página ${p.id}. Arraste para mudar de lugar">
        <img loading="lazy" src="${base}/img/mini/${p.id}.png?v=${p.v0}" alt="Página ${p.id}" draggable="false">
        ${p.aprovada ? '<i class="ponto ok"></i>' : p.itens.some(precisa) ? '<i class="ponto av"></i>' : ""}<span>${+p.id}</span>
        <button class="mais" title="Opções da página" aria-label="Opções da página ${p.id}">${ICO.pontos}</button></div>`).join("")
      + `<button class="mini nova" id="bPag" title="Acrescentar páginas no fim" aria-label="Acrescentar páginas">${ICO.mais}</button>`;
    cont.scrollLeft = x;
    $$(".mini[data-k]", cont).forEach((m) => {
      const k = +m.dataset.k;
      m.onclick = () => irPagina(k); m.oncontextmenu = (e) => { e.preventDefault(); menuPagina(k, e.clientX, e.clientY); };
      $(".mais", m).onclick = (e) => { e.stopPropagation(); const r = m.getBoundingClientRect(); menuPagina(k, r.left, r.top - 170); };
      m.ondragstart = (e) => { e.dataTransfer.setData("text/kuroko", k); e.dataTransfer.effectAllowed = "move"; };
      m.ondragover = (e) => { if (!e.dataTransfer.types.includes("text/kuroko")) return; e.preventDefault(); const r = m.getBoundingClientRect(), d = e.clientX > r.left + r.width / 2; m.classList.toggle("dir", d); m.classList.toggle("esq", !d); };
      m.ondragleave = () => m.classList.remove("dir", "esq");
      m.ondrop = (e) => { e.preventDefault(); const de = +e.dataTransfer.getData("text/kuroko"), depois = m.classList.contains("dir"); m.classList.remove("dir", "esq"); moverPagina(de, k + (depois ? 1 : 0)); };
    });
    $("#bPag").onclick = () => acrescentar(st.d.paginas.length);
    marcarMini();
  }
  function marcarMini() {
    $$("#miniaturas .mini[data-k]").forEach((m) => m.classList.toggle("on", +m.dataset.k === st.pag));
    $("#miniaturas .on")?.scrollIntoView({ inline: "nearest", block: "nearest" });
  }

  // ================================================================ painel da direita
  function contexto(i) {
    const its = pq().itens, k = its.findIndex((x) => x.id === i.id);
    const lin = (x) => (x ? `<div class="contexto"><b>${x.rot}</b> ${esc(textoAtual(x) || x.ocr)}</div>` : "");
    return lin(its[k - 1]) + `<div class="contexto" style="border-color:var(--ac);color:var(--tx)"><b>${i.rot}</b> (este)</div>` + lin(its[k + 1]);
  }
  function glosDe(i) {
    const o = (i.ocr || "").toLowerCase();
    return st.d.glossario.filter((g) => g.term && o.includes(g.term.toLowerCase()));
  }
  const usa = (g, t) => t.toLowerCase().replace(/\s+/g, " ").includes((g.pt || g.translation || "").toLowerCase());
  // depois de editar: a pessoa trocou a tradução de um termo do glossário? Oferece levar para a obra toda
  const termosVistos = new Set();
  async function verTermo(pg, id) {
    const a = itemDe(pg, id), k = `${pg}#${id}|${a?.editado.translation}`;
    if (!a || a.editado.translation == null || termosVistos.has(k)) return;
    termosVistos.add(k); const s = await api(`${base}/itens/${pg}/${id}/termo`).catch(() => null);
    if (s && !termosVistos.has(`${s.term}|${s.para}`)) { st.sugestao = s; pintaSugestao(); }
  }
  function pintaSugestao() {
    const el = $("#sugestao"), s = st.sugestao; if (!el) return;
    el.innerHTML = s ? `<div class="sugestao"><div style="margin-bottom:8px"><b>${esc(s.term)}</b> era “${esc(s.de)}” e você escreveu “${esc(s.para)}”. Usar na obra toda?</div>
      <div class="linha"><button class="btn peq pri" id="sSim">Usar sempre</button><button class="btn peq" id="sNao">Só aqui</button></div></div>` : "";
    if (!s) return;
    const fim = () => { termosVistos.add(`${s.term}|${s.para}`); st.sugestao = null; pintaSugestao(); };
    $("#sNao").onclick = fim; $("#sSim").onclick = () => mudarTermo(s, fim);
  }
  async function mudarTermo(t, fim) {
    try {
      const r = await trocarTermo(obra, t); if (!r) return;
      st.d.glossario = r.glossario; fim && fim(); aviso(r.textos.length ? `Trocado em ${r.textos.length} texto(s)` : "Glossário atualizado");
      const j = r.jobs.find((x) => x.capitulos.includes(cap)); if (j) { st.job = j; vigiar(); }
      pintaPainel(); conferirFila();
    } catch (e) { aviso(e.message, true); }
  }
  function novoTermo(orig, trad) {
    const sel = (e) => (e ? e.value.slice(e.selectionStart, e.selectionEnd).trim() : "");
    modal(`<h2>Termo do glossário</h2><label class="campo"><span>Original</span><input type="text" id="tO" value="${esc(orig ?? sel($("#fOcr")))}"></label>
      <label class="campo"><span>Tradução</span><input type="text" id="tP" value="${esc(trad ?? sel($("#fTrad")))}"></label>
      <div class="rodape"><button class="btn" id="tC">Cancelar</button><button class="btn pri" id="tS">Salvar</button></div>`, (j) => {
      const ir = () => {
        const term = $("#tO", j).value.trim(), para = $("#tP", j).value.trim(); if (!term || !para) return aviso("Preencha os dois campos", true);
        const g = st.d.glossario.find((x) => x.term.trim().toLowerCase() === term.toLowerCase()), de = g ? g.pt || g.translation || "" : ""; fecharModal(); mudarTermo({ term, de: de === para ? "" : de, para });
      };
      $("#tC", j).onclick = fecharModal; $("#tS", j).onclick = ir; $$("input", j).forEach((c) => (c.onkeydown = (e) => { if (e.key === "Enter") ir(); }));
    });
  }
  const cabeca = (i) => `<div class="linha" style="margin-bottom:10px"><b>Texto ${i.rot}</b><span class="tag">${i.tipo === "text_bubble" ? "balão" : "fora do balão"}</span>
      ${i.sfx ? '<span class="tag">SFX</span>' : ""}<span class="espaco"></span><span class="tag ${PRONTOS.includes(i.estado) ? "ok" : ""}">${ESTADOS[i.estado] || i.estado}</span></div>`;

  function pintaPainel() {
    const el = $("#painel"), i = itemSel(), p = pq(); st.salvarAgora = null;
    if (st.modo === "qc") return painelQC(el, p);
    if (st.ferr === "pincel") return painelPincel(el, p);
    if (st.multi.size > 1) {
      el.innerHTML = `<b>${st.multi.size} caixas selecionadas</b><div class="mu peq" style="margin:8px 0 14px">Juntar transforma em uma só, com os textos em ordem.</div>
        <div class="linha"><button class="btn pri" id="mJ" title="Juntar (M)">Juntar</button><button class="btn perigo" id="mA" title="Apagar (Delete)">Apagar</button></div>`;
      $("#mJ").onclick = juntar; $("#mA").onclick = apagarCaixas; return;
    }
    if (!i && naFila() && pq().lida && !fila().length) return painelFilaVazia(el);
    if (!i) { el.innerHTML = `<div class="vazio-painel">${st.ferr === "nova" ? "Arraste sobre a página para marcar onde fica o texto." : "Selecione um texto na página ou na lista."}</div>`; return; }
    ({ trad: painelTraducao, rev: painelRevisao, let: painelLetras })[st.modo](el, i, p);
  }

  function painelTraducao(el, i, p) {
    const gl = glosDe(i), ac = acaoDe(i), id = i.id, pg = p.id, texto = ac === "translate" || ac === "pendente";
    el.innerHTML = `<div id="sugestao"></div>` + cabeca(i) + `
      <label class="campo"><span>Original</span><textarea id="fOcr" rows="2" title="Corrija se a leitura automática errou" placeholder="${st.lendo ? "Lendo o texto…" : ""}">${esc(i.editado.ocr_fixed ?? i.ocr)}</textarea></label>
      <label class="campo"><span>Tradução</span><textarea id="fTrad" rows="4" title="Enter quebra a linha no balão" ${texto ? "" : "disabled"}>${esc(textoAtual(i))}</textarea></label>
      <label class="campo"><span>Versão curta (só se a completa não couber)</span><input type="text" id="fCurta" value="${esc(curtaAtual(i))}" ${texto ? "" : "disabled"}></label>
      <label class="campo"><span>O que fazer</span><select id="fAcao"><option value="translate">Traduzir</option><option value="keep" ${ac === "keep" ? "selected" : ""}>Manter o original</option><option value="limpar" ${ac === "limpar" ? "selected" : ""}>Só apagar o original</option></select></label>
      <div class="linha" style="margin-bottom:14px"><button class="btn pri" id="fOk" title="Confirmar e ir para o próximo (Ctrl+Enter)">${ICO.visto}Confirmar</button>
        <button class="btn" id="fIA" title="Traduz só este texto com a IA escolhida nos Ajustes">${ICO.ia}${ac === "pendente" ? "Traduzir com a IA" : "Traduzir de novo"}</button></div>
      <div class="linha"><h3>Glossário</h3><span class="espaco"></span><button class="btn ico peq fant" id="fTermo" title="Guardar um termo no glossário. O que estiver selecionado nos campos já vem preenchido" aria-label="Guardar um termo no glossário">${ICO.mais}</button></div>
      ${gl.map((g) => `<div class="peq" style="margin-bottom:3px"><b>${esc(g.term)}</b> → ${esc(g.pt || g.translation || "")} ${texto && textoAtual(i) && !usa(g, textoAtual(i)) ? '<span class="tag av">não usado aqui</span>' : ""}</div>`).join("") || '<div class="peq mu">Nenhum termo neste texto.</div>'}
      <h3>Contexto</h3>${contexto(i)}
      ${i.nota_ia ? `<h3>Nota da IA</h3><div class="peq mu">${esc(i.nota_ia)}</div>` : ""}
      <h3>Nota interna</h3><textarea id="fNota" rows="2" placeholder="Visível só para a equipe">${esc(i.nota)}</textarea>`;
    const campos = { ocr: $("#fOcr"), trad: $("#fTrad"), curta: $("#fCurta"), nota: $("#fNota") };      // guardados: servem até depois de o painel mudar
    const tocados = new Set();
    const salvarCampos = async () => {
      clearTimeout(st.auto); const a = itemDe(pg, id), mud = {}; st.sujo = false;
      if (!a) return;
      if (tocados.has("ocr") && campos.ocr.value !== (a.editado.ocr_fixed ?? a.ocr)) mud.ocr_fixed = campos.ocr.value;
      if (tocados.has("trad") && campos.trad.value !== textoAtual(a)) mud.translation = campos.trad.value === a.traducao && a.traducao ? null : campos.trad.value;
      if (tocados.has("curta") && campos.curta.value !== curtaAtual(a)) mud.short = campos.curta.value || null;
      if (tocados.has("nota") && campos.nota.value !== a.nota) mud.nota = campos.nota.value;
      tocados.clear();
      if (Object.keys(mud).length) await salvar(pg, id, mud); else pintaStatus();
    };
    for (const [c, e] of Object.entries(campos)) e.addEventListener("input", () => { tocados.add(c); st.sujo = true; pintaStatus(); clearTimeout(st.auto); st.auto = setTimeout(salvarCampos, 700); });
    $("#fAcao").onchange = async (e) => { const v = e.target.value; await salvarCampos(); await salvar(pg, id, { action: v === "translate" && !["keep", "limpar"].includes(itemDe(pg, id).acao) ? null : v }); pintaPainel(); };
    pintaSugestao(); $("#fTermo").onmousedown = (e) => e.preventDefault(); $("#fTermo").onclick = () => novoTermo();      // não tira a seleção dos campos
    campos.trad.addEventListener("change", async () => { await salvarCampos(); verTermo(pg, id); });
    $("#fOk").onclick = async () => { await salvarCampos(); verTermo(pg, id); const a = itemDe(pg, id); if (a.estado === "rascunho") await salvar(pg, id, { estado: "traduzido" }); proximo(1, true); };
    $("#fIA").onclick = async () => {
      await salvarCampos();
      if ("translation" in itemDe(pg, id).editado && await perguntar("Traduzir de novo?", "A tradução que você escreveu neste texto será trocada pela da IA. Dá para desfazer.", [["ok", "Traduzir", "pri"]]) !== "ok") return;
      try { const r = await api(`${base}/caixas/${pg}/traduzir`, { method: "POST", body: { ids: [id] } }); aplicar(r); st.job = r.job; vigiar(); } catch (e) { aviso(e.message, true); }
    };
    st.salvarAgora = salvarCampos;
  }

  function painelRevisao(el, i, p) {
    const ia = i.traducao, atual = textoAtual(i), pg = p.id, id = i.id, ac = acaoDe(i), texto = ac === "translate" || ac === "pendente";
    const faz = (m) => (m.usar ? `<button class="btn peq" data-usar="${esc(m.usar)}">Usar esta</button>` : m.term ? `<button class="btn peq" data-term="${esc(m.term)}" data-pt="${esc(m.pt)}" title="Se quem está errado é o glossário">Mudar o glossário</button>` : "");
    el.innerHTML = cabeca(i) + `
      ${i.motivos.length ? `<div class="motivos ${i.conferir ? "" : "visto"}">${i.motivos.map((m) => `<div class="${m.grave ? "grave" : ""}">${esc(m.texto)}${faz(m)}</div>`).join("")}</div>` : ""}
      <div class="bloco"><div class="mu peq">Original</div><div class="orig">${esc(i.editado.ocr_fixed ?? i.ocr) || "—"}</div></div>
      ${texto ? `<label class="campo"><span>Tradução</span><textarea id="rTrad" rows="4" title="Enter quebra a linha no balão">${esc(atual)}</textarea></label>
          <div class="campo" id="rVazio" hidden><span>Sem tradução, o balão fica</span><div class="seg cheio"><button type="button" data-vz="limpar" title="Apaga o original e não escreve nada">Sem texto</button><button type="button" data-vz="keep" title="Deixa na página o que já estava escrito">Com o original</button></div></div>`
        : `<div class="mu peq" style="margin-bottom:10px">${ac === "keep" ? "Mantém o original na página." : "Só apaga o original."} <button class="btn peq fant" id="rEd">Mudar</button></div>`}
      ${i.editado.translation != null && ia && ia !== atual ? `<div class="diff peq" style="margin:-4px 0 12px"><span class="mu">A IA tinha escrito:</span> <del>${esc(ia)}</del></div>` : ""}
      <div class="linha" style="margin-bottom:14px"><button class="btn pri" id="rApr" title="Aprovar como está e ir para o próximo (Ctrl+Enter)">${ICO.certo}Aprovar</button>
        <button class="btn" id="rPula" title="Deixar para depois (J)">Pular</button></div>
      <h3>Contexto</h3>${contexto(i)}
      ${i.nota_ia ? `<h3>Nota da IA</h3><div class="peq mu">${esc(i.nota_ia)}</div>` : ""}
      <h3>Comentários</h3><div>${i.comentarios.map((c) => `<div class="coment"><div class="quem">${esc(c.autor)} · ${esc(c.quando)}</div>${esc(c.texto)}</div>`).join("")}</div>
      <textarea id="rCom" rows="2" placeholder="Escreva um comentário" style="margin-top:4px"></textarea>
      <button class="btn peq" id="rComOk" style="margin-top:6px">Comentar</button>
      ${historico(pg, id)}`;
    // em branco também se aprova: quem apagou a tradução escolhe o que fica no balão. Balão que a IA não traduziu pede a escolha antes
    const campo = $("#rTrad"), emBranco = () => !!campo && !campo.value.trim(); let tocado = false, vazio = "translation" in i.editado ? "limpar" : null;
    const libera = () => {
      if (tocado && i.traducao) vazio ??= "limpar";
      $("#rApr").disabled = emBranco() && !vazio; if (campo) $("#rVazio").hidden = !emBranco();
      $$("[data-vz]").forEach((b) => b.classList.toggle("on", b.dataset.vz === vazio));
    };
    libera(); $$("[data-vz]").forEach((b) => (b.onclick = () => { vazio = b.dataset.vz; libera(); }));
    const mudanca = () => { const a = itemDe(pg, id), v = campo?.value; return !tocado || !a || v === textoAtual(a) ? {} : { translation: v === a.traducao && a.traducao ? null : v }; };
    const gravar = async (mais = {}) => { clearTimeout(st.auto); const mud = { ...mudanca(), ...mais }; tocado = false; st.sujo = false; if (Object.keys(mud).length) await salvar(pg, id, mud); else pintaStatus(); };
    campo?.addEventListener("input", () => { tocado = true; libera(); st.sujo = true; pintaStatus(); clearTimeout(st.auto); st.auto = setTimeout(gravar, 700); });
    st.salvarAgora = gravar;
    $("#rEd") && ($("#rEd").onclick = () => trocarModo("trad"));
    $("#rPula").onclick = () => proximo(1);
    $("#rApr").onclick = async (e) => { e.target.disabled = true; const alvo = seguinte(1); await gravar({ estado: "aprovado", ...(emBranco() ? { action: vazio } : {}) }); naFila() ? irFila(alvo) : proximo(1); };
    $$("[data-usar]", el).forEach((b) => (b.onclick = async () => { campo.value = b.dataset.usar; tocado = true; await gravar(); pintaPainel(); }));
    $$("[data-term]", el).forEach((b) => (b.onclick = () => novoTermo(b.dataset.term, b.dataset.pt)));
    $("#rComOk").onclick = async () => { const t = $("#rCom").value.trim(); if (t) { await gravar({ comentario: t }); pintaPainel(); } };
  }
  const CAMPO = { translation: "tradução", short: "versão curta", ocr_fixed: "original", action: "o que fazer", estado: "estado", nota: "nota", font: "fonte", tamanho: "tamanho", giro: "giro", cor: "cor", borda: "contorno", caixa: "maiúsculas", modo: "onde fica", quadro: "moldura", desl: "posição" };
  const ACAO = { translate: "traduzir", keep: "manter o original", limpar: "só apagar o original" };
  const historico = (pg, id) => {
    const h = st.d.historico.filter((x) => x.chave === `${pg}#${id}`).slice(-6).reverse();
    return h.length ? `<h3>Histórico</h3>${h.map((x) => `<div class="peq mu" style="margin-bottom:4px">${esc(x.quando.replace(/^\d+-(\d+)-(\d+).(\d+:\d+).*/, "$2/$1 $3"))} · ${esc(CAMPO[x.campo] || x.campo)}: ${esc(String((x.campo === "action" && ACAO[x.depois]) || (x.depois ?? "automático")).slice(0, 60))}</div>`).join("")}` : "";
  };

  // ---------------------------------------------------------------- fila de revisão: os textos do capítulo com algum motivo para conferir
  const naFila = () => st.modo === "rev" && st.filaRev;
  const naVez = (k, i) => k === st.pag && i.id === st.sel;
  const fila = () => st.d.paginas.flatMap((p, k) => p.itens.filter((i) => precisa(i) || naVez(k, i)).map((i) => ({ k, i })));      // o texto aberto fica na lista até sair dele
  function seguinte(d) {
    const f = fila(), n = f.findIndex((x) => naVez(x.k, x.i)), outros = f.filter((x) => precisa(x.i) && !naVez(x.k, x.i));
    if (!outros.length) return null;
    const ord = (x) => x.k * 1e5 + st.d.paginas[x.k].itens.indexOf(x.i), aqui = n >= 0 ? ord(f[n]) : st.pag * 1e5 - .5;
    return d > 0 ? outros.find((x) => ord(x) > aqui) || outros[0] : outros.findLast((x) => ord(x) < aqui) || outros.at(-1);      // dá a volta: o que foi pulado reaparece
  }
  async function irFila(x) {
    if (x) return irItem(x.k, x.i.id);
    if (itemSel() && precisa(itemSel())) return pintaRoteiro();                 // só falta este
    await selecionar(null); await conferirFila();
  }
  // um conserto pode resolver ou criar motivos em outras páginas (glossário, falas repetidas)
  async function conferirFila() {
    const d = await api(base).catch(() => null); if (!d || st.saiu) return;
    for (const p of d.paginas) for (const i of p.itens) { const a = itemDe(p.id, i.id); if (a) { a.motivos = i.motivos; a.conferir = i.conferir; } }
    st.d.paginas.forEach((_, k) => palco.pintar(k)); pintaRoteiro(); pintaMiniaturas(); pintaSegs(); pintaStatus(); if (!emCampo() && !st.sujo) pintaPainel();
  }
  // aprovar é opcional e de uma vez: as dúvidas que restam saem da fila como estão
  async function aprovarTudo() {
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    const n = st.d.paginas.reduce((t, p) => t + p.itens.filter(precisa).length, 0);
    const o = st.d.paginas.reduce((t, p) => t + p.itens.filter((i) => precisa(i) && i.motivos.some((m) => m.cod === "no_original")).length, 0);
    const resto = o ? ` ${o === 1 ? "1 balão ainda está" : `${o} balões ainda estão`} no idioma original.` : "";
    if (n && await perguntar("Aprovar o capítulo inteiro?", `${n === 1 ? "Há 1 texto" : `Há ${n} textos`} na fila.${resto} Ao aprovar, ${n === 1 ? "ele sai" : "eles saem"} dela como ${n === 1 ? "está" : "estão"}. Você ainda pode editar depois.`, [["ok", "Aprovar tudo", "pri"]]) !== "ok") return;
    try { const r = await api(`${base}/aprovar`, { method: "POST", body: {} }); await selecionar(null); await recarregar(); aviso(r.revisar ? `Aprovado. ${r.revisar === 1 ? "1 balão continua" : `${r.revisar} balões continuam`} sem tradução` : "Capítulo aprovado", !!r.revisar); } catch (e) { aviso(e.message, true); }
  }
  function painelFilaVazia(el) {
    const falta = st.d.paginas.filter((p) => p.traduzida && !p.aprovada);
    el.innerHTML = `<div class="vazio-painel"><b style="color:var(--tx)">Nada para conferir</b><div style="margin:8px 0 18px">A fila acha o que dá para conferir por regra. Ela não entende o sentido: leia o capítulo uma vez antes de entregar.</div>
      <div class="linha" style="justify-content:center;flex-wrap:wrap"><button class="btn" id="rLer">Ler o capítulo</button>
        ${falta.length ? `<button class="btn" id="rTodas">Aprovar tudo</button>` : ""}<a class="btn pri" href="#/obra/${enc(obra)}/cap/${cap}/exportar">${ICO.exportar}Exportar</a></div></div>`;
    $("#rLer").onclick = () => { trocarModo("qc"); irPagina(0); };
    $("#rTodas") && ($("#rTodas").onclick = aprovarTudo);
  }

  const nomeFonte = (f) => f.replace(/\.ttf$/, "").replace(/-Regular$/, "").replace(/-W(\d+)/, " $1").replace("-", " ").replace(/([a-z])([A-Z])/g, "$1 $2");
  // cada fonte só é lida quando a lista abre: o navegador busca a que for desenhar
  if (!$("#fontes")) document.head.append(Object.assign(document.createElement("style"), { id: "fontes", textContent: fontes.map((f) => `@font-face{font-family:"k ${f}";src:url("/api/fontes/${enc(f)}");font-display:swap}`).join("") }));
  function painelLetras(el, i, p) {
    const e = i.editado, pg = p.id, id = i.id, legenda = (e.modo ?? (i.estilo === "legenda" ? "legenda" : "texto")) === "legenda";
    const hex = (c, reserva) => (/^#[0-9a-f]{6}$/i.test(c) ? c : { black: "#000000", white: "#ffffff" }[c] || reserva);
    const mexido = ["font", "quadro", "desl", "giro", "tamanho", "cor", "borda", "modo", "caixa"].filter((c) => c in e);
    el.innerHTML = cabeca(i) + `
      <label class="campo"><span>Fonte</span><select id="lF"><option value="">Automática${e.font ? "" : ` (${esc(i.fonte ? nomeFonte(i.fonte) : "—")})`}</option>${fontes.map((f) => `<option value="${esc(f)}" ${e.font === f ? "selected" : ""} style="font-family:'k ${esc(f)}', Inter">${esc(nomeFonte(f))}</option>`).join("")}</select></label>
      <div class="pares">
        <label class="campo"><span>Tamanho</span><input type="number" id="lT" min="4" max="400" value="${e.tamanho ?? ""}" placeholder="${i.tamanho ? `auto (${i.tamanho})` : "auto"}"></label>
        <label class="campo"><span>Giro</span><input type="number" id="lG" min="-180" max="180" value="${e.giro ?? i.giro ?? 0}" ${legenda ? "disabled" : ""} title="Em graus. Também dá para girar pela alça acima do texto"></label>
        <label class="campo"><span>Maiúsculas</span><select id="lM"><option value="">Como o original</option><option value="alta" ${e.caixa === "alta" ? "selected" : ""}>Sempre</option><option value="normal" ${e.caixa === "normal" ? "selected" : ""}>Como digitado</option></select></label>
        <label class="campo" title="No lugar do texto original, ou numa legenda pequena ao lado, sem apagar a arte"><span>Onde fica</span><select id="lE"><option value="texto">No original</option><option value="legenda" ${legenda ? "selected" : ""}>Legenda</option></select></label>
      </div>
      ${legenda ? "" : `<div class="pares">
        <label class="campo"><span>Cor da letra</span><input type="color" id="lC" value="${hex(e.cor ?? i.cor, "#000000")}"></label>
        <label class="campo"><span>Contorno</span><div class="linha"><select id="lB"><option value="">Automático</option><option value="sem" ${e.borda === "sem" ? "selected" : ""}>Sem</option><option value="cor" ${e.borda && e.borda !== "sem" ? "selected" : ""}>Com cor</option></select>
          ${e.borda && e.borda !== "sem" ? `<input type="color" id="lBC" value="${e.borda}" title="Cor do contorno">` : ""}</div></label></div>`}
      ${i.coube === false ? `<div class="tag er" style="margin-bottom:10px">Não coube</div><div class="peq mu" style="margin-bottom:10px">Aumente a moldura, diminua a letra ou encurte o texto.</div>` : ""}
      ${i.usado && curtaAtual(i) && i.usado.toLowerCase() === curtaAtual(i).toLowerCase() && i.usado.toLowerCase() !== textoAtual(i).toLowerCase() ? '<div class="peq mu" style="margin-bottom:10px">A página está usando a versão curta.</div>' : ""}
      ${mexido.length ? `<button class="btn peq" id="lAuto" title="Desfaz os ajustes de letra e posição deste texto">${ICO.refazerauto}Voltar ao automático</button>` : ""}
      ${p.qa.length ? `<h3>Avisos da página</h3>${p.qa.map((q) => `<div class="peq" style="margin-bottom:3px">• ${esc(q)}</div>`).join("")}` : ""}`;
    const muda = async (m) => { await salvar(pg, id, m); pintaPainel(); };
    $("#lF").onchange = (ev) => muda({ font: ev.target.value || null });
    $("#lT").onchange = (ev) => muda({ tamanho: ev.target.value ? Math.max(4, Math.min(400, +ev.target.value)) : null });
    $("#lG").onchange = (ev) => muda({ giro: +ev.target.value || null });
    $("#lM").onchange = (ev) => muda({ caixa: ev.target.value || null });
    $("#lE").onchange = (ev) => muda({ modo: ev.target.value, quadro: null, desl: null });
    if (!legenda) {
      $("#lC").onchange = (ev) => muda({ cor: ev.target.value });
      $("#lB").onchange = (ev) => muda({ borda: ev.target.value === "cor" ? hex(i.cor_contorno, "#ffffff") : ev.target.value || null });
      $("#lBC") && ($("#lBC").onchange = (ev) => muda({ borda: ev.target.value }));
    }
    $("#lAuto") && ($("#lAuto").onclick = () => muda(Object.fromEntries(mexido.map((c) => [c, null]))));
  }

  function painelPincel(el, p) {
    const P = st.pinc, o = [["apagar", "Apagar", "Some com o que estiver embaixo, usando o fundo em volta"], ["cor", "Pintar", "Pinta com uma cor"], ["restaurar", "Restaurar", "Traz de volta o desenho original"]];
    el.innerHTML = `<b>Pincel de limpeza</b>
      <div class="seg" id="pM" style="width:100%;margin:12px 0">${o.map(([k, n, d]) => `<button data-p="${k}" title="${d}" class="${P.modo === k ? "on" : ""}" style="flex:1">${n}</button>`).join("")}</div>
      <label class="campo"><span>Tamanho: <b id="pN">${P.r * 2}</b> px</span><input type="range" id="pR" min="2" max="120" value="${P.r}" title="Também com [ e ]"></label>
      ${P.modo === "cor" ? `<label class="campo"><span>Cor</span><input type="color" id="pC" value="${P.cor}"></label><div class="mu peq" style="margin-bottom:10px">Alt + clique na página pega a cor de lá.</div>` : ""}
      ${p.pincel ? '<button class="btn peq perigo" id="pX">Desfazer todo o pincel desta página</button>' : ""}`;
    $$("#pM button").forEach((b) => (b.onclick = () => { P.modo = b.dataset.p; pintaPainel(); palco.cursor(); }));
    $("#pR").oninput = (e) => { P.r = +e.target.value; $("#pN").textContent = P.r * 2; palco.cursor(); };
    $("#pC") && ($("#pC").oninput = (e) => { P.cor = e.target.value; palco.cursor(); });
    $("#pX") && ($("#pX").onclick = async () => { aplicar(await api(`${base}/pincel/${p.id}`, { method: "DELETE" })); pintaPainel(); desenhar(p.id); });
  }

  function painelQC(el, p) {
    const qs = st.d.qc.filter((q) => q.page === p.id);
    const sel = st.d.qc.find((q) => q.id === st.qcSel && q.page === p.id);
    const COR = { aberto: "er", corrigido: "av", verificado: "ok" };
    el.innerHTML = `<div class="linha" style="margin-bottom:6px"><b>Controle de qualidade</b><span class="espaco"></span><span class="mu peq">Página ${p.id}</span></div>
      <div class="mu peq" style="margin-bottom:12px">Clique na página para apontar um problema no lugar exato.</div>
      ${sel ? `<div class="bloco"><div class="linha"><b>#${sel.id}</b><span class="tag ${COR[sel.estado]}">${sel.estado}</span>${sel.origem === "cliente" ? `<span class="tag ac">${esc(sel.autor || "cliente")}</span>` : ""}<span class="espaco"></span><button class="btn ico peq fant perigo" id="qDel" title="Apagar" aria-label="Apagar">${ICO.apagar}</button></div>
        <label class="campo" style="margin-top:8px"><span>Problema</span><textarea id="qT" rows="2">${esc(sel.texto)}</textarea></label>
        <div class="linha"><select id="qC">${["texto", "tradução", "letreiramento", "limpeza", "arte"].map((c) => `<option ${c === sel.categoria ? "selected" : ""}>${c}</option>`).join("")}</select>
          <select id="qG">${["baixa", "media", "alta"].map((c) => `<option value="${c}" ${c === sel.gravidade ? "selected" : ""}>${c === "media" ? "média" : c}</option>`).join("")}</select></div>
        <div class="linha" style="margin-top:10px">${sel.estado === "aberto" ? '<button class="btn" data-qe="corrigido">Marcar corrigido</button>' : ""}
          ${sel.estado === "corrigido" ? '<button class="btn pri" data-qe="verificado">Verificar</button><button class="btn" data-qe="aberto">Reabrir</button>' : ""}
          ${sel.estado === "verificado" ? '<button class="btn" data-qe="aberto">Reabrir</button>' : ""}</div></div>` : ""}
      <h3>Apontamentos (${qs.length})</h3>
      ${qs.map((q) => `<div class="fala ${q.id === st.qcSel ? "sel" : ""}" data-q="${q.id}" style="grid-template-columns:28px 1fr;border-radius:6px"><span class="n">#${q.id}</span>
        <div><div>${esc(q.texto) || '<span class="mu">sem descrição</span>'}</div><div class="tags"><span class="tag ${COR[q.estado]}">${q.estado}</span>${q.origem === "cliente" ? '<span class="tag ac">cliente</span>' : ""}<span class="tag">${esc(q.categoria)}</span><span class="tag">${q.gravidade === "media" ? "média" : esc(q.gravidade)}</span></div></div></div>`).join("") || '<div class="mu peq">Nenhum nesta página.</div>'}
      <div style="margin-top:16px;border-top:1px solid var(--bd);padding-top:12px">
        <button class="btn ${p.aprovada ? "" : "pri"}" id="qApr">${p.aprovada ? "Desfazer aprovação" : "Aprovar página"}</button>
        ${st.d.paginas.some((x) => x.traduzida && !x.aprovada) ? '<button class="btn" id="qTodas">Aprovar tudo</button>' : ""}</div>`;
    $("#qTodas") && ($("#qTodas").onclick = aprovarTudo);
    $$("#painel [data-q]").forEach((f) => (f.onclick = () => { st.qcSel = +f.dataset.q; pintaPainel(); }));
    $$("#painel [data-qe]").forEach((b) => (b.onclick = () => atualizarQC(sel.id, { estado: b.dataset.qe })));
    if (sel) {
      $("#qT").onchange = () => atualizarQC(sel.id, { texto: $("#qT").value });
      $("#qC").onchange = () => atualizarQC(sel.id, { categoria: $("#qC").value });
      $("#qG").onchange = () => atualizarQC(sel.id, { gravidade: $("#qG").value });
      $("#qDel").onclick = async () => { await api(`${base}/qc/${sel.id}`, { method: "DELETE" }); st.d.qc = st.d.qc.filter((q) => q.id !== sel.id); st.qcSel = null; palco.pintar(st.pag); pintaPainel(); };
    }
    $("#qApr").onclick = async () => { await api(`${base}/paginas/${p.id}/aprovar`, { method: "POST", body: { aprovada: !p.aprovada } }); p.aprovada = !p.aprovada; pintaPainel(); pintaMiniaturas(); conferirFila(); };
  }
  // com o link da prova no ar, a resposta do cliente aparece sem precisar sair do editor
  async function vigiarCliente(antes) {
    const s = await api(`${base}/prova`).catch(() => null); if (st.saiu || (s && !s.link)) return;
    const n = s?.link.respostas ?? antes;
    if (antes != null && n > antes) {
      const d = await api(base).catch(() => null); if (!d || st.saiu) return;
      st.d.qc = d.qc; st.d.paginas.forEach((_, k) => palco.pintar(k)); pintaStatus(); if (st.modo === "qc" && !emCampo()) pintaPainel();
      const r = s.link.ultima; aviso(`${r.nome || "O cliente"} ${r.estado === "aprovado" ? "aprovou o capítulo" : "pediu ajustes: veja no QC"}`);
    }
    st.tCli = setTimeout(() => vigiarCliente(n), 8000);
  }
  if (st.d.link) vigiarCliente();
  async function novoQC(k, x, y) {
    if (k !== st.pag) trocarPagina(k, true);
    const q = await api(`${base}/qc`, { method: "POST", body: { page: st.d.paginas[k].id, x, y } });
    st.d.qc.push(q); st.qcSel = q.id; palco.pintar(k); pintaPainel(); setTimeout(() => $("#qT")?.focus(), 20);
  }
  async function atualizarQC(id, m) {
    const q = await api(`${base}/qc/${id}`, { method: "PUT", body: m });
    Object.assign(st.d.qc.find((x) => x.id === id), q); palco.pintar(kDe(q.page)); pintaPainel(); pintaStatus();
  }

  // ================================================================ gravar e redesenhar
  // resposta do servidor depois de uma edição: a página como ficou e o que dá para desfazer
  function aplicar(r) {
    if (r.desfazer) st.d.desfazer = r.desfazer;
    if (r.pagina) {
      const k = kDe(r.pagina.id), velha = st.d.paginas[k];
      if (k >= 0) {
        st.d.paginas[k] = r.pagina; palco.pintar(k, velha);
        if (k === st.pag) {
          if (st.sel != null && !itemSel()) { st.sel = null; pintaPainel(); }
          for (const id of st.multi) if (!r.pagina.itens.some((i) => i.id === id)) st.multi.delete(id);
          pintaRoteiro();
        }
        const m = $(`#miniaturas .mini[data-k="${k}"]`), alerta = (p) => `${p.aprovada}${p.itens.some(precisa)}`;
        if (m && alerta(velha) !== alerta(r.pagina)) pintaMiniaturas();
      }
    }
    pintaSegs(); pintaStatus(); flutuante();
  }
  async function salvar(pg, id, mud) {
    st.salvando++; pintaStatus(); if (DESENHO.some((c) => c in mud)) st.mexeu = true;
    try {
      const r = await api(`${base}/itens/${pg}/${id}`, { method: "PUT", body: mud }); if (st.saiu) return;
      for (const [c, v] of Object.entries(mud)) if (!["comentario", "quadro", "desl", "nota"].includes(c)) st.d.historico.push({ quando: new Date().toLocaleString("sv"), chave: `${pg}#${id}`, campo: c, depois: v });
      aplicar(r);
      if (DESENHO.some((c) => c in mud)) desenhar(pg);
    } catch (e) { aviso(e.message, true); palco.pintar(kDe(pg)); }
    st.salvando--; pintaStatus();
  }
  // uma página por vez; pedidos repetidos enquanto ela é desenhada viram um só
  const aDesenhar = new Set();
  async function desenhar(pg) {
    aDesenhar.add(pg); st.mexeu = true;
    if (st.desenhando) return;
    st.desenhando = true; pintaStatus();
    while (aDesenhar.size && !st.saiu) {
      const p = [...aDesenhar][0]; aDesenhar.delete(p);
      try {
        const r = await api(`${base}/paginas/${p}/desenhar`, { method: "POST" });
        if (st.saiu) break;
        if (r.ocupado) { st.espera = true; clearTimeout(st.tEsp); st.tEsp = setTimeout(() => { st.espera = false; desenhar(p); }, 4000); continue; }
        if (r.job) { st.job = r.job; vigiar(); continue; }
        aplicar(r); if (st.modo !== "trad" && !emCampo() && !st.sujo) pintaPainel();
      } catch (e) { aviso(`Não deu para atualizar a página: ${e.message}`, true); }
    }
    st.desenhando = false; pintaStatus();
  }
  async function voltar(acao) {
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    try {
      const r = await api(`${base}/historico/${acao}`, { method: "POST" });
      if (!r.pagina) return aplicar(r);
      const k = kDe(r.pagina.id); if (k !== st.pag) irPagina(k);
      aplicar(r); pintaPainel(); aviso(`${acao === "desfazer" ? "Desfeito" : "Refeito"}: ${r.rotulo}`);
      if (r.desenho) desenhar(r.pagina.id);
    } catch (e) { aviso(e.message, true); }
  }
  // tarefas demoradas (IA, capítulo inteiro) vão para a fila do servidor
  async function tarefa(corpo) {
    try { st.job = await api(`${base}/renderizar`, { method: "POST", body: corpo }); vigiar(); } catch (e) { aviso(e.message, true); }
  }
  async function vigiar() {
    clearTimeout(st.tJob); if (!st.job || st.saiu) return;
    try { st.job = await api(`/api/jobs/${st.job.id}`); } catch (e) { st.job = null; return pintaStatus(); }
    if (st.saiu) return;
    pintaStatus();
    if (["rodando", "na fila"].includes(st.job.estado)) { st.tJob = setTimeout(vigiar, 1000); return; }
    const ok = st.job.estado === "concluído", parou = st.job.estado === "pausado", etapa = st.job.etapa; st.job = null;
    await recarregar(); aviso(ok ? "Página pronta" : parou ? `${etapa}. Na página da obra você espera ou troca de IA` : `Não deu certo: ${etapa}`, !ok);
  }
  async function recarregar(pagina) {
    const alvo = pagina ?? pq()?.id; const d = await api(base); if (st.saiu) return;
    st.d = d; st.pag = Math.max(0, Math.min(kDe(alvo) < 0 ? st.pag : kDe(alvo), d.paginas.length - 1));
    if (!itemSel()) st.sel = null;
    st.multi.clear(); palco.refazer(); pintaTudo();
  }

  // ================================================================ caixas
  const alvos = () => (st.multi.size ? [...st.multi] : st.sel != null ? [st.sel] : []);
  async function caixas(acao, ids) {
    const pg = pq().id;
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    try {
      const r = await api(`${base}/caixas/${pg}/${acao}`, { method: "POST", body: { ids } });
      st.multi.clear(); st.sel = r.id ?? null; aplicar(r); pintaPainel(); desenhar(pg);
    } catch (e) { aviso(e.message, true); }
  }
  const juntar = () => (st.multi.size > 1 ? caixas("juntar", [...st.multi]) : aviso("Marque duas ou mais caixas com Shift + clique"));
  const dividir = () => st.sel != null && !st.multi.size && caixas("dividir", [st.sel]);
  const apagarCaixas = () => alvos().length && caixas("apagar", alvos());
  async function novaCaixa(k, box) {
    if (k !== st.pag) trocarPagina(k, true);
    const pg = st.d.paginas[k].id;
    try {
      const n = await api(`${base}/caixas/${pg}`, { method: "POST", body: { box } });
      ferramenta("sel"); st.sel = n.id; st.multi.clear(); st.lendo = true; aplicar(n);
      if (st.modo !== "trad") trocarModo("trad"); else pintaPainel();
      $("#fTrad")?.focus();
      const r = await api(`${base}/caixas/${pg}/${n.id}/ler`, { method: "POST" }); st.lendo = false; aplicar(r);
      const campo = $("#fOcr"); if (campo && st.sel === n.id && !campo.value) { campo.value = r.lido || ""; campo.placeholder = "Nenhum texto lido aqui"; }
    } catch (e) { aviso(e.message, true); }
    st.lendo = false; pintaStatus();
  }
  async function pincelada(k, traco) {
    const pg = st.d.paginas[k].id;
    if (k !== st.pag) trocarPagina(k, true);
    try { aplicar(await api(`${base}/pincel/${pg}`, { method: "POST", body: traco })); if (st.d.paginas[k].pincel === 1) pintaPainel(); await desenhar(pg); }
    catch (e) { aviso(e.message, true); palco.pintar(k); }
  }

  // ================================================================ páginas
  async function mexer(fn, msg) {        // mudança nas páginas: espera o que está sendo gravado e recarrega o capítulo
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    try { const r = await fn(); if (r === undefined) return; await recarregar(r.pagina); irPagina(st.pag); aviso(msg); }
    catch (e) { aviso(e.message, true); }
  }
  function moverPagina(de, para) {
    if (para === de || para === de + 1) return;
    const ordem = st.d.paginas.map((p) => p.id), [x] = ordem.splice(de, 1); ordem.splice(para > de ? para - 1 : para, 0, x);
    mexer(async () => ({ pagina: (await api(`${base}/paginas`, { method: "PUT", body: { ordem } })).mapa[x] }), "Página movida");
  }
  async function acrescentar(posicao) {
    const fs = await escolherArquivos(); if (!fs.length) return;
    mexer(async () => { const fd = new FormData(); fd.append("posicao", posicao); fs.forEach((f) => fd.append("arquivos", f)); return { pagina: (await api(`${base}/paginas`, { method: "POST", body: fd })).novas[0] }; }, "Páginas acrescentadas");
  }
  async function trocarImagem(k) {
    const p = st.d.paginas[k], [f] = await escolherArquivos(false); if (!f) return;
    let r = "nao";
    if (p.itens.length) r = await perguntar("Trocar a imagem", "A imagem nova é a mesma página (outra versão ou resolução), ou é outra página?", [["nao", "Outra página: começar do zero"], ["sim", "Mesma página: manter os textos", "pri"]]);
    if (!r) return;
    await mexer(async () => { const fd = new FormData(); fd.append("manter", r === "sim"); fd.append("arquivo", f); await api(`${base}/paginas/${p.id}/trocar`, { method: "POST", body: fd }); return { pagina: p.id }; }, "Imagem trocada");
    if (r === "sim" && p.traduzida) desenhar(p.id);
  }
  function menuPagina(k, x, y) {
    const p = st.d.paginas[k];
    menu(x, y, [["Acrescentar página antes…", () => acrescentar(k), false, "imagem"], ["Acrescentar página depois…", () => acrescentar(k + 1), false, "imagem"], ["Trocar a imagem…", () => trocarImagem(k), false, "imagens"],
      ...(k > 0 ? [["Mover para a esquerda", () => moverPagina(k, k - 1), false, "esquerda"]] : []), ...(k < st.d.paginas.length - 1 ? [["Mover para a direita", () => moverPagina(k, k + 2), false, "paradireita"]] : []),
      ["Apagar página", async () => {
        if (await perguntar(`Apagar a página ${p.id}?`, "A imagem, as traduções e as edições dela somem. Não dá para desfazer.", [["ok", "Apagar", "perigo"]]) === "ok")
          mexer(async () => { await api(`${base}/paginas/${p.id}`, { method: "DELETE" }); return { pagina: st.d.paginas[Math.max(0, k - 1)].id }; }, "Página apagada");
      }, true, "apagar"]]);
  }

  // ================================================================ seleção e navegação
  const emCampo = () => /INPUT|TEXTAREA|SELECT|OPTION/.test(document.activeElement?.tagName);
  function marcar(k, id) {               // Shift ou Ctrl + clique: várias caixas da mesma página
    if (["rev", "qc"].includes(st.modo)) return irItem(k, id);
    if (k !== st.pag) return irItem(k, id);
    if (!st.multi.size && st.sel != null) st.multi.add(st.sel);
    st.multi.has(id) ? st.multi.delete(id) : st.multi.add(id);
    st.sel = st.multi.size === 1 ? [...st.multi][0] : st.multi.size ? null : id;
    if (st.multi.size < 2) st.multi.clear();
    palco.pintar(k); pintaRoteiro(); pintaPainel(); flutuante();
  }
  async function selecionar(id, foco = false) {
    if (st.salvarAgora && st.sujo) await st.salvarAgora();
    st.sel = id; st.multi.clear(); pintaRoteiro(); pintaPainel(); palco.marcar();
    if (id != null) palco.mostrarItem(st.pag, id);
    flutuante();
    if (foco && st.modo === "trad") setTimeout(() => $("#fTrad:not([disabled])")?.focus(), 10);
  }
  function irItem(k, id) { if (k !== st.pag) trocarPagina(k, true); return selecionar(id); }
  async function trocarPagina(k, ja = false) {      // a página do meio da tela é a página atual
    if (k === st.pag) return;
    if (!ja && (emCampo() || (st.sel != null && palco.itemNaTela(st.pag, st.sel)))) return;
    if (st.salvarAgora && st.sujo) st.salvarAgora();
    st.pag = k; st.sel = null; st.qcSel = null; st.multi.clear();
    history.replaceState(null, "", `#/obra/${enc(obra)}/cap/${cap}?p=${pq().id}`);
    pintaRoteiro(); marcarMini(); pintaPainel(); pintaStatus(); palco.marcar(); flutuante();
  }
  function irPagina(k, qual = null, foco = false) {
    if (k < 0 || k >= st.d.paginas.length) return;
    trocarPagina(k, true); palco.irPara(k);
    const its = visiveis(); if (qual && its.length) selecionar((qual === "fim" ? its.at(-1) : its[0]).id, foco);
  }
  function proximo(d, foco = false) {
    if (naFila()) return irFila(seguinte(d));
    const its = visiveis(), k = its.findIndex((i) => i.id === st.sel), n = k + d;
    if (!its.length || (n >= its.length && k >= 0)) return d > 0 && st.pag < st.d.paginas.length - 1 && irPagina(st.pag + 1, "ini", foco);
    if (n < 0 && st.pag > 0) return irPagina(st.pag - 1, "fim", foco);
    selecionar(its[Math.max(0, Math.min(its.length - 1, n))].id, foco);
  }
  function trocarModo(m) {
    if (st.salvarAgora && st.sujo) st.salvarAgora();
    const muda = (st.modo === "rev") !== (m === "rev") && st.vista !== "cel" && vistaDe(m) !== st.vista;
    st.modo = m; localStorage.setItem("kuroko.modo", m); if (muda) { st.vista = vistaDe(m); palco.refazer(); }
    if (["rev", "qc"].includes(m) || (m === "trad" && st.ferr === "pincel")) st.ferr = "sel";
    if (st.multi.size && ["rev", "qc"].includes(m)) st.multi.clear();
    pintaModos(); pintaSegs(); pintaRoteiro(); pintaPainel(); palco.marcar(); palco.cursor(); flutuante(); pintaStatus();
    if (naFila()) { abrirFila(); conferirFila(); }
  }
  // abre já no primeiro texto a conferir, da página atual em diante
  function abrirFila() { if (!itemSel() || !precisa(itemSel())) { const x = seguinte(1); if (x) irItem(x.k, x.i.id); else if (!itemSel()) pintaPainel(); } }
  function ferramenta(f) {
    if (st.vista === "cel" || ["rev", "qc"].includes(st.modo)) return;
    if (f !== "sel" && st.vista === "orig") trocarVista("trad");
    st.ferr = f;
    if (f === "pincel" && st.modo !== "let") trocarModo("let");
    pintaSegs(); pintaPainel(); palco.marcar(); palco.cursor(); flutuante();
  }
  function trocarVista(v) { if (v !== "cel") localStorage.setItem(guardaVista(st.modo), v); st.vista = v; pintaSegs(); palco.refazer(); flutuante(); }
  function mudarZoom(z) { st.zoom = z; palco.medir(); }

  // barra pequena junto da caixa escolhida
  function flutuante() {
    $("#flut")?.replaceWith(); if (st.saiu) return;          // um aviso de rolagem pode chegar depois de sair do editor
    if (st.ferr !== "sel" || st.modo === "qc" || st.vista === "cel" || palco.arrastando()) return;
    const ids = alvos(), r = palco.retangulo(ids); if (!r) return;
    const f = document.createElement("div"); f.className = "flutuante"; f.id = "flut";
    const b = (id, ico, dica) => `<button class="btn ico peq fant" data-fa="${id}" title="${dica}" aria-label="${dica}">${ICO[ico]}</button>`;
    f.innerHTML = st.modo === "rev" ? '<button class="btn peq fant" data-fa="apr" title="Aprovar como está e ir para o próximo (Ctrl+Enter)">Aprovar</button><button class="btn peq fant" data-fa="ok" title="Conferido, falta alguém aprovar">Revisado</button>'
      : ids.length > 1 ? b("jun", "juntar", "Juntar as caixas (M)") + b("del", "apagar", "Apagar as caixas (Delete)")
        : b("div", "dividir", "Dividir em duas (D)") + b("del", "apagar", "Apagar a caixa; o original fica na página (Delete)");
    const c = $("#centro").getBoundingClientRect(); $("#centro").append(f); const fr = f.getBoundingClientRect();
    const y = r.bottom - c.top + 10, lim = c.height - fr.height - 8;
    if (r.bottom < c.top + 40 || r.top > c.bottom) return f.replaceWith();
    f.style.left = emCss(Math.max(8, Math.min(r.left - c.left, c.width - fr.width - 8))); f.style.top = emCss(Math.min(y, lim));
    f.onclick = (e) => {
      const a = e.target.closest("[data-fa]")?.dataset.fa;
      if (a === "apr") $("#rApr")?.click(); if (a === "div") dividir(); if (a === "jun") juntar(); if (a === "del") apagarCaixas();
      if (a === "ok") { const x = seguinte(1), seguir = naFila(); salvar(pq().id, st.sel, { ...(st.sujo ? { translation: $("#rTrad").value } : {}), estado: "revisado" }).then(() => (seguir ? irFila(x) : pintaPainel())); }
    };
  }

  function pintaStatus() {
    if (st.saiu) return;
    const conferir = st.d.paginas.reduce((n, pg) => n + pg.itens.filter(precisa).length, 0);
    const abertos = st.d.qc.filter((q) => q.estado !== "verificado").length;
    $("#status").innerHTML = `<span>Página ${st.pag + 1} de ${st.d.paginas.length}</span>
      <span>${conferir ? `<span class="ponto av"></span> ${conferir} para conferir no capítulo` : '<span class="ponto ok"></span> nada para conferir'}</span>
      ${abertos ? `<span><span class="ponto er"></span> ${abertos} apontamento(s) de QC</span>` : ""}
      ${st.d.pendentes.length ? `<span class="tag er">${st.d.pendentes.length} bloco(s) da IA pendente(s)</span>` : ""}
      <span class="espaco"></span>
      ${st.job ? `<span>${esc((st.job.etapa || "Trabalhando…").slice(0, 70))}</span>` : st.lendo ? "<span>Lendo o texto…</span>" : st.espera ? "<span>A página será atualizada quando a tarefa do capítulo terminar</span>" : st.desenhando ? "<span>Atualizando a página…</span>" : ""}
      <span>${st.salvando ? "Salvando…" : st.sujo ? "Não salvo" : "Salvo"}</span>`;
  }

  // ================================================================ comandos
  $$("#modos button").forEach((b) => (b.onclick = () => trocarModo(b.dataset.m)));
  $$("#vista button").forEach((b) => (b.onclick = () => trocarVista(b.dataset.v)));
  const filtrar = (f) => { if (st.modo === "rev") { st.filaRev = f === "fila"; if (st.filaRev) abrirFila(); } else st.filtro = f; pintaSegs(); pintaRoteiro(); pintaPainel(); };
  $("#filtro").onclick = (e) => { const f = e.target.closest("[data-f]")?.dataset.f; if (f) filtrar(f); };
  $("#fSel").onclick = () => ferramenta("sel"); $("#fNova").onclick = () => ferramenta("nova"); $("#fPinc").onclick = () => ferramenta("pincel");
  $("#bDesf").onclick = () => voltar("desfazer"); $("#bRef").onclick = () => voltar("refazer");
  $("#zMenos").onclick = () => palco.zoom(1 / 1.2); $("#zMais").onclick = () => palco.zoom(1.2);
  $("#zNum").onclick = () => { const r = $("#zNum").getBoundingClientRect(); menu(r.left, r.bottom + 6, [["Página inteira", () => mudarZoom("ajustar"), false, "inteira"], ["Largura da tela", () => mudarZoom("largura"), false, "largura"], ["50%", () => mudarZoom(0.5)], ["100%", () => mudarZoom(1)], ["200%", () => mudarZoom(2)]]); };
  const verCaixas = () => { st.caixas = !st.caixas; $("#palco").classList.toggle("limpo", !st.caixas); pintaSegs(); };
  $("#bCaixas").onclick = verCaixas; $("#bTudo").onclick = aprovarTudo;
  $("#bAjuda").onclick = ajuda;

  const comandos = () => [
    ["Próximo texto", "J", () => proximo(1)], ["Texto anterior", "K", () => proximo(-1)],
    ["Próxima página", "]", () => irPagina(st.pag + 1, "ini")], ["Página anterior", "[", () => irPagina(st.pag - 1, "ini")],
    ...MODOS.map(([k, n], i) => [`Modo ${n}`, String(i + 1), () => trocarModo(k)]),
    ["Selecionar e mover", "V", () => ferramenta("sel")], ["Nova caixa de texto", "N", () => ferramenta("nova")], ["Pincel de limpeza", "P", () => ferramenta("pincel")],
    ["Juntar as caixas marcadas", "M", juntar], ["Dividir a caixa", "D", dividir], ["Apagar a caixa", "Delete", apagarCaixas],
    ["Desfazer", "Ctrl+Z", () => voltar("desfazer")], ["Refazer", "Ctrl+Shift+Z", () => voltar("refazer")],
    ["Ver original", "O", () => trocarVista("orig")], ["Ver tradução", "T", () => trocarVista("trad")], ["Lado a lado", "L", () => trocarVista("lado")],
    ...(tira ? [["Prévia no celular", "C", () => trocarVista("cel")]] : []), ["Mostrar ou esconder as caixas", "B", verCaixas],
    ["Página inteira na tela", "Ctrl+0", () => mudarZoom("ajustar")], ["Tamanho real", "Ctrl+1", () => mudarZoom(1)],
    ["Só o que precisa de atenção", "A", () => filtrar(st.modo === "rev" ? (st.filaRev ? "pagina" : "fila") : st.filtro === "revisar" ? "todos" : "revisar")],
    ["Editar a tradução do texto escolhido", "Enter", () => { if (!["trad", "rev"].includes(st.modo)) trocarModo("trad"); ($("#fTrad") || $("#rTrad"))?.focus(); }],
    ["Redesenhar esta página", "R", () => desenhar(pq().id)], ["Acrescentar páginas", "", () => acrescentar(st.pag + 1)],
    ["Aprovar o capítulo inteiro", "", aprovarTudo], ["Exportar capítulo", "", () => (location.hash = `#/obra/${enc(obra)}/cap/${cap}/exportar`)], ["Alternar tema claro/escuro", "", trocarTema], ["Auditoria: consumo e erros", "Ctrl+Shift+S", () => alternarAuditoria()], ["Atalhos", "?", ajuda],
  ];
  function ajuda() {
    const extra = [["Confirmar e ir ao próximo", "Ctrl+Enter"], ["Marcar várias caixas", "Shift+Clique"], ["Empurrar o texto (letreiramento)", "Setas"], ["Tamanho do pincel", "[ ]"], ["Zoom", "Ctrl+Roda"], ["Arrastar a página", "Botão do meio"], ["Ver o original enquanto segura", "Espaço"], ["Paleta de comandos", "Ctrl+K"]];
    modal(`<h2>Atalhos</h2><div class="atalhos">${[...extra, ...comandos().filter((c) => c[1])].map(([a, k]) => `<span>${a}</span><span>${k.split("+").map((x) => `<kbd>${x}</kbd>`).join(" + ")}</span>`).join("")}</div>
      <div class="rodape"><button class="btn" id="aF">Fechar</button></div>`, (j) => ($("#aF", j).onclick = fecharModal));
  }
  function paleta() {
    let sel = 0;
    modal(`<div class="paleta"><input type="text" id="pI" placeholder="O que você quer fazer?"><div class="itens" id="pL"></div></div>`, (j) => {
      const pinta = () => {
        const q = $("#pI", j).value.toLowerCase(); const cs = comandos().filter((c) => c[0].toLowerCase().includes(q));
        sel = Math.min(sel, cs.length - 1);
        $("#pL", j).innerHTML = cs.map((c, k) => `<div class="it ${k === sel ? "on" : ""}" data-k="${k}"><span>${c[0]}</span>${c[1] ? `<kbd>${c[1]}</kbd>` : ""}</div>`).join("");
        $(".it.on", j)?.scrollIntoView({ block: "nearest" });
        $$(".it", j).forEach((d) => (d.onclick = () => { fecharModal(); cs[+d.dataset.k][2](); }));
        return cs;
      };
      pinta();
      $("#pI", j).oninput = () => { sel = 0; pinta(); };
      $("#pI", j).onkeydown = (e) => {
        const cs = pinta();
        if (e.key === "ArrowDown") { sel = Math.min(cs.length - 1, sel + 1); pinta(); e.preventDefault(); }
        if (e.key === "ArrowUp") { sel = Math.max(0, sel - 1); pinta(); e.preventDefault(); }
        if (e.key === "Enter" && cs[sel]) { e.preventDefault(); e.stopPropagation(); fecharModal(); cs[sel][2](); }
      };
    });
  }
  const teclas = (e) => {
    const campo = emCampo(), ctrl = e.ctrlKey || e.metaKey, t = e.key.toLowerCase();
    if (e.key === "Escape") {
      if (!$("#modal").hidden) return fecharModal();
      if (document.activeElement.tagName === "OPTION") return;            // a lista aberta fecha sozinha
      if (campo) return document.activeElement.blur();
      if (st.ferr !== "sel") return ferramenta("sel");
      return selecionar(null);
    }
    if (!$("#modal").hidden || $(".menu")) return;
    const acao = { k: paleta, s: () => st.salvarAgora?.(), 0: () => mudarZoom("ajustar"), 1: () => mudarZoom(1), "+": () => palco.zoom(1.2), "=": () => palco.zoom(1.2), "-": () => palco.zoom(1 / 1.2),
      enter: () => { if (st.modo === "trad") $("#fOk")?.click(); else if (st.modo === "rev") $("#rApr")?.click(); },
      ...(campo ? {} : { z: () => voltar(e.shiftKey ? "refazer" : "desfazer"), y: () => voltar("refazer") }) }[t];
    if (ctrl) { if (acao) { e.preventDefault(); acao(); } return; }
    if (campo || e.altKey) return;
    if (st.ferr === "pincel" && (t === "[" || t === "]")) { st.pinc.r = Math.max(2, Math.min(120, Math.round(st.pinc.r * (t === "]" ? 1.25 : 0.8)) + (t === "]" ? 1 : -1))); pintaPainel(); palco.cursor(); return; }
    if (e.key.startsWith("Arrow") && st.modo === "let" && st.ferr === "sel" && itemSel()) {
      e.preventDefault(); const n = e.shiftKey ? 10 : 1; palco.empurrar({ ArrowLeft: [-n, 0], ArrowRight: [n, 0], ArrowUp: [0, -n], ArrowDown: [0, n] }[e.key]); return;
    }
    if (e.key === " ") { e.preventDefault(); if (!st.segurando) { st.segurando = true; palco.original(true); } return; }
    if (e.key === "Backspace") return void apagarCaixas();
    if (document.activeElement?.tagName === "BUTTON" && e.key === "Enter") return;
    const c = comandos().find((c) => c[1] && c[1].toLowerCase() === t);
    if (c && !(["rev", "qc"].includes(st.modo) && ["M", "D", "Delete"].includes(c[1]))) { e.preventDefault(); c[2](); }
  };
  const soltarTecla = (e) => { if (e.key === " " && st.segurando) { st.segurando = false; palco.original(false); } };
  addEventListener("keydown", teclas); addEventListener("keyup", soltarTecla);
  const sair = (e) => { if (st.sujo) { e.preventDefault(); e.returnValue = ""; } };
  addEventListener("beforeunload", sair);

  function pintaTudo() { pintaModos(); pintaSegs(); pintaRoteiro(); pintaMiniaturas(); pintaPainel(); pintaStatus(); flutuante(); }
  palco.refazer(); palco.irPara(st.pag); pintaTudo();
  const its = visiveis(); if (naFila() && !h.get("p")) abrirFila(); else if (its.length) selecionar(its[0].id);

  return () => {
    // o que foi editado vai para o CBZ e o PDF sozinho; a tela Exportar espera só a gravação
    saindo = (async () => { if (st.sujo && st.salvarAgora) await st.salvarAgora(); })().catch(() => {});
    saindo.then(() => { if (st.mexeu && st.d.paginas.some((p) => p.traduzida)) api(`${base}/arquivos`, { method: "POST" }).catch(() => {}); });
    st.saiu = true; clearTimeout(st.tCli); removeEventListener("keydown", teclas); removeEventListener("keyup", soltarTecla); removeEventListener("beforeunload", sair);
    palco.fechar(); clearTimeout(st.tJob); clearTimeout(st.tEsp);
  };
}
