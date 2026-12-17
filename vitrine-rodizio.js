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

  // Nota comercial (0 a 100) quando a coleta já a calculou; sem ela, vale o total de vendas.
  const nota = p => (Number.isFinite(p && p.score) ? p.score : -1);
  const melhorPrimeiro = (a, b) => nota(b) - nota(a) || vendas(b) - vendas(a);

  function porVendas(itens, now) {
    const grupos = new Map();
    for (const p of itens) {
      const g = (p && (p.offerGroup || p.category)) || 'Outros';
      if (!grupos.has(g)) grupos.set(g, []);
      grupos.get(g).push(p);
    }
    const nomes = girar([...grupos.keys()].sort(), now);
    // O mais vendido lidera a categoria em 2 de cada 3 horas (na outra, o 2º mais vendido);
    // os demais revezam por dia logo atrás, para também aparecerem na frente.
    const filas = nomes.map(g => {
      const ordem = grupos.get(g).sort(melhorPrimeiro);
      const lider = ordem.length > 1 && janela(now) % 3 === 2 ? ordem[1] : ordem[0];
      return [lider, ...girar(ordem.filter(p => p !== lider), now, 24)];
    });
    const resultado = [];
    const maior = Math.max(0, ...filas.map(f => f.length));
    for (let linha = 0; linha < maior; linha++) filas.forEach(f => { if (f[linha]) resultado.push(f[linha]); });
    return resultado;
  }

  function vendasTxt(sales) {
    if (!Number.isInteger(sales) || sales < 100) return '';
    return sales >= 1000 ? `+${Math.floor(sales / 1000)} mil vendidos` : `+${Math.floor(sales / 100) * 100} vendidos`;
  }

  // Topo: começa num slide da Shopee sorteado, evitando repetir o último mostrado na mesma visita.
  function escolherInicio(slides, anteriorId, aleatorio = Math.random) {
    const shopee = slides.map((s, i) => (s && s.loja === 'Shopee' ? i : -1)).filter(i => i >= 0);
    let pool = shopee.length ? shopee : slides.map((_, i) => i);
    const semRepetir = pool.filter(i => slides[i].id !== anteriorId);
    if (semRepetir.length) pool = semRepetir;
    return pool.length ? pool[Math.floor(aleatorio() * pool.length)] : 0;
  }

  const api = { janela, girar, porVendas, vendasTxt, escolherInicio };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else window.MiraRodizio = api;
})();
