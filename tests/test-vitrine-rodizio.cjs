'use strict';
/* Rodízio da vitrine: a página inicial não pode mostrar sempre os mesmos produtos. */
const fs = require('node:fs');
const assert = require('node:assert/strict');
const R = require('../vitrine-rodizio.js');

const H = 3600000;
const t = 500000 * H;

// girar
assert.deepEqual(R.girar([], t), []);
assert.deepEqual(R.girar([1], t), [1]);
const cinco = [1, 2, 3, 4, 5];
const copia = [...cinco];
assert.deepEqual(R.girar(cinco, t), R.girar(cinco, t + 1000), 'mesma hora, mesma ordem');
assert.notEqual(R.girar(cinco, t)[0], R.girar(cinco, t + H)[0], 'hora seguinte muda o primeiro');
assert.deepEqual([...R.girar(cinco, t)].sort(), copia, 'nada se perde');
assert.deepEqual(cinco, copia, 'não altera a entrada');
assert.equal(R.janela(t), 500000);
assert.equal(R.janela(t, 24), Math.floor(500000 / 24));

// porVendas
const itens = [];
['Setup', 'Gaming', 'Celulares'].forEach((g, gi) => {
  for (let i = 0; i < 4; i++) itens.push({ id: `${g}-${i}`, offerGroup: g, sales: (4 - i) * 1000 + gi });
});
const primeira = R.porVendas(itens, t);
assert.equal(primeira.length, 12);
assert.equal(new Set(primeira.map(p => p.id)).size, 12);
assert.equal(new Set(primeira.slice(0, 3).map(p => p.offerGroup)).size, 3, 'mistura categorias');
let topoNaFrente = 0;
const primeiros = new Set();
for (let h = 0; h < 24; h++) {
  const r = R.porVendas(itens, t + h * H);
  primeiros.add(r[0].id);
  if (['Setup-0', 'Gaming-0', 'Celulares-0'].every(id => r.slice(0, 6).some(p => p.id === id))) topoNaFrente++;
}
assert.ok(topoNaFrente >= 8, `mais vendidos aparecem na frente com frequência (${topoNaFrente}/24)`);
assert.ok(primeiros.size >= 2, 'o primeiro item muda ao longo do dia');
assert.deepEqual(R.porVendas([], t), []);
assert.equal(R.porVendas([{ id: 'x', category: 'A', sales: 'abc' }], t).length, 1, 'sales inválido não quebra');

// Mais vendido de cada categoria na frente na maioria das horas (uma rotação simples não passa)
const lideres = { Setup: 'Setup-0', Gaming: 'Gaming-0', Celulares: 'Celulares-0' };
const vezesNaFrente = { Setup: 0, Gaming: 0, Celulares: 0 };
for (let h = 0; h < 24; h++) {
  const r = R.porVendas(itens, t + h * H);
  for (const g of Object.keys(lideres)) if (r.find(p => p.offerGroup === g).id === lideres[g]) vezesNaFrente[g]++;
}
for (const g of Object.keys(lideres)) assert.ok(vezesNaFrente[g] >= 16, `${g}: mais vendido na frente em ${vezesNaFrente[g]}/24 horas`);
const vistos = new Set();
for (let h = 0; h < 24 * 4; h++) R.porVendas(itens, t + h * H).slice(0, 6).forEach(p => vistos.add(p.id));
assert.ok(vistos.size > 6, 'os demais itens também aparecem na frente ao longo dos dias');

// Início do topo: sempre um slide da Shopee, e diferente do mostrado antes na mesma visita
const slides = [{ id: 's1', loja: 'Shopee' }, { id: 'm1', loja: 'Mercado Livre' }, { id: 's2', loja: 'Shopee' }, { id: 'm2', loja: 'Mercado Livre' }];
for (let i = 0; i < 50; i++) {
  const idx = R.escolherInicio(slides, 's1');
  assert.equal(slides[idx].loja, 'Shopee');
  assert.notEqual(slides[idx].id, 's1');
}
assert.equal(R.escolherInicio([{ id: 's1', loja: 'Shopee' }], 's1'), 0, 'um só slide da Shopee repete');
assert.equal(R.escolherInicio([], null), 0);
const soML = slides.filter(s => s.loja !== 'Shopee');
assert.ok(R.escolherInicio(soML, null) < soML.length, 'sem Shopee usa qualquer slide');

// vendasTxt
assert.equal(R.vendasTxt(9272), '+9 mil vendidos');
assert.equal(R.vendasTxt(1000), '+1 mil vendidos');
assert.equal(R.vendasTxt(640), '+600 vendidos');
for (const v of [80, '9272', -5, null, undefined, 12.5, NaN]) assert.equal(R.vendasTxt(v), '', String(v));

// Integração com a página (verificações estáticas)
const html = fs.readFileSync('index.html', 'utf8');
const carrossel = fs.readFileSync('carrossel.js', 'utf8');
const ui = fs.readFileSync('interface.js', 'utf8');
assert.ok(html.includes('"sales":{{ item.sales | jsonify }}'), 'feed da Shopee leva as vendas');
const pos = nome => html.search(new RegExp('<script src="' + nome.replace('.', '\\.')));
assert.ok(pos('vitrine-rodizio.js') > 0, 'script do rodízio carregado');
assert.ok(pos('vitrine-rodizio.js') < pos('interface.js') && pos('vitrine-rodizio.js') < pos('carrossel.js'), 'rodízio antes de quem usa');
assert.ok(!carrossel.includes('fallbackSlides.length ? 0 :'), 'topo não começa sempre no 1º slide');
assert.ok(carrossel.includes('window.MiraRodizio') && /Rod\.girar\(/.test(carrossel) && carrossel.includes('Rod.escolherInicio('), 'topo gira os candidatos e escolhe o início');
const affordable = ui.slice(ui.indexOf('function affordableShopee'), ui.indexOf('function filteredProducts'));
assert.ok(affordable.includes('MiraRodizio.porVendas'), 'ofertas da hora por vendas + rodízio');
assert.ok(affordable.includes('window.MiraRodizio ? window.MiraRodizio.porVendas'), 'caminho normal é o rodízio por vendas; preço só no plano B');
const card = ui.slice(ui.indexOf('function makeCard'), ui.indexOf('function rotateOffers'));
assert.ok(card.includes('MiraRodizio.vendasTxt') && card.includes('sales-badge'), 'selo de vendas no cartão');

// "Fim de ano": rodízio diário em vez de 4 IDs fixos
const bloco = html.slice(html.indexOf('<div class="bf-home-products">'), html.indexOf('<p class="bf-home-note">'));
assert.ok(bloco.length > 100, 'bloco encontrado');
assert.ok(!html.includes('MLB5879140276,MLB4027229133'), 'sem lista fixa');
assert.ok(bloco.includes('site.data.ofertas_automaticas'), 'usa as ofertas mineradas');
assert.ok(bloco.includes('site.time | date: "%j"') && bloco.includes('modulo'), 'muda por dia');
assert.ok(bloco.includes("https://meli.la/") && bloco.includes('/assets/ofertas/'), 'só link de afiliado e foto local');

// Topo não exibe itens penalizados pelo sourceRank (cabo HDMI, miniatura, suporte de monitor)
assert.ok(/rank >= 0/.test(carrossel), 'topo filtra rank negativo antes de girar');

// Se vitrine-rodizio.js não carregar, a lista de ofertas continua funcionando
const vm = require('node:vm');
const ctx = { window: { MIRA_DATA: { products: [] }, location: { search: '' } }, URLSearchParams,
  document: { getElementById: id => ({ value: id === 'sortSelect' ? 'default' : '' }) }, MiraQuality: require('../qualidade.js') };
vm.createContext(ctx);
vm.runInContext(ui.slice(0, ui.indexOf('const categoryContainer')), ctx);
const agoraIso = new Date().toISOString();
const semModulo = ctx.affordableShopee([{ id: 'a', platform: 'shopee', price: 20, priceMax: 20, checkedAt: agoraIso, category: 'X' },
  { id: 'b', platform: 'shopee', price: 10, priceMax: 10, checkedAt: agoraIso, category: 'Y' }]);
assert.equal(semModulo.length, 2, 'ofertas da hora sem o módulo');
assert.ok(/window\.MiraRodizio/.test(card), 'cartão protegido contra módulo ausente');

// CI roda este teste
assert.ok(fs.readFileSync('.github/workflows/catalogo-check.yml', 'utf8').includes('node tests/test-vitrine-rodizio.cjs'), 'teste no CI');

console.log('vitrine-rodizio: ok');
