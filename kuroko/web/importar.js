// Importar: arquivos ou pastas viram capítulos, com o número achado no nome. A pessoa confere a lista e envia tudo de uma vez.
import { $, $$, esc, enc, LANGS, api, aviso, modal, fecharModal, perguntar, ICO, verAndando } from "./comum.js";

const ACEITA = "image/*,.cbz,.zip", DE = ["en", "ja", "ko", "pt", "es", "fr", "it", "de"], PARA = ["pt-br", "en", "es", "fr", "it", "de"];
const chave = (n) => n.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
const numero = (t) => (/^\d+(\.\d+)?$/.test(t.trim().replace(",", ".")) ? String(parseFloat(t.trim().replace(",", "."))) : "");
const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;
const lembrar = (k, v) => (v ? localStorage.setItem(k, v) : localStorage.getItem(k));

// ---------------------------------------------------------------- escolher e arrastar
const comCaminho = (fs) => [...fs].map((f) => ({ caminho: f.webkitRelativePath || f.name, arquivo: f }));
const escolher = (pasta) => new Promise((ok) => {
  const i = Object.assign(document.createElement("input"), { type: "file", multiple: true });
  if (pasta) i.webkitdirectory = true; else i.accept = ACEITA;
  i.onchange = () => ok(comCaminho(i.files)); i.oncancel = () => ok([]); i.click();
});
// o que foi solto na janela, entrando nas pastas
async function soltos(dt) {
  const raizes = [...dt.items].map((i) => i.webkitGetAsEntry?.()).filter(Boolean);
  if (!raizes.length) return comCaminho(dt.files);
  const out = [];
  const entrar = async (e, mae) => {
    if (e.isFile) return void out.push({ caminho: mae + e.name, arquivo: await new Promise((ok, erro) => e.file(ok, erro)) });
    const leitor = e.createReader();
    for (;;) {                                            // o navegador entrega a pasta em partes
      const parte = await new Promise((ok, erro) => leitor.readEntries(ok, erro)); if (!parte.length) return;
      for (const x of parte) await entrar(x, `${mae}${e.name}/`);
    }
  };
  for (const e of raizes) await entrar(e, "");
  return out;
}
// a tela inteira aceita arquivos. Devolve a função que desliga
export function soltarNaTela(obra) {
  let n = 0; const tem = (e) => [...(e.dataTransfer?.types || [])].includes("Files") && $("#modal").hidden, marca = (v) => document.body.classList.toggle("soltando", v);
  const entra = (e) => { if (tem(e)) { e.preventDefault(); n++; marca(true); } }, sai = (e) => { if (tem(e) && --n <= 0) { n = 0; marca(false); } };
  const sobre = (e) => { if (tem(e)) e.preventDefault(); };
  const solta = async (e) => { if (!tem(e)) return; e.preventDefault(); n = 0; marca(false); try { conferir(await soltos(e.dataTransfer), obra); } catch { aviso("Não consegui ler o que foi solto", true); } };
  const evs = [["dragenter", entra], ["dragleave", sai], ["dragover", sobre], ["drop", solta]];
  evs.forEach(([t, f]) => addEventListener(t, f));
  return () => { marca(false); evs.forEach(([t, f]) => removeEventListener(t, f)); };
}
export const areaDeSoltar = `<div class="soltar" id="impArea">${ICO.imagens}<b>Arraste os capítulos para cá</b>
  <div class="peq">Vários de uma vez: .cbz, .zip ou pastas de imagens</div>
  <div class="linha"><button class="btn" data-imp="arquivos">Escolher arquivos</button><button class="btn" data-imp="pasta">${ICO.pasta}Escolher pasta</button></div></div>`;
export function ligarArea(raiz, obra) {
  const area = $("#impArea", raiz); if (!area) return;
  $$("[data-imp]", area).forEach((b) => (b.onclick = async () => { const fs = await escolher(b.dataset.imp === "pasta"); if (fs.length) conferir(fs, obra); }));
  if (raiz.closest?.("#modal")) {                         // na tela, quem recebe é a janela inteira
    area.ondragover = (e) => { e.preventDefault(); area.classList.add("sobre"); }; area.ondragleave = () => area.classList.remove("sobre");
    area.ondrop = async (e) => { e.preventDefault(); area.classList.remove("sobre"); conferir(await soltos(e.dataTransfer), obra); };
  }
}
// obra: {id, nome} quando é para uma obra só
export function importar(obra) {
  modal(`<h2>${obra ? "Adicionar capítulos" : "Importar"}</h2>${areaDeSoltar}<div class="rodape"><button class="btn" id="iX">Cancelar</button></div>`, (j) => { $("#iX", j).onclick = fecharModal; ligarArea(j, obra); });
}

// ---------------------------------------------------------------- conferir a lista
async function conferir(arqs, obra) {
  if (!arqs.length) return;
  let plano, sis;
  try { [plano, sis] = await Promise.all([api("/api/importar/plano", { method: "POST", body: { caminhos: arqs.map((a) => a.caminho) } }), api("/api/sistema")]); } catch (e) { return aviso(e.message, true); }
  const todos = plano.obras.flatMap((o) => o.capitulos);
  if (!todos.length) return void perguntar("Nada para importar", `O Kuroko lê imagens (PNG, JPG, WebP), .cbz e .zip.${plano.ignorados.length ? ` Ficou de fora: ${esc(plano.ignorados.slice(0, 5).join(", "))}${plano.ignorados.length > 5 ? "…" : ""}.` : ""}`, [["ok", "Entendi", "pri"]], false);
  const obras = obra ? [{ nome: obra.nome, capitulos: todos }] : plano.obras, naEstante = (o) => (obra ? plano.estante.find((e) => e.id === obra.id) : plano.estante.find((e) => chave(e.nome) === chave(o.nome) || chave(e.id) === chave(o.nome)));
  // sem número no nome: o próximo livre, marcado para a pessoa olhar
  for (const o of obras) {
    let ult = Math.max(0, ...(naEstante(o)?.numeros || []).map(parseFloat), ...o.capitulos.map((c) => parseFloat(c.numero) || 0));
    for (const c of o.capitulos) { if (!c.numero) { c.numero = String(Math.floor(++ult)); c.palpite = true; } c.sim = null; }
  }
  const ia = sis.provedores.find((p) => p.id === sis.provedor_padrao && p.pronto && p.id !== "manual") || sis.provedores.find((p) => p.pronto && p.id !== "manual");
  const novas = () => obras.filter((o) => !naEstante(o));
  const estado = (o, c) => {
    const n = numero(c.numero); if (!n) return ["er", "número?"];
    if ((naEstante(o)?.numeros || []).some((x) => parseFloat(x) === parseFloat(n))) return ["av", "já existe"];
    if (o.capitulos.some((d) => d !== c && d.vai && numero(d.numero) === n && o.capitulos.indexOf(d) < o.capitulos.indexOf(c))) return ["av", "repetido"];
    return c.palpite ? ["", "confira o número"] : null;
  };
  const avaliar = () => obras.forEach((o) => o.capitulos.forEach((c) => { c.vai = true; const e = estado(o, c); c.est = e; c.trava = !!e && e[0] !== ""; c.vai = !c.trava && c.sim !== false; }));
  const escolhidos = () => obras.flatMap((o) => o.capitulos.filter((c) => c.vai).map((c) => ({ o, c })));
  avaliar();
  modal(`<h2>${obra ? `Adicionar a ${esc(obra.nome)}` : "Conferir e importar"}</h2>
    <div class="rolagem imp">${obras.map((o, i) => `<section data-o="${i}">${obra ? "" : `<div class="linha"><input type="text" class="forte" data-nome value="${esc(o.nome)}" placeholder="Nome da obra" aria-label="Nome da obra"><span class="tag" data-nova></span></div>`}
      <table class="lista"><tbody>${o.capitulos.map((c, k) => `<tr data-c="${k}"><td><input type="checkbox" data-vai aria-label="Importar ${esc(c.nome)}"></td><td><input type="text" data-num value="${esc(c.numero)}" aria-label="Número do capítulo" title="Número do capítulo"></td>
        <td class="arq" title="${esc(c.nome)}">${esc(c.nome || "Imagens soltas")}</td><td class="mu peq">${c.paginas ? plural(c.paginas, "página", "páginas") : ""}</td><td data-est></td></tr>`).join("")}</tbody></table></section>`).join("")}</div>
    ${plano.ignorados.length ? `<div class="alerta-txt" title="${esc(plano.ignorados.slice(0, 30).join("\n"))}">${plural(plano.ignorados.length, "arquivo ficou", "arquivos ficaram")} de fora: o Kuroko lê imagens, .cbz e .zip.</div>` : ""}
    <div class="linha" id="iL"><label class="campo" style="flex:1"><span>Traduzir de</span><select id="iDe">${DE.map((l) => `<option value="${l}" ${l === (lembrar("kuroko.de") || "en") ? "selected" : ""}>${LANGS[l]}</option>`).join("")}</select></label>
      <label class="campo" style="flex:1"><span>Para</span><select id="iPara">${PARA.map((l) => `<option value="${l}" ${l === (lembrar("kuroko.para") || "pt-br") ? "selected" : ""}>${LANGS[l]}</option>`).join("")}</select></label></div>
    <div class="rodape"><button class="btn" id="iX">Cancelar</button><span class="espaco"></span><button class="btn ${ia ? "" : "pri"}" id="iSo">Só importar</button>${ia ? `<button class="btn pri" id="iT" title="Usa ${esc(ia.nome)}">${ICO.traduzir}<span></span></button>` : ""}</div>`, (j) => {
    j.classList.add("larga");
    const pinta = () => {
      avaliar(); const n = escolhidos().length, semNome = obras.some((o) => !chave(o.nome) && o.capitulos.some((c) => c.vai));
      obras.forEach((o, i) => {
        const s = $(`[data-o="${i}"]`, j), t = $("[data-nova]", s); if (t) { t.textContent = naEstante(o) ? "na estante" : "obra nova"; t.className = `tag ${naEstante(o) ? "ac" : ""}`; }
        o.capitulos.forEach((c, k) => { const tr = $(`[data-c="${k}"]`, s), v = $("[data-vai]", tr); v.checked = c.vai; v.disabled = c.trava; tr.classList.toggle("fora", !c.vai); $("[data-est]", tr).innerHTML = c.est ? `<span class="tag ${c.est[0]}">${c.est[1]}</span>` : ""; });
      });
      $("#iL", j).hidden = !!obra || !novas().length;
      $("#iSo", j).disabled = !n || semNome; if (ia) { $("#iT", j).disabled = !n || semNome; $("#iT span", j).textContent = `Importar e traduzir ${n || ""}`.trim(); }
    };
    $$("section", j).forEach((s) => {
      const o = obras[s.dataset.o]; $("[data-nome]", s)?.addEventListener("input", (e) => { o.nome = e.target.value; pinta(); });
      $$("tr", s).forEach((tr) => { const c = o.capitulos[tr.dataset.c]; $("[data-num]", tr).oninput = (e) => { c.numero = e.target.value; c.palpite = false; pinta(); }; $("[data-vai]", tr).onchange = (e) => { c.sim = e.target.checked; pinta(); }; });
    });
    pinta(); $("#iX", j).onclick = fecharModal;
    const ir = (traduz) => { const idi = { lang: $("#iDe", j).value, to: $("#iPara", j).value }; if (novas().length && !obra) { lembrar("kuroko.de", idi.lang); lembrar("kuroko.para", idi.to); } enviar(escolhidos(), arqs, { obra, naEstante, idi, ia: traduz ? ia.id : null }); };
    $("#iSo", j).onclick = () => ir(false); if (ia) $("#iT", j).onclick = () => ir(true);
    (obras.length === 1 && !chave(obras[0].nome) ? $("[data-nome]", j) : $("#iT", j) || $("#iSo", j))?.focus();
  });
}

// ---------------------------------------------------------------- enviar, um capítulo por vez. Fechar a janela não interrompe
async function enviar(lista, arqs, { obra, naEstante, idi, ia }) {
  const ids = new Map(), feitos = new Map(), erros = []; let parar = false;
  modal(`<h2>Importando</h2><div class="barra"><i id="iB" style="width:0"></i></div><div class="mu peq" id="iE" style="margin-top:8px" aria-live="polite"></div><div class="rodape"><button class="btn" id="iP">Parar</button><button class="btn" id="iF" title="Continua importando">Esconder</button></div>`, (j) => {
    $("#iP", j).onclick = (e) => { parar = true; e.target.disabled = true; }; $("#iF", j).onclick = fecharModal; });
  const minha = $("#iB"), aberta = () => minha.isConnected;
  for (const [k, { o, c }] of lista.entries()) {
    if (parar) break;
    if (aberta()) { minha.style.width = `${(100 * k) / lista.length}%`; $("#iE").textContent = `${o.nome}, capítulo ${numero(c.numero)} (${k + 1} de ${lista.length})`; }
    try {
      if (!ids.has(o)) ids.set(o, obra?.id || naEstante(o)?.id || (await api("/api/obras", { method: "POST", body: { nome: o.nome, ...idi } })).id);
      const fd = new FormData(); fd.append("numero", numero(c.numero)); c.arquivos.forEach((i) => fd.append("arquivos", arqs[i].arquivo, arqs[i].arquivo.name));
      const r = await api(`/api/obras/${enc(ids.get(o))}/capitulos`, { method: "POST", body: fd });
      feitos.set(ids.get(o), [...(feitos.get(ids.get(o)) || []), r.id]);
    } catch (e) { erros.push(`${c.nome || o.nome}: ${e.message}`); }
  }
  if (ia) for (const [id, capitulos] of feitos) try { await api(`/api/obras/${enc(id)}/traduzir`, { method: "POST", body: { capitulos, provedor: ia } }); } catch (e) { erros.push(e.message); }
  const n = [...feitos.values()].flat().length, aqui = aberta(); if (aqui) fecharModal(); verAndando();
  if (erros.length) await perguntar(n ? `${plural(n, "capítulo importado", "capítulos importados")}, ${erros.length} com problema` : "Não deu para importar", erros.slice(0, 12).map(esc).join("<br>"), [["ok", "Entendi", "pri"]], false);
  else aviso(`${plural(n, "capítulo importado", "capítulos importados")}${ia && n ? ". A tradução começou" : ""}`);
  if (!n) return;
  const destino = feitos.size === 1 ? `#/obra/${enc([...feitos.keys()][0])}` : "#/", telas = ["", "#/", destino];
  if (location.hash === destino || (destino === "#/" && !location.hash)) dispatchEvent(new HashChangeEvent("hashchange")); else if (aqui || telas.includes(location.hash)) location.hash = destino;
}
