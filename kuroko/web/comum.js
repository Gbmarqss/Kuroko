// Peças usadas por todas as telas: chamadas à API, avisos, janelas, menus, tema e ícones.
import { ICO } from "./icones.js";
export { ICO };
export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => [...el.querySelectorAll(s)];
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const enc = encodeURIComponent;
export const LANGS = { en: "Inglês", ja: "Japonês", ko: "Coreano", pt: "Português", "pt-br": "Português (BR)", es: "Espanhol", fr: "Francês", it: "Italiano", de: "Alemão" };
export const ETAPA = { novo: ["", "Novo"], pendente: ["er", "IA pendente"], "revisão": ["av", "Em revisão"], pronto: ["ac", "Pronto"], aprovado: ["ok", "Aprovado"] };
export const ESTADOS = { rascunho: "Rascunho", traduzido: "Traduzido", revisado: "Revisado", aprovado: "Aprovado" };

export async function api(url, opt = {}) {
  const o = { ...opt, headers: { ...(opt.body && !(opt.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opt.headers || {}) } };
  if (o.body && typeof o.body !== "string" && !(o.body instanceof FormData)) o.body = JSON.stringify(o.body);
  const r = await fetch(url, o);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error((typeof j.detail === "string" && j.detail) || j.erro || `erro ${r.status}`);
  return j;
}
export function aviso(msg, erro = false) {
  const a = $("#aviso"); a.innerHTML = erro ? ICO.erro : ICO.certo; a.append(msg); a.className = "aviso" + (erro ? " erro" : ""); a.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => (a.hidden = true), erro ? 6000 : 2600);
}

let aoFechar = null;
export function modal(html, aoAbrir) {
  const m = $("#modal"); m.innerHTML = `<div class="janela" role="dialog" aria-modal="true">${html}</div>`; m.hidden = false;
  m.onclick = (e) => { if (e.target === m) fecharModal(); };
  aoAbrir && aoAbrir($(".janela", m));
  if (!m.contains(document.activeElement)) $("input,textarea,select", m)?.focus();          // na hora: o que for digitado logo já cai no campo
}
export function fecharModal() {
  $("#modal").hidden = true; $("#modal").innerHTML = "";
  const f = aoFechar; aoFechar = null; f && f();
}
// pergunta com botões [[valor, texto, classe]]; devolve o valor escolhido, ou null se a pessoa desistir
export const perguntar = (titulo, html, botoes, desistir = true) => new Promise((ok) => {
  let r = null;
  modal(`<h2>${titulo}</h2><div>${html}</div><div class="rodape">${desistir ? '<button class="btn" data-r="">Cancelar</button>' : ""}${botoes.map(([v, t, c]) => `<button class="btn ${c || ""}" data-r="${v}">${t}</button>`).join("")}</div>`, (j) => {
    aoFechar = () => ok(r);
    $$("[data-r]", j).forEach((b) => (b.onclick = () => { r = b.dataset.r || null; fecharModal(); }));
  });
});
// menu pequeno perto de um botão ou do mouse: itens = [[texto, função, perigo?]]
export function menu(x, y, itens) {
  const m = document.createElement("div"); m.className = "menu"; m.setAttribute("role", "menu");
  itens.forEach(([t, fn, perigo, ico]) => {
    const b = document.createElement("button"); if (ico) b.innerHTML = ICO[ico]; b.append(t); b.setAttribute("role", "menuitem"); if (perigo) b.className = "perigo";
    b.onclick = () => { fechar(); fn(); }; m.append(b);
  });
  document.body.append(m); const r = m.getBoundingClientRect();
  m.style.left = `${Math.max(6, Math.min(x, innerWidth - r.width - 6))}px`; m.style.top = `${Math.max(6, Math.min(y, innerHeight - r.height - 6))}px`;
  const fora = (e) => { if (!m.contains(e.target)) fechar(); };
  const tecla = (e) => {
    if (e.key === "Escape") { e.stopPropagation(); fechar(); }
    const bs = $$("button", m), k = bs.indexOf(document.activeElement);
    if (e.key === "ArrowDown") { e.preventDefault(); e.stopPropagation(); bs[(k + 1) % bs.length].focus(); }
    if (e.key === "ArrowUp") { e.preventDefault(); e.stopPropagation(); bs[(k + bs.length - 1) % bs.length].focus(); }
  };
  function fechar() { m.replaceWith(); removeEventListener("pointerdown", fora, true); removeEventListener("keydown", tecla, true); }
  addEventListener("pointerdown", fora, true); addEventListener("keydown", tecla, true); $("button", m).focus();
}
export const escolherArquivos = (varios = true, aceita = "") => new Promise((ok) => {
  const i = Object.assign(document.createElement("input"), { type: "file", multiple: varios, accept: aceita || (varios ? "image/*,.cbz,.zip" : "image/*") });
  i.onchange = () => ok([...i.files]); i.oncancel = () => ok([]); i.click();
});

// ---------------------------------------------------------------- termos do glossário
// Um termo mudou de tradução: mostra onde a forma antiga ainda está, a pessoa escolhe, e a troca é feita.
// Devolve a resposta da API, ou null se a pessoa desistir.
export async function trocarTermo(obra, t) {
  const url = `/api/obras/${enc(obra)}/glossario/termo`, { textos } = await api(url, { method: "POST", body: t });
  if (!textos.length) return api(url, { method: "POST", body: { ...t, aplicar: true } });
  let r = null;
  await new Promise((ok) => modal(`<h2>${esc(t.term)}: “${esc(t.de)}” vira “${esc(t.para)}”</h2>
    <div class="mu peq" style="margin-bottom:8px">O glossário muda e os textos marcados também. Confira o artigo e a concordância.</div>
    <div class="rolagem">${textos.map((m, i) => `<label class="mudanca"><span class="linha" style="align-items:flex-start"><input type="checkbox" checked data-t="${i}"><span class="mu peq">${+m.cap.slice(3)} · ${+m.pagina} · ${m.rot}</span></span>
      <span><del>${esc(m.antes)}</del><br>${esc(m.depois)}</span></label>`).join("")}</div>
    <div class="rodape"><button class="btn" id="tX">Cancelar</button><button class="btn pri" id="tA"></button></div>`, (j) => {
    aoFechar = ok; const marc = () => $$("[data-t]", j).filter((c) => c.checked), conta = () => ($("#tA", j).textContent = marc().length ? `Trocar em ${marc().length}` : "Só no glossário");
    conta(); $$("[data-t]", j).forEach((c) => (c.onchange = conta)); $("#tX", j).onclick = fecharModal;
    $("#tA", j).onclick = async (e) => {
      const quais = marc().map((c) => textos[+c.dataset.t]).map((m) => [m.cap, m.pagina, m.id]); e.target.disabled = true;
      try { r = await api(url, { method: "POST", body: { ...t, aplicar: true, textos: quais } }); } catch (x) { aviso(x.message, true); }
      fecharModal();
    };
  }));
  return r;
}

// ---------------------------------------------------------------- tema e barra do topo
export const tema = { get: () => localStorage.getItem("kuroko.tema") || (matchMedia("(prefers-color-scheme: light)").matches ? "claro" : "escuro") };
export function aplicarTema(t) { document.documentElement.dataset.tema = t; localStorage.setItem("kuroko.tema", t);
  if (localStorage.getItem("kuroko.tema.janela") !== t) api("/api/config", { method: "POST", body: { tema: t } }).then(() => localStorage.setItem("kuroko.tema.janela", t)).catch(() => {});      // a barra de título da janela acompanha
}
aplicarTema(tema.get());
const simbolo = () => (tema.get() === "escuro" ? ICO.sol : ICO.lua);
const botaoTema = () => `<button class="btn ico fant" id="bTema" title="Tema claro/escuro">${simbolo()}</button>`;
export function trocarTema() { aplicarTema(tema.get() === "escuro" ? "claro" : "escuro"); const b = $("#bTema"); if (b) b.innerHTML = simbolo(); }
export const ligarTema = () => { $("#bTema")?.addEventListener("click", trocarTema); pintarVersao(); pintarAndando(); };
export function topo(migalha, direita = "") {
  return `<header class="topo"><a class="logo" href="#/"><img src="/static/icone.png" alt="">Kuroko</a>
    <nav class="migalha">${migalha}</nav><div class="espaco"></div><a class="btn peq fant andando" id="bAnda" hidden></a>${direita}<button class="btn peq nova-versao" id="bNovaV" hidden></button><a class="btn ico fant" href="#/ajustes" title="Ajustes" aria-label="Ajustes">${ICO.ajustes}</a>${botaoTema()}</header>`;
}

// ---------------------------------------------------------------- tradução em andamento, à vista em qualquer tela
export const duracao = (s) => (s < 60 ? `${s} s` : s < 3600 ? `${Math.floor(s / 60)} min${s < 600 && s % 60 ? ` ${s % 60} s` : ""}` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`);
export const capsDe = (j) => (j.capitulos.length === 1 ? "cap. " : "caps. ") + j.capitulos.map((c) => c.slice(3)).join(", ");
const PASSOS = [["ler", "Ler as páginas"], ["ia", "Traduzir"], ["letrear", "Limpar e letrear"], ["arquivos", "Gerar os arquivos"]];
export function passos(j) {
  const p = j.passo, k = p ? PASSOS.findIndex(([f]) => f === p.fase) : -1;
  return `<ol class="passos">${PASSOS.map(([, nome], i) => `<li class="${i < k ? "feito" : i === k ? "atual" : ""}">${i < k ? ICO.visto : ""}${nome}</li>`).join("")}</ol>
    <div class="mu peq" aria-live="polite">${!p ? (j.estado === "na fila" ? "Esperando a vez" : "Abrindo") : [p.texto || { ler: p.total ? `Página ${Math.min(p.feito + 1, p.total)} de ${p.total}` : "", ia: p.total > 1 ? `Parte ${Math.min(p.feito + 1, p.total)} de ${p.total} com a IA` : "Esperando a resposta da IA", letrear: `${p.feito} de ${p.total} páginas prontas`, arquivos: "CBZ e PDF de prova" }[p.fase],
      p.falta ? `faltam cerca de ${duracao(p.falta)} nesta etapa` : p.segundos >= 5 ? `há ${duracao(p.segundos)}` : ""].filter(Boolean).map(esc).join(" · ")}</div>`;
}
let andando = [];
function pintarAndando() {
  const b = $("#bAnda"), j = andando.find((x) => x.estado === "rodando") || andando[0]; if (!b) return;
  b.hidden = !j; if (!j) return;
  b.href = `#/obra/${enc(j.obra)}`; b.title = `${j.obra}, ${capsDe(j)}`; b.innerHTML = `<span class="anel" style="--p:${j.pct}"></span>${j.tipo === "redesenhar" ? "Redesenhando" : "Traduzindo"} ${j.pct}%`;
}
export async function verAndando() {
  let js; try { js = await api("/api/jobs?ativos=true"); } catch { return; }
  const acabou = andando.filter((a) => !js.some((j) => j.id === a.id)); andando = js; pintarAndando();
  for (const a of acabou) {
    if (location.hash.startsWith(`#/obra/${enc(a.obra)}`)) continue;            // a própria tela da obra já mostra
    try { const j = await api(`/api/jobs/${a.id}`); if (j.estado === "erro") aviso(`${j.obra}, ${capsDe(j)}: ${j.etapa}`, true); else if (j.estado === "concluído") aviso(`${j.obra}, ${capsDe(j)}: ${j.aviso ? "pronto, com textos sem tradução" : "pronto"}`, !!j.aviso); } catch { /* apagada */ }
  }
}

// ---------------------------------------------------------------- versão nova
let versao = null;
export async function verVersao() { try { versao = await api("/api/atualizacao"); } catch { /* sem aviso */ } pintarVersao(); }
function pintarVersao() {
  const b = $("#bNovaV"); if (!b || !versao) return;
  b.hidden = !versao.nova; b.textContent = versao.estado === "baixando" ? `Baixando ${versao.pct}%` : versao.estado === "pronta" ? "Reiniciar para atualizar" : `Versão ${versao.nova}`;
  b.title = versao.nova ? `Você usa a ${versao.versao}` : ""; b.onclick = janelaVersao;
}
const novidades = (t) => t.split("\n").map((l) => l.replace(/ by @\S+ in https?:\S+/, "").replace(/https?:\S+/g, "").replace(/[*#`]+/g, "").trim()).filter((l) => l && !/^(What's Changed|Full Changelog|New Contributors)/i.test(l));
export function janelaVersao() {
  const v = versao, corpo = () => v.estado === "baixando" ? `<div class="barra"><i style="width:${v.pct}%"></i></div><div class="mu peq" style="margin-top:6px">Baixando ${v.mb} MB. Pode continuar trabalhando.</div>`
    : v.estado === "pronta" ? "<div>Baixada e conferida. O Kuroko fecha, troca a versão e abre de novo. Seu trabalho está salvo.</div>"
      : v.estado === "erro" ? `<div class="erro-txt">${esc(v.erro)}</div>` : v.sozinho ? "<div>Suas obras e configurações ficam como estão.</div>" : "<div>Este Kuroko não veio do instalador do Windows. Baixe a versão nova na página do projeto.</div>";
  const nov = novidades(v.notas);
  modal(`<h2>Kuroko ${esc(v.nova)}</h2><div id="vC">${corpo()}</div>${nov.length ? `<h3>O que mudou</h3><ul class="novidades">${nov.slice(0, 12).map((l) => `<li>${esc(l)}</li>`).join("")}</ul>` : ""}
    <div class="rodape"><button class="btn" id="vX">${v.estado === "" ? "Depois" : "Fechar"}</button>${!v.sozinho ? `<a class="btn pri" href="${esc(v.pagina)}" target="_blank" rel="noopener">Abrir a página</a>` : `<button class="btn pri" id="vA" ${v.estado === "baixando" ? "disabled" : ""}>${v.estado === "pronta" ? "Reiniciar agora" : v.estado === "erro" ? "Tentar de novo" : "Atualizar"}</button>`}</div>`, (j) => {
    $("#vX", j).onclick = fecharModal;
    $("#vA", j) && ($("#vA", j).onclick = async (e) => {
      e.target.disabled = true;
      try {
        if (v.estado === "pronta") { await api("/api/atualizacao/instalar", { method: "POST" }); atualizando = true; return modal("<h2>Atualizando</h2><p>O Kuroko abre de novo sozinho em instantes.</p>"); }
        versao = await api("/api/atualizacao/baixar", { method: "POST" }); janelaVersao(); acompanhar();
      } catch (x) { aviso(x.message, true); e.target.disabled = false; }
    });
  });
}
export let atualizando = false;
function acompanhar() {
  setTimeout(async () => {
    await verVersao(); const aberta = $("#vC");
    if (versao.estado === "baixando") { const i = $("#vC .barra i"); if (i) i.style.width = `${versao.pct}%`; return acompanhar(); }
    if (aberta) janelaVersao(); else aviso(versao.estado === "pronta" ? "Versão nova pronta para instalar" : versao.erro, versao.estado === "erro");
  }, 1000);
}
export const quando = (t) => (t ? new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");
