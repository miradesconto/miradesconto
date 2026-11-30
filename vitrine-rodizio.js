/* Rodízio da vitrine: troca os produtos em destaque a cada hora, priorizando os mais vendidos.
 * Determinístico dentro da mesma hora (paginação e filtros não embaralham a lista). */
(function () {
  'use strict';
  const HORA = 3600000;

  function janela(now, horas = 1) {
    return Math.floor(now / (horas * HORA));
  }

  function girar(lista, now, horas = 1) {
    if (!lista.length) return [];
    const offset = janela(now, horas) % lista.length;
    return lista.slice(offset).concat(lista.slice(0, offset));
  }

  const vendas = p => (Number.isInteger(p && p.sales) && p.sales > 0 ? p.sales : 0);

  function porVendas(itens, now) {
    const grupos = new Map();
    for (const p of itens) {
      const g = (p && (p.offerGroup || p.category)) || 'Outros';
      if (!grupos.has(g)) grupos.set(g, []);
      grupos.get(g).push(p);
    }
    const nomes = girar([...grupos.keys()].sort(), now);
    const filas = nomes.map(g => girar(grupos.get(g).sort((a, b) => vendas(b) - vendas(a)), now));
    const resultado = [];
    const maior = Math.max(0, ...filas.map(f => f.length));
    for (let linha = 0; linha < maior; linha++) filas.forEach(f => { if (f[linha]) resultado.push(f[linha]); });
    return resultado;
  }

  function vendasTxt(sales) {
    if (!Number.isInteger(sales) || sales < 100) return '';
    return sales >= 1000 ? `+${Math.floor(sales / 1000)} mil vendidos` : `+${Math.floor(sales / 100) * 100} vendidos`;
  }

  const api = { janela, girar, porVendas, vendasTxt };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else window.MiraRodizio = api;
})();
