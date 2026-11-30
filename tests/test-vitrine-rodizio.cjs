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
assert.ok(carrossel.includes('MiraRodizio.girar'), 'topo gira os candidatos');
const affordable = ui.slice(ui.indexOf('function affordableShopee'), ui.indexOf('function filteredProducts'));
assert.ok(affordable.includes('MiraRodizio.porVendas'), 'ofertas da hora por vendas + rodízio');
assert.ok(!/\.sort\(\(a,b\) => a\.price-b\.price/.test(affordable), 'não ordena mais pelo mais barato');
const card = ui.slice(ui.indexOf('function makeCard'), ui.indexOf('function rotateOffers'));
assert.ok(card.includes('MiraRodizio.vendasTxt') && card.includes('sales-badge'), 'selo de vendas no cartão');

// "Fim de ano": rodízio diário em vez de 4 IDs fixos
const bloco = html.slice(html.indexOf('<div class="bf-home-products">'), html.indexOf('<p class="bf-home-note">'));
assert.ok(bloco.length > 100, 'bloco encontrado');
assert.ok(!html.includes('MLB5879140276,MLB4027229133'), 'sem lista fixa');
assert.ok(bloco.includes('site.data.ofertas_automaticas'), 'usa as ofertas mineradas');
assert.ok(bloco.includes('site.time | date: "%j"') && bloco.includes('modulo'), 'muda por dia');
assert.ok(bloco.includes("https://meli.la/") && bloco.includes('/assets/ofertas/'), 'só link de afiliado e foto local');

console.log('vitrine-rodizio: ok');
