// Peças usadas por todas as telas: chamadas à API, avisos, janelas, menus, tema e ícones.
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
  const a = $("#aviso"); a.textContent = msg; a.className = "aviso" + (erro ? " erro" : ""); a.hidden = false;
  clearTimeout(aviso.t); aviso.t = setTimeout(() => (a.hidden = true), erro ? 6000 : 2600);
}

let aoFechar = null;
export function modal(html, aoAbrir) {
  const m = $("#modal"); m.innerHTML = `<div class="janela">${html}</div>`; m.hidden = false;
  m.onclick = (e) => { if (e.target === m) fecharModal(); };
  aoAbrir && aoAbrir($(".janela", m));
  $("input,textarea,select", m)?.focus();          // na hora: o que for digitado logo já cai no campo
}
export function fecharModal() {
  $("#modal").hidden = true; $("#modal").innerHTML = "";
  const f = aoFechar; aoFechar = null; f && f();
}
// pergunta com botões [[valor, texto, classe]]; devolve o valor escolhido, ou null se a pessoa desistir
export const perguntar = (titulo, html, botoes) => new Promise((ok) => {
  let r = null;
  modal(`<h2>${titulo}</h2><div>${html}</div><div class="rodape"><button class="btn" data-r="">Cancelar</button>${botoes.map(([v, t, c]) => `<button class="btn ${c || ""}" data-r="${v}">${t}</button>`).join("")}</div>`, (j) => {
    aoFechar = () => ok(r);
    $$("[data-r]", j).forEach((b) => (b.onclick = () => { r = b.dataset.r || null; fecharModal(); }));
  });
});
// menu pequeno perto de um botão ou do mouse: itens = [[texto, função, perigo?]]
export function menu(x, y, itens) {
  const m = document.createElement("div"); m.className = "menu"; m.setAttribute("role", "menu");
  itens.forEach(([t, fn, perigo]) => {
    const b = document.createElement("button"); b.textContent = t; b.setAttribute("role", "menuitem"); if (perigo) b.className = "perigo";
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
export function aplicarTema(t) { document.documentElement.dataset.tema = t; localStorage.setItem("kuroko.tema", t); }
aplicarTema(tema.get());
const simbolo = () => (tema.get() === "escuro" ? "☀" : "☾");
const botaoTema = () => `<button class="btn ico fant" id="bTema" title="Tema claro/escuro">${simbolo()}</button>`;
export function trocarTema() { aplicarTema(tema.get() === "escuro" ? "claro" : "escuro"); const b = $("#bTema"); if (b) b.textContent = simbolo(); }
export const ligarTema = () => $("#bTema")?.addEventListener("click", trocarTema);
export function topo(migalha, direita = "") {
  return `<header class="topo"><a class="logo" href="#/"><img src="/static/icone.png" alt="">Kuroko</a>
    <nav class="migalha">${migalha}</nav><div class="espaco"></div>${direita}${botaoTema()}</header>`;
}
export const quando = (t) => (t ? new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "");

// ---------------------------------------------------------------- ícones (traço, 16 px)
const svg = (d) => `<svg viewBox="0 0 16 16" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
export const ICO = {
  sel: svg('<path d="M4 2.5 12 7.7 8.4 8.500 10.400 12.500 8.700 13.400 6.700 9.400 4 12z"/>'),
  nova: svg('<path d="M6 13H3a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v3M12 10v5M9.500 12.500h5"/>'),
  pincel: svg('<path d="M13.500 2.500 7.200 8.800M6.800 8.500c1.300.2 1.900 1 1.700 2.200-.3 1.900-2.200 2.900-5.500 2.600 1-.7 1-1.500 1.200-2.700.3-1.400 1.300-2.300 2.600-2.100z"/>'),
  desfazer: svg('<path d="M5.500 3 2.500 6l3 3M2.800 6H9a4 4 0 0 1 0 8H6"/>'),
  refazer: svg('<path d="M10.500 3l3 3-3 3M13.200 6H7a4 4 0 0 0 0 8h3"/>'),
  caixas: svg('<rect x="2.500" y="2.500" width="11" height="11" rx="1.500" stroke-dasharray="2.500 2"/>'),
  juntar: svg('<rect x="2" y="4.500" width="4" height="7" rx="1"/><rect x="10" y="4.500" width="4" height="7" rx="1"/><path d="M7 8h2"/>'),
  dividir: svg('<rect x="2.500" y="2.500" width="11" height="4" rx="1"/><rect x="2.500" y="9.500" width="11" height="4" rx="1"/>'),
  apagar: svg('<path d="M3 4.500h10M6.500 4.500V3h3v1.500M4.500 4.500l.6 8.500h5.800l.6-8.500"/>'),
  mais: svg('<path d="M8 3.500v9M3.500 8h9"/>'), menos: svg('<path d="M3.500 8h9"/>'),
  pontos: svg('<circle cx="3.500" cy="8" r=".8"/><circle cx="8" cy="8" r=".8"/><circle cx="12.500" cy="8" r=".8"/>'),
};
