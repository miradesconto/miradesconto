'use strict';
/* Busca, ordenação e "mostrar mais". Sem JavaScript, todos os produtos continuam visíveis. */
(() => {
  const secoes = document.getElementById('achadosSecoes');
  const plano = document.getElementById('achadosPlano');
  if (!secoes || !plano) return;
  const $ = id => document.getElementById(id);
  const limpar = t => String(t || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const todos = [...new Map([...secoes.querySelectorAll('.achados-grupo .achado')].map(c => [c.dataset.shopeeItem, c])).values()];
  const numero = (c, campo, vazio) => { const n = parseFloat(c.dataset[campo]); return Number.isFinite(n) ? n : vazio; };
  const abrir = grade => { grade.querySelectorAll('.achado[hidden]').forEach(c => { c.hidden = false; }); grade.parentElement.querySelector('.achados-mais')?.remove(); };
  secoes.querySelectorAll('.achados-grade[data-limite]').forEach(grade => {
    const extras = [...grade.children].slice(Number(grade.dataset.limite));
    if (!extras.length) return;
    extras.forEach(c => { c.hidden = true; });
    const botao = document.createElement('button');
    botao.type = 'button'; botao.className = 'achados-mais';
    botao.textContent = `Mostrar mais ${extras.length}`;
    botao.addEventListener('click', () => { abrir(grade); extras[0].querySelector('a')?.focus(); });
    grade.after(botao);
  });
  function atualizar() {
    const termos = limpar($('achadosBusca').value).split(/\s+/).filter(Boolean);
    const ordem = $('achadosOrdem').value;
    const ativo = termos.length > 0 || ordem !== '';
    secoes.hidden = ativo; plano.hidden = !ativo;
    if (!ativo) { plano.replaceChildren(); $('achadosResultado').textContent = ''; $('achadosVazio').hidden = true; return; }
    const achados = todos.filter(c => { const texto = limpar(c.dataset.busca); return termos.every(t => texto.includes(t)); });
    achados.sort((a, b) => ordem === 'preco' ? numero(a, 'preco', Infinity) - numero(b, 'preco', Infinity) || 0
      : ordem === 'vendas' ? numero(b, 'vendas', 0) - numero(a, 'vendas', 0)
      : numero(b, 'nota', 0) - numero(a, 'nota', 0));
    plano.replaceChildren(...achados.map(c => { const copia = c.cloneNode(true); copia.hidden = false; return copia; }));
    $('achadosResultado').textContent = `${achados.length} ${achados.length === 1 ? 'produto' : 'produtos'}`;
    $('achadosVazio').hidden = achados.length > 0;
  }
  $('achadosBusca').addEventListener('input', atualizar);
  $('achadosOrdem').addEventListener('change', atualizar);
  document.querySelectorAll('.achados-departamentos a[href^="#"]').forEach(a => a.addEventListener('click', () => {
    if (!secoes.hidden) return;
    $('achadosBusca').value = ''; $('achadosOrdem').value = ''; atualizar();
  }));
  $('filtros').hidden = false;
  const q = new URLSearchParams(location.search).get('q');
  if (q) { $('achadosBusca').value = q.slice(0, 80); atualizar(); }
})();
