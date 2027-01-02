// O palco do editor: páginas em rolagem contínua (só as que estão perto da tela são carregadas), zoom livre
// e tudo o que se arrasta sobre a imagem: caixas, moldura do texto, pincel e apontamentos.
import { $, $$, esc } from "./comum.js";

const LADO = 24, PE = 60, VAO = 16, MIN_Z = 0.04, MAX_Z = 8;
const ALCAS = { n: [0, -1], s: [0, 1], e: [1, 0], w: [-1, 0], ne: [1, -1], nw: [-1, -1], se: [1, 1], sw: [-1, 1] };
const girar = (x, y, g) => { const a = (g * Math.PI) / 180, c = Math.cos(a), s = Math.sin(a); return [x * c - y * s, x * s + y * c]; };

export function criarPalco(el, st, cb) {
  let linhas = [], total = [0, 0], escalas = [], quieto = 0, quadro = 0, gesto = null, fantasma = null, empurro = null, fila = Promise.resolve();
  const montadas = new Map();            // índice da página -> elemento
  const esperado = new Map();            // "página#caixa" -> moldura e giro já mudados aqui e ainda não desenhados pelo servidor
  const pag = (k) => st.d.paginas[k], chave = (k, id) => `${pag(k)?.id}#${id}`;
  const pista = document.createElement("div"); pista.className = "pista"; el.replaceChildren(pista);
  const cursorP = document.createElement("div"); cursorP.className = "cursor-pincel"; cursorP.hidden = true;

  // ================================================================ medidas
  // espaço da barra de ferramentas, que flutua sobre a página: cresce com a interface e quando a barra quebra em duas linhas
  let TOPO = 60; const medirTopo = () => { const b = el.parentElement.querySelector(".ferramentas"); TOPO = Math.max(60, b ? Math.round(b.getBoundingClientRect().bottom - el.getBoundingClientRect().top + 8) : 0); };
  const colunas = () => (st.vista === "lado" ? 2 : 1);
  const vao = () => (st.vista === "cel" || (cb.tira && st.vista !== "lado") ? 0 : cb.tira ? 0 : VAO);
  function escalaDe(p) {
    if (st.vista === "cel") return Math.min(390, el.clientWidth) / p.w;
    if (typeof st.zoom === "number") return st.zoom;
    const n = colunas(), larg = Math.max(80, (el.clientWidth - 2 * LADO - (n - 1) * VAO) / n) / p.w;
    if (st.zoom === "largura") return cb.tira ? Math.min(larg, Math.max(1, 800 / p.w)) : larg;
    return Math.max(MIN_Z, Math.min(larg, Math.max(120, el.clientHeight - TOPO - 24) / p.h));
  }
  function calcular() {
    medirTopo(); const n = colunas(); let y = TOPO, maior = 0; linhas = []; escalas = st.d.paginas.map(escalaDe);
    st.d.paginas.forEach((p, k) => {
      const w = p.w * escalas[k], h = p.h * escalas[k], W = n * w + (n - 1) * VAO;
      linhas.push({ y, w, h, W }); y += h + vao(); maior = Math.max(maior, W);
    });
    total = [Math.max(el.clientWidth, maior + 2 * LADO), y + PE];
    linhas.forEach((l) => (l.x = (total[0] - l.W) / 2));
    pista.style.width = `${total[0]}px`; pista.style.height = `${total[1]}px`;
  }
  // refaz as medidas deixando o ponto (px, py) da tela sobre o mesmo ponto da página
  function medir(px = el.clientWidth / 2, py = el.clientHeight / 2) {
    const k = linhas.length ? naAltura(el.scrollTop + py) : -1, l = linhas[k];
    const fx = l ? (el.scrollLeft + px - l.x) / l.W : 0, fy = l ? (el.scrollTop + py - l.y) / l.h : 0;
    calcular();
    const m = linhas[k];
    if (m) { calar(); el.scrollLeft = m.x + fx * m.W - px; el.scrollTop = m.y + fy * m.h - py; }
    montadas.forEach((e, i) => posicionar(e, i)); atualizar(); cursor(); cb.zoomMudou();
  }
  function naAltura(y) {
    let a = 0, b = linhas.length - 1;
    while (a < b) { const m = (a + b + 1) >> 1; if (linhas[m].y <= y) a = m; else b = m - 1; }
    return Math.max(0, a);
  }
  const escala = () => escalas[st.pag] || 1;
  function zoom(f, px, py) {
    if (st.vista === "cel") return;
    st.zoom = Math.max(MIN_Z, Math.min(MAX_Z, escala() * f)); medir(px, py);
  }

  // ================================================================ páginas na tela
  const calar = () => { quieto = performance.now() + 200; };           // rolagem feita pelo programa não troca a página atual
  function posicionar(e, k) {
    const l = linhas[k]; if (!l) return;
    e.style.left = `${l.x}px`; e.style.top = `${l.y}px`;
    $$(".folha", e).forEach((f, i) => { f.style.width = `${l.w}px`; f.style.height = `${l.h}px`; f.style.left = `${i * (l.w + VAO)}px`; });
    caixasDe(k);
  }
  function atualizar() {
    if (!linhas.length) return;
    const alt = el.clientHeight, a = naAltura(el.scrollTop - alt), b = naAltura(el.scrollTop + 2 * alt);
    for (const [k, e] of montadas) if ((k < a || k > b) && gesto?.k !== k) { e.replaceWith(); montadas.delete(k); }
    for (let k = a; k <= b; k++) if (!montadas.has(k)) montar(k);
  }
  function montar(k) {
    const e = document.createElement("div"); e.className = "linha-pg"; e.dataset.k = k;
    const tipos = st.vista === "lado" ? ["input", "output"] : [st.vista === "orig" ? "input" : "output"];
    e.innerHTML = tipos.map((t) => `<div class="folha" data-tipo="${t}"><div class="camada"></div></div>`).join("");
    montadas.set(k, e); pista.append(e); posicionar(e, k); imagens(k);
  }
  const endereco = (tipo, p) => (tipo === "output" && p.traduzida ? `${cb.base}/img/output/${p.id}.png?v=${p.v}` : `${cb.base}/img/input/${p.id}.png?v=${p.v0}`);
  // troca a imagem só quando a nova já está pronta, sem piscar
  function imagens(k) {
    const p = pag(k), e = montadas.get(k); if (!e || !p) return;
    $$(".folha", e).forEach((f) => {
      const url = endereco(f.dataset.tipo, p); if (f.dataset.url === url) return;
      f.dataset.url = url; const im = new Image(); im.alt = `Página ${p.id}`; im.draggable = false; im.src = url;
      const por = () => {
        if (f.dataset.url !== url) return;
        const velha = $("img.pg", f); im.className = "pg"; velha ? velha.replaceWith(im) : f.prepend(im);
        if (f.dataset.tipo === "output") chegou(k);
      };
      im.decode().then(por, por);
      $(".rot", f)?.replaceWith();
      if (f.dataset.tipo === "output" && !p.traduzida && st.vista !== "cel") f.insertAdjacentHTML("beforeend", '<span class="rot">Ainda não traduzida</span>');
    });
  }
  // a página nova apareceu: some o que estava desenhado por cima esperando por ela
  function chegou(k) {
    if (gesto?.k === k) return;
    $$(".previa", montadas.get(k)).forEach((c) => c.replaceWith());
    if (!empurro) { for (const c of [...esperado.keys()]) if (c.startsWith(`${pag(k).id}#`)) esperado.delete(c); tirarFantasma(); }
    caixasDe(k); cb.rolou();
  }

  // ================================================================ caixas
  const naoTexto = (i) => ["legenda", "nota"].includes(i.estilo) || i.editado.modo === "legenda";
  const giroDe = (k, i) => esperado.get(chave(k, i.id))?.giro ?? i.editado.giro ?? i.giro ?? 0;
  const molduraDe = (k, i) => esperado.get(chave(k, i.id))?.box ?? i.editado.quadro?.map((v, n) => v + (i.editado.desl?.[n % 2] || 0)) ?? i.moldura ?? i.balao ?? i.box;
  function formaDe(k, i, tipo) {         // [caixa, giro] mostrada em cada folha
    if (tipo === "input" || !pag(k).traduzida && !esperado.has(chave(k, i.id))) return [i.box, 0];
    const mexida = esperado.has(chave(k, i.id)) || ["quadro", "desl", "giro"].some((c) => c in i.editado) || i.giro || naoTexto(i);
    return st.modo === "let" || mexida ? [molduraDe(k, i), giroDe(k, i)] : [i.balao || i.box, 0];
  }
  const editavel = () => st.modo === "let" && st.ferr === "sel" && ["trad", "lado"].includes(st.vista) && !st.segurando;
  function caixasDe(k) {
    const e = montadas.get(k), p = pag(k); if (!e || !p) return;
    const z = escalas[k], px = (v) => `${v * z}px`;
    $$(".folha", e).forEach((f) => {
      const cam = $(".camada", f); if (st.vista === "cel") { cam.innerHTML = ""; return; }
      const tipo = f.dataset.tipo;
      cam.innerHTML = p.itens.map((i) => {
        const [b, g] = formaDe(k, i, tipo), sel = k === st.pag && (i.id === st.sel || st.multi.has(i.id));
        const cls = cb.acaoDe(i) === "pendente" ? "pend" : cb.precisa(i) ? "rev" : "";
        const alcas = sel && i.id === st.sel && tipo === "output" && editavel() && p.traduzida && i.moldura;
        return `<div class="caixa ${cls} ${sel ? "sel" : ""} ${alcas ? "alcas" : ""}" data-id="${i.id}" title="${esc(i.ocr)}" style="left:${px(b[0])};top:${px(b[1])};width:${px(b[2] - b[0])};height:${px(b[3] - b[1])};${g ? `transform:rotate(${g}deg)` : ""}">
          <span class="num">${i.rot}</span>${alcas ? Object.keys(ALCAS).map((a) => `<i class="alca ${a}" data-a="${a}"></i>`).join("") + (naoTexto(i) && i.estilo !== "nota" ? "" : '<i class="alca giro" data-a="giro" title="Girar (Shift: de 15 em 15 graus)"></i>') : ""}</div>`;
      }).join("") + (st.modo === "qc" || st.modo === "rev" ? st.d.qc.filter((q) => q.page === p.id).map((q) => `<div class="pino ${q.estado}" data-q="${q.id}" style="left:${q.x}%;top:${q.y}%" title="${esc(q.texto)}"><b><span>${q.id}</span></b></div>`).join("") : "");
    });
  }
  const marcar = () => { el.dataset.modo = st.modo; montadas.forEach((_, k) => caixasDe(k)); if (editavel() && st.sel != null) camadaLimpa(st.pag); };
  function pintar(k, velha) {
    const p = pag(k); if (!p) return;
    if (velha && (velha.w !== p.w || velha.h !== p.h)) { calcular(); montadas.forEach((e, i) => posicionar(e, i)); }
    if (!velha) { esperado.clear(); tirarFantasma(); $$(".previa", montadas.get(k)).forEach((c) => c.replaceWith()); }
    caixasDe(k); imagens(k);
  }
  function refazer() {
    commitar(); esperado.clear(); tirarFantasma(); montadas.forEach((e) => e.replaceWith()); montadas.clear();
    el.classList.toggle("cel", st.vista === "cel"); el.classList.toggle("limpo", !st.caixas); el.dataset.modo = st.modo;
    medir();
  }

  // ================================================================ texto solto da página enquanto é arrastado
  const limpas = new Map();
  function camadaLimpa(k) {
    const p = pag(k); if (!p?.limpa) return null;
    const url = `${cb.base}/img/limpa/${p.id}.png?v=${p.limpa}`;
    if (!limpas.has(url)) { if (limpas.size > 3) limpas.delete(limpas.keys().next().value); const im = new Image(); im.src = url; limpas.set(url, im); }
    const im = limpas.get(url); return im.complete && im.naturalWidth ? im : null;
  }
  // o texto é a diferença entre a página pronta e a mesma página sem texto
  function criarFantasma(k, i) {
    tirarFantasma();
    const p = pag(k), limpa = camadaLimpa(k), folha = $('.folha[data-tipo="output"]', montadas.get(k)), pronta = folha && $("img.pg", folha);
    if (!limpa || !pronta?.naturalWidth || pronta.naturalWidth !== limpa.naturalWidth) return;
    const b = molduraDe(k, i), g = giroDe(k, i), cx = (b[0] + b[2]) / 2, cy = (b[1] + b[3]) / 2;
    const [ax, ay] = [Math.abs(girar(b[2] - b[0], 0, g)[0]) + Math.abs(girar(0, b[3] - b[1], g)[0]), Math.abs(girar(b[2] - b[0], 0, g)[1]) + Math.abs(girar(0, b[3] - b[1], g)[1])];
    const m = 10, x = Math.max(0, Math.floor(cx - ax / 2 - m)), y = Math.max(0, Math.floor(cy - ay / 2 - m));
    const w = Math.min(p.w, Math.ceil(cx + ax / 2 + m)) - x, h = Math.min(p.h, Math.ceil(cy + ay / 2 + m)) - y; if (w < 1 || h < 1) return;
    const tela = () => { const c = document.createElement("canvas"); c.width = w; c.height = h; c.className = "fantasma"; return c; };
    const fundo = tela(), texto = tela(), cf = fundo.getContext("2d", { willReadFrequently: true }), ct = texto.getContext("2d", { willReadFrequently: true });
    cf.drawImage(limpa, x, y, w, h, 0, 0, w, h); ct.drawImage(pronta, x, y, w, h, 0, 0, w, h);
    const a = cf.getImageData(0, 0, w, h).data, t = ct.getImageData(0, 0, w, h), d = t.data;
    for (let n = 0; n < d.length; n += 4) if (Math.max(Math.abs(d[n] - a[n]), Math.abs(d[n + 1] - a[n + 1]), Math.abs(d[n + 2] - a[n + 2])) < 14) d[n + 3] = 0;
    ct.putImageData(t, 0, 0);
    const z = escalas[k]; for (const c of [fundo, texto]) Object.assign(c.style, { left: `${x * z}px`, top: `${y * z}px`, width: `${w * z}px`, height: `${h * z}px` });
    texto.style.transformOrigin = `${(cx - x) * z}px ${(cy - y) * z}px`;
    $(".camada", folha).before(fundo, texto); fantasma = { k, id: i.id, texto, fundo, b, g, fixo: "tamanho" in i.editado };
  }
  function moverFantasma(b, g) {
    if (!fantasma) return;
    const f = fantasma, z = escalas[f.k], a = f.b, w = (b[2] - b[0]) / (a[2] - a[0]), h = (b[3] - b[1]) / (a[3] - a[1]);
    const e = f.fixo ? 1 : Math.min(w, h), dx = ((b[0] + b[2] - a[0] - a[2]) / 2) * z, dy = ((b[1] + b[3] - a[1] - a[3]) / 2) * z;
    f.texto.style.transform = `translate(${dx}px,${dy}px) rotate(${g - f.g}deg) scale(${e})`;
  }
  function tirarFantasma() { if (fantasma) { clearTimeout(fantasma.t); fantasma.texto.replaceWith(); fantasma.fundo.replaceWith(); fantasma = null; } }

  // grava a forma nova. Texto automático só anda (continua se ajustando ao balão); o resto ganha moldura própria
  function gravarForma(k, id, box, giro, soMover) {
    const pg = pag(k).id;
    if (fantasma) { clearTimeout(fantasma.t); fantasma.t = setTimeout(() => { esperado.clear(); tirarFantasma(); montadas.forEach((_, n) => caixasDe(n)); }, 12000); }
    fila = fila.then(() => {
      const n = st.d.paginas.findIndex((p) => p.id === pg), i = pag(n)?.itens.find((x) => x.id === id); if (!i) return;
      const e = i.editado, mud = {}, de = soMover.de, r = box.map(Math.round);
      if (giro !== (e.giro ?? 0)) { mud.giro = giro || null; if (i.estilo === "nota" && !e.quadro) mud.quadro = r; }
      if (box.some((v, x) => Math.round(v) !== Math.round(de[x]))) {
        if (soMover.sim && !e.quadro && !naoTexto(i)) mud.desl = [Math.round((e.desl?.[0] || 0) + box[0] - de[0]), Math.round((e.desl?.[1] || 0) + box[1] - de[1])];
        else { mud.quadro = r; if (e.desl) mud.desl = null; }
      }
      if (Object.keys(mud).length) return cb.mudar(n, i, mud);
      esperado.delete(chave(n, id)); tirarFantasma(); caixasDe(n);
    });
    return fila;
  }
  function empurrar([dx, dy]) {                 // setas: vários toques viram uma mudança só
    const k = st.pag, i = pag(k).itens.find((x) => x.id === st.sel); if (!i || !pag(k).traduzida || !i.moldura || !editavel()) return;
    if (empurro && empurro.id !== i.id) commitar();
    if (!empurro) { const b = molduraDe(k, i); empurro = { k, id: i.id, de: b, box: [...b], g: giroDe(k, i) }; criarFantasma(k, i); }
    empurro.box = empurro.box.map((v, n) => v + (n % 2 ? dy : dx)); mostrarForma(k, i.id, empurro.box, empurro.g);
    clearTimeout(empurro.t); empurro.t = setTimeout(commitar, 400);
  }
  function commitar() { if (!empurro) return; const e = empurro; clearTimeout(e.t); empurro = null; gravarForma(e.k, e.id, e.box, e.g, { sim: true, de: e.de }); }
  function mostrarForma(k, id, box, giro) {
    esperado.set(chave(k, id), { box, giro }); moverFantasma(box, giro);
    const z = escalas[k], c = $(`.folha[data-tipo="output"] .caixa[data-id="${id}"]`, montadas.get(k)); if (!c) return;
    Object.assign(c.style, { left: `${box[0] * z}px`, top: `${box[1] * z}px`, width: `${(box[2] - box[0]) * z}px`, height: `${(box[3] - box[1]) * z}px`, transform: giro ? `rotate(${giro}deg)` : "" });
  }

  // ================================================================ gestos do mouse
  const folhaEm = (alvo) => { const f = alvo.closest?.(".folha"); return f ? { f, k: +f.parentElement.dataset.k } : null; };
  const ponto = (e, g) => { const r = g.f.getBoundingClientRect(), z = escalas[g.k]; return [(e.clientX - r.left) / z, (e.clientY - r.top) / z]; };
  function baixou(e) {
    if (gesto) return;
    if (e.button === 1) { e.preventDefault(); comecar(e, { tipo: "mao", x: el.scrollLeft, y: el.scrollTop }); el.classList.add("mao"); return; }
    if (e.button !== 0) return;
    const r = el.getBoundingClientRect(); if (e.clientX > r.left + el.clientWidth || e.clientY > r.top + el.clientHeight) return;     // barra de rolagem
    if (document.activeElement && document.activeElement !== document.body) document.activeElement.blur();
    const onde = folhaEm(e.target), q = e.target.closest(".pino");
    if (st.vista === "cel") { if (onde) { const k = onde.k; e.preventDefault(); $('#vista [data-v="trad"]').click(); cb.paginaVista(k); irPara(k); } return; }
    if (q && st.ferr === "sel") { e.preventDefault(); if (onde.k !== st.pag) cb.paginaVista(onde.k); return cb.abrirQC(+q.dataset.q); }
    if (!onde) { if (st.ferr === "sel") cb.limparSelecao(); return; }
    e.preventDefault(); const k = onde.k, [x, y] = ponto(e, onde);
    if (st.modo === "qc") return cb.novoQC(k, +((x / pag(k).w) * 100).toFixed(2), +((y / pag(k).h) * 100).toFixed(2));
    if (st.ferr === "nova") {
      const c = document.createElement("div"); c.className = "laco"; $(".camada", onde.f).append(c); return comecar(e, { ...onde, tipo: "nova", x, y, c });
    }
    if (st.ferr === "pincel") return pintarCom(e, onde, x, y);
    const cx = e.target.closest(".caixa"); if (!cx) { cb.limparSelecao(); return cb.paginaVista(k); }
    const id = +cx.dataset.id, alca = e.target.closest(".alca")?.dataset.a, somar = e.shiftKey || e.ctrlKey || e.metaKey;
    if (!alca && (somar || k !== st.pag || id !== st.sel || st.multi.size)) cb.selecionar(k, id, somar);
    const i = pag(k).itens.find((v) => v.id === id);
    if (somar || !editavel() || onde.f.dataset.tipo !== "output" || !pag(k).traduzida || !i.moldura) return;
    commitar(); const de = molduraDe(k, i).slice(); comecar(e, { ...onde, tipo: "forma", id, alca, x, y, de, g: giroDe(k, i), box: de, giro: giroDe(k, i), andou: false });
  }
  function comecar(e, g) { gesto = { ...g, cx: e.clientX, cy: e.clientY }; addEventListener("pointermove", moveu); addEventListener("pointerup", soltou); addEventListener("pointercancel", cancelar); addEventListener("keydown", tecla, true); }
  function fimGesto() { const g = gesto; gesto = null; removeEventListener("pointermove", moveu); removeEventListener("pointerup", soltou); removeEventListener("pointercancel", cancelar); removeEventListener("keydown", tecla, true); el.classList.remove("mao"); return g; }
  function moveu(e) {
    const g = gesto; if (!g) return;
    if (g.tipo === "mao") { el.scrollLeft = g.x - (e.clientX - g.cx); el.scrollTop = g.y - (e.clientY - g.cy); return; }
    const p = pag(g.k), z = escalas[g.k], [x, y] = ponto(e, g);
    if (g.tipo === "nova") {
      const lim = (v, m) => Math.max(0, Math.min(m, v)); g.box = [lim(Math.min(x, g.x), p.w), lim(Math.min(y, g.y), p.h), lim(Math.max(x, g.x), p.w), lim(Math.max(y, g.y), p.h)];
      Object.assign(g.c.style, { left: `${g.box[0] * z}px`, top: `${g.box[1] * z}px`, width: `${(g.box[2] - g.box[0]) * z}px`, height: `${(g.box[3] - g.box[1]) * z}px` }); return;
    }
    if (g.tipo === "pincel") { for (const ev of e.getCoalescedEvents?.().length ? e.getCoalescedEvents() : [e]) riscar(g, ...ponto(ev, g)); return moverCursor(e); }
    if (!g.andou && Math.hypot(e.clientX - g.cx, e.clientY - g.cy) < 4) return;
    if (!g.andou) { g.andou = true; const i = p.itens.find((v) => v.id === g.id); criarFantasma(g.k, i); $("#flut")?.replaceWith(); }
    let dx = x - g.x, dy = y - g.y; const d = g.de, w = d[2] - d[0], h = d[3] - d[1], cx = (d[0] + d[2]) / 2, cy = (d[1] + d[3]) / 2;
    if (g.alca === "giro") {
      let a = (Math.atan2(y - cy, x - cx) * 180) / Math.PI + 90; a = e.shiftKey ? Math.round(a / 15) * 15 : Math.abs(((a + 540) % 360) - 180) < 2 ? 0 : a;
      g.giro = Math.round((((a + 540) % 360) - 180) * 10) / 10;
    } else if (g.alca) {
      const [sx, sy] = ALCAS[g.alca], [lx, ly] = girar(dx, dy, -g.g), nw = Math.max(10, w + sx * lx), nh = Math.max(10, h + sy * ly);
      const [mx, my] = girar((sx * (nw - w)) / 2, (sy * (nh - h)) / 2, g.g);       // o lado oposto fica parado
      g.box = [cx + mx - nw / 2, cy + my - nh / 2, cx + mx + nw / 2, cy + my + nh / 2];
    } else {
      if (e.shiftKey) Math.abs(dx) > Math.abs(dy) ? (dy = 0) : (dx = 0);
      dx = Math.max(10 - d[2], Math.min(p.w - 10 - d[0], dx)); dy = Math.max(10 - d[3], Math.min(p.h - 10 - d[1], dy));
      g.box = [d[0] + dx, d[1] + dy, d[2] + dx, d[3] + dy];
    }
    mostrarForma(g.k, g.id, g.box, g.giro);
  }
  function soltou() {
    const g = fimGesto(); if (!g || g.tipo === "mao") return;
    if (g.tipo === "nova") { g.c.replaceWith(); if (g.box && g.box[2] - g.box[0] >= 8 && g.box[3] - g.box[1] >= 8) cb.novaCaixa(g.k, g.box.map(Math.round)); return; }
    if (g.tipo === "pincel") return void cb.pincelada(g.k, { modo: g.modo, r: g.r, cor: g.cor, pts: g.pts.slice(0, 5000) });
    if (!g.andou) return;
    gravarForma(g.k, g.id, g.box, g.giro, { sim: !g.alca || g.alca === "giro", de: g.de }); cb.rolou();
  }
  function cancelar() {
    const g = fimGesto(); if (!g) return;
    g.c?.replaceWith(); if (g.tipo === "forma") { esperado.delete(chave(g.k, g.id)); tirarFantasma(); caixasDe(g.k); cb.rolou(); }
  }
  const tecla = (e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); cancelar(); } };

  // ================================================================ pincel
  function pintarCom(e, onde, x, y) {
    const p = pag(onde.k), P = st.pinc;
    if (e.altKey) {
      const im = $("img.pg", onde.f), c = document.createElement("canvas"); c.width = c.height = 1; if (!im?.naturalWidth) return;
      const t = c.getContext("2d"); t.drawImage(im, Math.floor((x * im.naturalWidth) / p.w), Math.floor((y * im.naturalHeight) / p.h), 1, 1, 0, 0, 1, 1);
      return cb.pegarCor("#" + [...t.getImageData(0, 0, 1, 1).data].slice(0, 3).map((v) => v.toString(16).padStart(2, "0")).join(""));
    }
    if (onde.f.dataset.tipo !== "output") return;
    const c = document.createElement("canvas"), z = escalas[onde.k], q = Math.min(1, 4096 / Math.max(p.w * z, p.h * z)) * z;      // prévia na resolução da tela
    c.width = Math.ceil(p.w * q); c.height = Math.ceil(p.h * q); c.className = `previa ${P.modo === "cor" ? "" : "leve"}`; $(".camada", onde.f).before(c);
    const t = c.getContext("2d"); t.scale(q, q); t.lineCap = t.lineJoin = "round"; t.lineWidth = 2 * P.r;
    t.strokeStyle = t.fillStyle = P.modo === "cor" ? P.cor : P.modo === "apagar" ? "#2bc4b3" : "#e9b44c";
    comecar(e, { ...onde, tipo: "pincel", c, t, modo: P.modo, r: P.r, cor: P.cor, pts: [] }); riscar(gesto, x, y);
  }
  function riscar(g, x, y) {
    const u = g.pts.at(-1), n = [Math.round(x), Math.round(y)];
    if (u && Math.hypot(n[0] - u[0], n[1] - u[1]) < Math.max(1, g.r / 5)) return;
    g.pts.push(n); g.t.beginPath();
    if (u) { g.t.moveTo(...u); g.t.lineTo(...n); g.t.stroke(); } else { g.t.arc(...n, g.r, 0, 7); g.t.fill(); }
  }
  function moverCursor(e) {
    const on = st.ferr === "pincel" && folhaEm(e.target); cursorP.hidden = !on && gesto?.tipo !== "pincel"; if (cursorP.hidden) return;
    const r = el.getBoundingClientRect(); cursorP.style.left = `${e.clientX - r.left + el.scrollLeft}px`; cursorP.style.top = `${e.clientY - r.top + el.scrollTop}px`;
  }
  function cursor() {
    el.dataset.ferr = st.ferr; const d = 2 * st.pinc.r * escala(); cursorP.style.width = cursorP.style.height = `${d}px`;
    cursorP.style.background = st.pinc.modo === "cor" ? st.pinc.cor + "80" : ""; if (st.ferr !== "pincel") cursorP.hidden = true;
  }

  // ================================================================ navegação
  function irPara(k) {
    const l = linhas[k]; if (!l) return;
    calar(); el.scrollTop = st.vista === "cel" || k === 0 ? l.y - (k ? 0 : TOPO) : l.y - 52; el.scrollLeft = (total[0] - el.clientWidth) / 2; atualizar();
  }
  const naTela = (k, b) => {              // retângulo da caixa em coordenadas da janela
    const l = linhas[k], z = escalas[k], r = el.getBoundingClientRect(), x = l.x + (st.vista === "lado" ? l.w + VAO : 0) - el.scrollLeft + r.left, y = l.y - el.scrollTop + r.top;
    return { left: x + b[0] * z, right: x + b[2] * z, top: y + b[1] * z, bottom: y + b[3] * z };
  };
  const formaVista = (k, id) => { const i = pag(k)?.itens.find((v) => v.id === id); return i && formaDe(k, i, st.vista === "orig" ? "input" : "output")[0]; };
  function itemNaTela(k, id) {
    const b = formaVista(k, id); if (!b || st.vista === "cel") return false;
    const c = naTela(k, b), r = el.getBoundingClientRect(); return c.bottom > r.top && c.top < r.bottom && c.right > r.left && c.left < r.right;
  }
  function mostrarItem(k, id) {
    const b = formaVista(k, id); if (!b || st.vista === "cel") return;
    const c = naTela(k, b), r = el.getBoundingClientRect(), mx = (c.left + c.right) / 2, my = (c.top + c.bottom) / 2; calar();
    if (my < r.top + 60 || my > r.bottom - 30) el.scrollTop += my - (r.top + r.bottom) / 2;
    if (mx < r.left + 10 || mx > r.right - 10) el.scrollLeft += mx - (r.left + r.right) / 2;
    atualizar();
  }
  function retangulo(ids) {
    const bs = ids.map((id) => formaVista(st.pag, id)).filter(Boolean).map((b) => naTela(st.pag, b)); if (!bs.length) return null;
    return { left: Math.min(...bs.map((b) => b.left)), top: Math.min(...bs.map((b) => b.top)), right: Math.max(...bs.map((b) => b.right)), bottom: Math.max(...bs.map((b) => b.bottom)) };
  }
  // Espaço: o original por cima, enquanto a tecla está apertada
  function original(sim) {
    el.classList.toggle("vendo-original", sim); $$(".por-cima", pista).forEach((i) => i.replaceWith()); if (!sim) return marcar();
    montadas.forEach((e, k) => { const f = $('.folha[data-tipo="output"]', e); if (!f || !pag(k).traduzida) return; const im = new Image(); im.className = "por-cima"; im.alt = ""; im.src = endereco("input", pag(k)); f.append(im); });
  }
  function rolou() {
    if (quadro) return;
    quadro = requestAnimationFrame(() => {
      quadro = 0; atualizar(); cb.rolou();
      if (performance.now() < quieto || gesto?.tipo === "forma") return;
      const a = el.scrollTop, b = a + el.clientHeight; let melhor = st.pag, m = 0;            // a página atual é a que ocupa mais da tela
      for (let k = naAltura(a); k < linhas.length && linhas[k].y < b; k++) { const v = Math.min(b, linhas[k].y + linhas[k].h) - Math.max(a, linhas[k].y); if (v > m + 1) { m = v; melhor = k; } }
      if (melhor !== st.pag) cb.paginaVista(melhor);
    });
  }
  const roda = (e) => {
    if (!e.ctrlKey && !e.metaKey) return;
    e.preventDefault(); const r = el.getBoundingClientRect(); zoom(Math.exp(-Math.max(-120, Math.min(120, e.deltaY * (e.deltaMode ? 30 : 1))) * 0.002), e.clientX - r.left, e.clientY - r.top);
  };
  const sumir = () => { if (gesto?.tipo !== "pincel") cursorP.hidden = true; };
  const obs = new ResizeObserver(() => { if (el.clientWidth && (el.clientWidth !== obs.w || el.clientHeight !== obs.h)) { obs.w = el.clientWidth; obs.h = el.clientHeight; if (linhas.length) medir(); } });
  el.append(cursorP); el.addEventListener("pointerdown", baixou); el.addEventListener("pointermove", moverCursor); el.addEventListener("pointerleave", sumir);
  el.addEventListener("scroll", rolou); el.addEventListener("wheel", roda, { passive: false }); obs.w = el.clientWidth; obs.h = el.clientHeight; obs.observe(el);

  return {
    pintar, marcar, refazer, medir: () => medir(), zoom, escala, cursor, irPara, mostrarItem, itemNaTela, retangulo, empurrar, original,
    arrastando: () => gesto?.tipo === "forma" && gesto.andou,
    fechar: () => { commitar(); if (gesto) cancelar(); obs.disconnect(); cancelAnimationFrame(quadro); tirarFantasma(); },
  };
}
