// Controles do programa no lugar dos que o navegador desenha: dicas, seletor de cor, número que se arrasta.
// Tudo por delegação no documento: as telas seguem escrevendo HTML comum (title, input color, input number).
import { ICO } from "./icones.js";
const cria = (html) => { const m = document.createElement("template"); m.innerHTML = html.trim(); return m.content.firstChild; };
const prende = (v, a, b) => Math.max(a, Math.min(v, b));

// põe el junto de r, do lado que couber
export function encostar(el, r, folga = 6) {
  const b = el.getBoundingClientRect(), baixo = r.bottom + folga + b.height <= innerHeight - 6;
  const z = +document.documentElement.style.zoom || 1;
  el.style.left = `${prende(r.left + r.width / 2 - b.width / 2, 6, innerWidth - b.width - 6) / z}px`;
  el.style.top = `${(baixo ? r.bottom + folga : Math.max(6, r.top - folga - b.height)) / z}px`;
}

// ---------------------------------------------------------------- dicas: o title vira uma dica nossa, com o atalho separado
let dica = null, espera = 0, dono = null, recente = 0;
function esconderDica() { clearTimeout(espera); if (dica) recente = Date.now(); dica?.remove(); dica = dono = null; }
function pedirDica(e) {
  const el = e.target.closest?.("[title], [data-dica]"); if (el === dono) return;
  esconderDica(); if (!el) return;
  if (el.title) { el.dataset.dica = el.title; if (!el.hasAttribute("aria-label") && !el.textContent.trim()) el.setAttribute("aria-label", el.title); }
  el.removeAttribute("title"); dono = el;
  if (e.type === "focusin" && !el.matches(":focus-visible") || e.type === "focusin" && el.matches("input, textarea, select")) return;
  espera = setTimeout(() => {
    if (!el.isConnected || !el.dataset.dica) return;
    const m = el.dataset.dica.match(/^(.*?)\s*\(((?:Ctrl|Shift|Alt|Espaço|Delete|\?|[A-Z0-9])(?:\+[^)]+)?)\)$/s);
    dica = cria('<div class="dica-ui" role="tooltip"></div>'); dica.append(m ? m[1] : el.dataset.dica);
    if (m) m[2].split("+").forEach((k) => { const t = document.createElement("kbd"); t.textContent = k; dica.append(t); });
    document.body.append(dica); encostar(dica, el.getBoundingClientRect());
  }, Date.now() - recente < 400 ? 60 : 500);
}
document.addEventListener("pointerover", pedirDica); document.addEventListener("focusin", pedirDica);
for (const ev of ["pointerdown", "keydown", "wheel"]) document.addEventListener(ev, esconderDica, { capture: true, passive: true });
document.addEventListener("focusout", esconderDica); addEventListener("hashchange", esconderDica);
new MutationObserver(() => { if (dono && !dono.isConnected) esconderDica(); }).observe(document.body, { childList: true, subtree: true });

// ---------------------------------------------------------------- cor
const paraHsv = (h) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255), v = Math.max(r, g, b), d = v - Math.min(r, g, b);
  return [d ? 60 * ((v === r ? (g - b) / d : v === g ? 2 + (b - r) / d : 4 + (r - g) / d) + 6) % 360 : 0, v ? d / v : 0, v];
};
const paraHex = ([h, s, v]) => "#" + [5, 3, 1].map((n) => { const k = (n + h / 60) % 6; return Math.round(255 * (v - v * s * Math.max(0, Math.min(k, 4 - k, 1)))).toString(16).padStart(2, "0"); }).join("");
const usadas = () => { try { return JSON.parse(localStorage.getItem("kuroko.cores")) || []; } catch { return []; } };
let fecharCor = null;
function abrirCor(campo) {
  fecharCor?.(); let hsv = paraHsv(campo.value), mudou = false;
  const amostras = [...new Set(["#000000", "#ffffff", ...usadas()])].slice(0, 9);
  const p = cria(`<div class="cor-ui" role="dialog" aria-label="Cor"><div class="cor-sv" tabindex="0" role="slider" aria-label="Saturação e brilho"><i></i></div>
    <input type="range" class="cor-h" min="0" max="359" aria-label="Matiz"><div class="linha"><span class="cor-am"></span><input type="text" class="cor-hex mono" maxlength="7" spellcheck="false" aria-label="Código da cor">${window.EyeDropper ? `<button class="btn ico" data-dica="Pegar uma cor da tela" aria-label="Pegar uma cor da tela">${ICO.contagotas}</button>` : ""}</div>
    <div class="cor-us">${amostras.map((c) => `<button style="background:${c}" data-c="${c}" aria-label="${c}"></button>`).join("")}</div></div>`);
  const [sv, mt, hx, am] = [".cor-sv", ".cor-h", ".cor-hex", ".cor-am"].map((s) => p.querySelector(s));
  const pinta = () => {
    const c = paraHex(hsv); sv.style.setProperty("--m", `hsl(${hsv[0]} 100% 50%)`); sv.firstChild.style.cssText = `left:${hsv[1] * 100}%;top:${(1 - hsv[2]) * 100}%`;
    mt.value = hsv[0]; am.style.background = c; if (document.activeElement !== hx) hx.value = c;
  };
  const usar = (n) => { hsv = n; mudou = true; campo.value = paraHex(hsv); campo.dispatchEvent(new Event("input", { bubbles: true })); pinta(); };
  const arrasta = (e) => { const r = sv.getBoundingClientRect(); usar([hsv[0], prende((e.clientX - r.left) / r.width, 0, 1), 1 - prende((e.clientY - r.top) / r.height, 0, 1)]); };
  sv.onpointerdown = (e) => { sv.setPointerCapture(e.pointerId); arrasta(e); }; sv.onpointermove = (e) => { if (sv.hasPointerCapture(e.pointerId)) arrasta(e); };
  sv.onkeydown = (e) => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key]; if (d) { e.preventDefault(); usar([hsv[0], prende(hsv[1] + d[0] / 50, 0, 1), prende(hsv[2] + d[1] / 50, 0, 1)]); } };
  mt.oninput = () => usar([+mt.value, hsv[1], hsv[2]]);
  hx.oninput = () => { const v = hx.value.trim().replace(/^#?/, "#"); if (/^#[0-9a-f]{6}$/i.test(v)) usar(paraHsv(v)); };
  p.querySelector(".cor-us").onclick = (e) => { const c = e.target.dataset.c; if (c) { usar(paraHsv(c)); fechar(); } };
  const pega = p.querySelector(".btn"); if (pega) pega.onclick = async () => { try { usar(paraHsv((await new EyeDropper().open()).sRGBHex)); fechar(); } catch { /* desistiu */ } };
  const fora = (e) => { if (!p.contains(e.target)) fechar(); };
  const tecla = (e) => { if (e.key === "Escape" || (e.key === "Enter" && !e.target.closest?.(".cor-ui button"))) { e.preventDefault(); e.stopPropagation(); fechar(); } else if (p.contains(e.target)) e.stopPropagation(); };
  function fechar() {
    p.remove(); removeEventListener("pointerdown", fora, true); removeEventListener("keydown", tecla, true); removeEventListener("hashchange", fechar); fecharCor = null; if (!mudou) return;
    localStorage.setItem("kuroko.cores", JSON.stringify([campo.value, ...usadas().filter((c) => c !== campo.value)].slice(0, 7))); campo.dispatchEvent(new Event("change", { bubbles: true }));
  }
  fecharCor = fechar; document.body.append(p); pinta(); encostar(p, campo.getBoundingClientRect()); hx.focus(); hx.select();
  addEventListener("pointerdown", fora, true); addEventListener("keydown", tecla, true); addEventListener("hashchange", fechar);
}
document.addEventListener("click", (e) => { if (e.target.matches?.("input[type=color]")) { e.preventDefault(); abrirCor(e.target); } });

// ---------------------------------------------------------------- número: arrastar o nome do campo muda o valor (como nos editores)
document.addEventListener("pointerdown", (e) => {
  const nome = e.target.closest?.("label.campo > span"), n = nome?.parentElement.querySelector("input[type=number]"); if (!n || n.disabled || e.button) return;
  const x = e.clientX, ini = +(n.value || n.placeholder.match(/\d+/)?.[0] || 0); let andou = false; nome.setPointerCapture(e.pointerId);
  nome.onpointermove = (m) => { const d = Math.round((m.clientX - x) / 2); if (!andou && !d) return; andou = true; n.value = prende(ini + d, n.min === "" ? -Infinity : +n.min, n.max === "" ? Infinity : +n.max); };
  nome.onpointerup = nome.onpointercancel = () => { nome.onpointermove = nome.onpointerup = nome.onpointercancel = null; if (!andou) return; nome.addEventListener("click", (c) => c.preventDefault(), { once: true }); n.dispatchEvent(new Event("change", { bubbles: true })); };
});

// o menu do botão direito do navegador só onde ele serve: colar e corretor nos campos, copiar o que foi selecionado
document.addEventListener("contextmenu", (e) => { if (!e.target.closest?.("input, textarea") && !String(getSelection())) e.preventDefault(); });
document.addEventListener("dragstart", (e) => { if (e.target.closest?.("a, img") && !e.target.closest("[draggable=true]")) e.preventDefault(); });
