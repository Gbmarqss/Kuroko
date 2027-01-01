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

  await ir('#/', 'claro'); await pg.waitForSelector('.obra img'); await foto('inicio.png');
  // só os nomes importam para a lista de conferência
  await pg.click('#bImp'); const [esc] = await Promise.all([pg.waitForEvent('filechooser'), pg.click('[data-imp=arquivos]')]);
  await esc.setFiles(['Gato Preto - Cap. 012', 'Gato Preto - Cap. 012.5', 'Gato Preto - Cap. 013', 'Kuroko Demo - Cap. 001', 'Kuroko Demo - Cap. 002'].map((n) => ({ name: n + '.cbz', mimeType: 'application/zip', buffer: Buffer.from('x') })));
  await pg.waitForSelector('.imp'); await pg.mouse.move(4, 400); await foto('importar.png'); await pg.click('#iX');
  await ir('#/obra/Kuroko%20Demo', 'claro'); await pg.waitForSelector('#app > *'); await foto('obra.png');

  await ir(cap, 'escuro', 'trad'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('editor-escuro.png');
  await ir(cap, 'claro', 'trad'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('editor-claro.png');
  await ir(cap, 'claro', 'let'); await pg.waitForSelector('.fala'); await pg.click('.fala >> nth=3'); await foto('letreiramento.png');
  await ir(cap + '/exportar', 'claro'); await pg.waitForSelector('#eEst >> text=Em dia'); await pg.locator('#eRot').evaluate((e) => e.closest('.cartao').scrollIntoView({ block: 'end' })); await semCaminho('~/Kuroko/Kuroko Demo');
  await foto('exportar.png');
  // dois erros de propósito para a fila ter o que mostrar; desfeitos em seguida
  const api = (url, method, corpo) => pg.evaluate(([u, m, c]) => fetch(u, { method: m, headers: { 'Content-Type': 'application/json' }, body: c && JSON.stringify(c) }).then((r) => { if (!r.ok) throw new Error(u + ' ' + r.status); }), [url, method, corpo]);
  const item = '/api/obras/Kuroko%20Demo/cap/cap001';
  await api(item + '/itens/001/1', 'PUT', { translation: 'ATRASADO.' }); await api(item + '/itens/001/4', 'PUT', { translation: 'W-WAIT... I FORGOT MY TICKET!' });
  await api(item + '/paginas/001/desenhar', 'POST');
  await ir(cap, 'claro', 'rev'); await pg.waitForSelector('.motivos'); await foto('revisao.png');
  await api(item + '/historico/desfazer', 'POST'); await api(item + '/historico/desfazer', 'POST'); await api(item + '/paginas/001/desenhar', 'POST');
  await ir(cap, 'claro', 'qc'); await pg.waitForSelector('.fala'); await pg.keyboard.press('l'); await foto('qc-lado-a-lado.png');

  // a prova como o cliente vê no celular
  await api(item + '/prova/arquivo', 'POST');
  const prova = await pg.evaluate(() => fetch('/api/obras/Kuroko%20Demo/arquivo/' + encodeURIComponent('Kuroko Demo - Cap. 001 [PT-BR] - Prova do cliente.html')).then((r) => r.text()));
  const cel = await b.newPage({ viewport: { width: 390, height: 760 }, deviceScaleFactor: 2, colorScheme: 'light' }); await cel.setContent(prova);
  await cel.locator('figure').click({ position: { x: 290, y: 70 } }); await cel.fill('#t', 'Aqui prefiro “Você se atrasou”.'); await cel.waitForTimeout(300);
  await cel.screenshot({ path: path.join(pasta, 'prova.png') }); console.log('ok prova.png');

  await b.close();
  if (erros.length) { console.error('erros na página:', erros); process.exit(1); }
})();
