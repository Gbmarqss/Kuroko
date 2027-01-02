// Painel de auditoria (Ctrl+Shift+S em qualquer tela): o que a máquina e a IA estão gastando e os últimos erros.
// Só pergunta ao servidor enquanto está aberto.
import { $, $$, ICO, api, aviso, duracao, esc, quando } from "./comum.js";

const PASSO = 2000, USO = 60000, CHAVE = "kuroko.auditoria";
const NOMES = { "claude-code": "Claude", codex: "ChatGPT", antigravity: "Gemini (Antigravity)", gemini: "Gemini (AI Studio)", openrouter: "OpenRouter", anthropic: "Claude API", local: "LLM local", nvidia: "NVIDIA", openai: "OpenAI (chave)", groq: "Groq", deepseek: "DeepSeek", mistral: "Mistral", cerebras: "Cerebras", together: "Together", outra: "Outro serviço" };
const pintado = {};
let el = null, relogio, dados = null, limites = {}, pedido = 0, abertos = new Set(), padrao = "";
const num = (n) => (n || 0).toLocaleString("pt-BR");
const mil = (n) => (n < 10000 ? num(n) : n < 1e6 ? `${num(Math.round(n / 1000))} mil` : `${(n / 1e6).toLocaleString("pt-BR", { maximumFractionDigits: 1 })} mi`);
const tam = (b) => { const u = b >= 2 ** 30 ? [2 ** 30, "GB"] : [2 ** 20, "MB"], v = b / u[0]; return `${v.toLocaleString("pt-BR", { maximumFractionDigits: v < 10 && u[1] === "GB" ? 1 : 0 })} ${u[1]}`; };
const barra = (nome, pct, texto) => `<div class="aud-m ${pct >= 95 ? "er" : pct >= 80 ? "av" : ""}"><span>${esc(nome)}</span><b>${esc(texto)}</b><div class="barra"><i style="width:${Math.max(0, Math.min(100, pct))}%"></i></div></div>`;
const linha = (nome, valor, dica = "") => `<div class="aud-l"${dica ? ` title="${esc(dica)}"` : ""}><span>${esc(nome)}</span><b>${esc(valor)}</b></div>`;

const maquina = (d) => { const m = d.maquina, k = m.disco; return `<h3>Computador</h3>
  ${barra("Processador", m.cpu, `${m.cpu}%`)}${barra("Memória", (100 * m.mem_usada) / m.mem_total, `${tam(m.mem_usada)} de ${tam(m.mem_total)}`)}
  ${k ? barra("Disco da biblioteca", 100 - (100 * k.livre) / k.total, `${tam(k.livre)} livres`) : ""}
  ${d.pastas ? linha("Biblioteca", tam(d.pastas.biblioteca)) + linha("Modelos baixados", tam(d.pastas.modelos), "Pasta de modelos do Hugging Face neste computador. Outros programas podem usar a mesma") : linha("Biblioteca e modelos", "somando")}`; };
const kuroko = (d) => `<h3>Kuroko</h3><table class="aud-t"><thead><tr><th>Processo</th><th>CPU</th><th>Memória</th></tr></thead><tbody>
  ${d.processos.map((p) => `<tr><td>${esc(p.nome)}</td><td>${num(p.cpu)}%</td><td>${tam(p.mem)}</td></tr>`).join("")}
  <tr class="tot"><td>Total</td><td>${num(Math.round(10 * d.processos.reduce((s, p) => s + p.cpu, 0)) / 10)}%</td><td>${tam(d.processos.reduce((s, p) => s + p.mem, 0))}</td></tr></tbody></table>
  ${linha("Tarefas", [["rodando", "rodando"], ["na fila", "na fila"], ["pausado", "paradas pelo limite"]].filter(([k]) => d.fila[k]).map(([k, n]) => `${d.fila[k]} ${n}`).join(", ") || "nenhuma")}
  ${linha("Resposta da interface", `${num(d.respostas.media)} ms`, d.respostas.pior ? `Mais lenta: ${d.respostas.pior.rota}, ${num(d.respostas.pior.ms)} ms` : "")}${linha("Aberto há", duracao(d.programa.aberto))}`;
const ia = (d) => { const h = d.ia.hoje, s = d.ia.semana, us = (v) => `US$ ${v.toLocaleString("pt-BR", { minimumFractionDigits: 2, maximumFractionDigits: v < 0.1 ? 4 : 2 })}`; return `<h3>IA hoje</h3>
  ${linha("Pedidos", num(h.pedidos) + (h.falhas ? ` (${h.falhas} com falha)` : ""))}${linha("Tokens", `${mil(h.in)} enviados, ${mil(h.out)} recebidos`, "O ChatGPT pelo Codex não informa tokens")}
  ${h.img ? linha("Imagens enviadas", num(h.img)) : ""}${linha("Esperando a IA", duracao(h.seg))}${h.usd ? linha("Custo", us(h.usd)) : ""}
  ${d.ia.modelos.length > 1 ? d.ia.modelos.map((m) => linha(`${NOMES[m.ia] || m.ia}${m.modelo ? ` · ${m.modelo.split(":").pop()}` : ""}`, `${num(m.pedidos)} pedidos`)).join("") : ""}
  ${linha("Últimos 7 dias", `${num(s.pedidos)} pedidos, ${mil(s.in + s.out)} tokens${s.usd ? `, ${us(s.usd)}` : ""}`)}
  ${Object.entries(limites).filter(([, u]) => u?.linhas.length).map(([p, u]) => `<div class="aud-g">Limite: ${esc(NOMES[p] || p)}</div>${u.linhas.map((l) => (l.usado == null ? linha(l.nome, l.texto) : barra(l.nome, l.usado, `${l.usado}%${l.volta ? `, volta ${quando(l.volta)}` : ""}`))).join("")}`).join("")}`; };
const chave = (e) => e.quando + e.texto;
const erros = (d) => `<h3>Erros e avisos</h3>${d.erros.length ? d.erros.map((e) => `<details class="aud-e n-${e.nivel}" data-k="${esc(chave(e))}" ${abertos.has(chave(e)) ? "open" : ""}><summary><time>${esc(e.quando.slice(8, 10))}/${esc(e.quando.slice(5, 7))} ${esc(e.quando.slice(11, 16))}</time><span>${esc(e.texto)}</span></summary>${e.detalhe ? `<pre class="mono">${esc(e.detalhe)}</pre>` : `<div class="mu peq">${esc(e.onde)}</div>`}</details>`).join("") : '<div class="mu">Nenhum registrado.</div>'}`;

function relatorio(d) {
  const m = d.maquina, h = d.ia.hoje;
  return [`Kuroko ${d.programa.versao}, ${d.programa.sistema}, Python ${d.programa.python}, aberto há ${duracao(d.programa.aberto)}`,
    `Processador ${m.cpu}% de ${m.nucleos} núcleos; memória ${tam(m.mem_usada)} de ${tam(m.mem_total)}${m.disco ? `; disco ${tam(m.disco.livre)} livres` : ""}`,
    ...d.processos.map((p) => `  ${p.nome}: CPU ${p.cpu}%, ${tam(p.mem)}, ${p.n} processo(s)`),
    `IA hoje: ${h.pedidos} pedidos, ${h.falhas} falhas, ${h.in} tokens enviados, ${h.out} recebidos, ${h.img} imagens, ${h.seg} s, US$ ${h.usd}`,
    ...d.ia.ultimos.map((u) => `  ${new Date(u.t * 1000).toLocaleString("pt-BR")} ${u.ia} ${u.modelo} ${u.in}/${u.out} tokens ${u.seg} s ${u.ok ? "ok" : u.limite ? "sem limite" : "falhou"}`),
    "", "Erros e avisos:", ...(d.erros.length ? d.erros.map((e) => `${e.quando} [${e.onde}] ${e.texto}\n${e.detalhe}`) : ["nenhum"])].join("\n");
}
async function copiar(t) {
  try { await navigator.clipboard.writeText(t); } catch {          // janela sem permissão para a área de transferência
    const a = document.createElement("textarea"); a.value = t; document.body.append(a); a.select(); document.execCommand("copy"); a.remove();
  }
  aviso("Relatório copiado");
}
function pintar() {
  if (!el || !dados) return;
  for (const [id, f] of [["aM", maquina], ["aK", kuroko], ["aI", ia], ["aE", erros]]) {
    const c = $(`#${id}`, el), h = f(dados); if (pintado[id] === h || getSelection()?.toString() && c.contains(getSelection().anchorNode)) continue;      // não desmancha o que está sendo copiado
    const y = c.scrollTop; c.innerHTML = pintado[id] = h; c.scrollTop = y;
  }
  $$("details", el).forEach((d) => (d.ontoggle = () => { if (d.open) abertos.add(d.dataset.k); else abertos.delete(d.dataset.k); }));
}
async function verLimites() {
  pedido = Date.now();
  if (!padrao) padrao = (await api("/api/sistema").catch(() => ({}))).provedor_padrao || "";
  for (const p of new Set([padrao, ...(dados?.ia.modelos || []).map((m) => m.ia)])) if (p) api(`/api/uso/${p}`).then((u) => { limites[p] = u; pintar(); }).catch(() => {});
}
async function bater() {
  clearTimeout(relogio); if (!el) return;
  if (!document.hidden) {
    try { dados = await api("/api/auditoria"); pintar(); } catch (e) { if (el && !dados) $("#aM", el).textContent = e.message; }
    if (Date.now() - pedido > USO) verLimites();
  }
  if (el) { clearTimeout(relogio); relogio = setTimeout(bater, PASSO); }
}
export function alternarAuditoria(abrir = !el) {
  if (abrir === !!el) return;
  if (!abrir) { el.remove(); el = null; clearTimeout(relogio); document.body.classList.remove("auditando"); sessionStorage.removeItem(CHAVE); dispatchEvent(new Event("resize")); return; }
  el = document.createElement("section"); el.className = "aud"; el.setAttribute("aria-label", "Auditoria"); for (const k in pintado) delete pintado[k]; padrao = ""; pedido = 0; limites = {};
  el.innerHTML = `<header>${ICO.maquina}<b>Auditoria</b><span class="espaco"></span><button class="btn peq fant" id="aC">${ICO.copiar}Copiar relatório</button><button class="btn peq fant" id="aP">${ICO.pasta}Abrir registros</button><button class="btn ico peq fant" id="aX" title="Fechar (Ctrl+Shift+S)" aria-label="Fechar">${ICO.fechar}</button></header>
    <div class="aud-c"><div id="aM"><h3>Computador</h3><div class="mu">Medindo</div></div><div id="aK"></div><div id="aI"></div><div id="aE"></div></div>`;
  document.body.append(el); document.body.classList.add("auditando"); sessionStorage.setItem(CHAVE, "1"); dispatchEvent(new Event("resize"));
  $("#aX", el).onclick = () => alternarAuditoria(false); $("#aC", el).onclick = () => dados && copiar(relatorio(dados));
  $("#aP", el).onclick = async () => { const r = await api("/api/registro/pasta", { method: "POST" }).catch((e) => ({ erro: e.message })); if (!r.ok) aviso(r.pasta ? `Está em ${r.pasta}` : r.erro, true); };
  bater();
}

// antes de todos os outros atalhos: no editor, Ctrl+S salva
addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.shiftKey && !e.altKey && e.key.toLowerCase() === "s") { e.preventDefault(); e.stopImmediatePropagation(); if (!e.repeat) alternarAuditoria(); }
}, true);
if (sessionStorage.getItem(CHAVE)) alternarAuditoria(true);          // continua aberto ao recarregar a tela

// erro da própria tela também vai para o registro
let enviados = 0; setInterval(() => (enviados = 0), 60000);
function registrar(texto, detalhe) {
  if (!texto || /ResizeObserver/.test(texto) || enviados++ >= 5) return;
  fetch("/api/registro", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ texto, detalhe }) }).catch(() => {});
}
addEventListener("error", (e) => registrar(e.message, e.error?.stack || `${e.filename}:${e.lineno}`));
addEventListener("unhandledrejection", (e) => registrar(String(e.reason?.message || e.reason), e.reason?.stack));
