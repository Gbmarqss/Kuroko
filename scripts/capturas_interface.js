// Tira as capturas da interface usadas no README e em docs/interface.md.
// Uso: com o Kuroko rodando (python -m kuroko serve) e a obra "Kuroko Demo" na biblioteca:
//   node scripts/capturas_interface.js [http://127.0.0.1:8765] [docs/img/interface]
// Precisa do Playwright (npm i playwright && npx playwright install chromium).
const { chromium } = require('playwright');
const path = require('path');
const base = process.argv[2] || 'http://127.0.0.1:8765';
const pasta = process.argv[3] || path.join(__dirname, '..', 'docs', 'img', 'interface');
const cap = '#/obra/Kuroko%20Demo/cap/cap001';

(async () => {
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1440, height: 860 }, deviceScaleFactor: 2 });
  const erros = []; pg.on('pageerror', e => erros.push(e.message));
  const foto = async (nome) => { await pg.waitForTimeout(700); await pg.screenshot({ path: path.join(pasta, nome) }); console.log('ok', nome); };
  const semCaminho = (t) => pg.evaluate((x) => document.querySelectorAll('.mono').forEach((c) => (c.textContent = x)), t);   // sem o caminho desta máquina
  const ir = async (hash, tema, modo) => {
    await pg.goto(base + '/');
    await pg.evaluate(([t, m]) => { localStorage.setItem('kuroko.tema', t); if (m) localStorage.setItem('kuroko.modo', m); }, [tema, modo]);
    await pg.goto(base + '/' + hash); await pg.reload();
  };

  await ir('#/', 'claro'); await pg.waitForSelector('.cartao .mono'); await semCaminho('~/Kuroko'); await foto('inicio.png');
  await ir('#/obra/Kuroko%20Demo', 'claro'); await pg.waitForSelector('#app > *'); await foto('obra.png');

  await ir(cap, 'escuro', 'trad'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('editor-escuro.png');
  await ir(cap, 'claro', 'trad'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('editor-claro.png');
  await ir(cap, 'claro', 'let'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('letreiramento.png');
  await ir(cap, 'claro', 'rev'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=1'); await foto('revisao.png');
  await ir(cap, 'claro', 'qc'); await pg.waitForSelector('.fala'); await pg.keyboard.press('l'); await foto('qc-lado-a-lado.png');
  await ir(cap + '/exportar', 'claro'); await pg.waitForSelector('#ePsd'); await pg.locator('#eRot').evaluate((e) => e.closest('.cartao').scrollIntoView({ block: 'end' })); await semCaminho('~/Kuroko/Kuroko Demo');
  await foto('exportar.png');

  await b.close();
  if (erros.length) { console.error('erros na página:', erros); process.exit(1); }
})();
