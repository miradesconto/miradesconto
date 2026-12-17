'use strict';
// Hub editorial e artigo: melhorias progressivas. Sem JavaScript, todo o conteúdo e os links continuam visíveis.
(() => {
  const grid = document.querySelector('[data-bh-grid]');
  if (!grid) return;
  const cards = [...grid.querySelectorAll('.bh-card')];
  const featured = document.querySelector('[data-bh-featured]');
  const input = document.getElementById('bh-q');
  const form = document.querySelector('[data-bh-search]');
  const tabs = [...document.querySelectorAll('[data-bh-tipo]')];
  const topics = document.querySelector('[data-bh-topics]');
  const chips = topics ? [...topics.querySelectorAll('[data-bh-tema]')] : [];
  const status = document.querySelector('[data-bh-status]');
  const empty = document.querySelector('[data-bh-empty]');
  const moreWrap = document.querySelector('[data-bh-more-wrap]');
  const more = document.querySelector('[data-bh-more]');
  const PAGE = 12;
  const tipos = ['guias', 'comparativos', 'reviews'];
  const normalize = value => (value || '').normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase().trim();
  const index = cards.map(card => normalize(card.dataset.busca));
  const state = {tipo: 'todos', tema: 'todos', q: '', limit: PAGE};

  function render() {
    const words = normalize(state.q).split(/\s+/).filter(Boolean);
    const filtered = state.tipo !== 'todos' || state.tema !== 'todos' || words.length > 0;
    if (featured) featured.hidden = filtered;
    let matches = 0;
    cards.forEach((card, i) => {
      const ok = (state.tipo === 'todos' || card.dataset.tipo === state.tipo)
        && (state.tema === 'todos' || card.dataset.tema === state.tema)
        && words.every(word => index[i].includes(word))
        && (filtered || !card.hasAttribute('data-recente'));
      if (ok) matches++;
      card.hidden = !ok || matches > state.limit;
    });
    tabs.forEach(tab => tab.setAttribute('aria-current', String(tab.dataset.bhTipo === state.tipo)));
    chips.forEach(chip => chip.setAttribute('aria-pressed', String(chip.dataset.bhTema === state.tema)));
    if (empty) empty.hidden = matches > 0;
    if (moreWrap) moreWrap.hidden = matches <= state.limit;
    if (more) more.textContent = `Mostrar mais conteúdos (${matches - state.limit})`;
    if (status) status.textContent = filtered ? `${matches} ${matches === 1 ? 'conteúdo encontrado' : 'conteúdos encontrados'}` : '';
  }

  function set(changes, scroll) {
    Object.assign(state, changes, {limit: PAGE});
    render();
    if (scroll) document.getElementById('biblioteca-title')?.scrollIntoView({behavior: 'smooth', block: 'start'});
  }

  function fromLocation() {
    const hash = location.hash.slice(1);
    const params = new URLSearchParams(location.search);
    state.tipo = tipos.includes(hash) ? hash : 'todos';
    state.q = params.get('q') || '';
    if (input) input.value = state.q;
    state.limit = PAGE;
    render();
  }

  tabs.forEach(tab => tab.addEventListener('click', event => {
    event.preventDefault();
    const tipo = tab.dataset.bhTipo;
    history.replaceState(null, '', tipo === 'todos' ? location.pathname + location.search : '#' + tipo);
    set({tipo}, true);
  }));
  chips.forEach(chip => chip.addEventListener('click', () => set({tema: chip.dataset.bhTema})));
  document.querySelectorAll('[data-bh-reset]').forEach(btn => btn.addEventListener('click', () => {
    if (input) input.value = '';
    history.replaceState(null, '', location.pathname);
    set({tipo: 'todos', tema: 'todos', q: ''});
  }));
  let timer;
  input?.addEventListener('input', () => {clearTimeout(timer); timer = setTimeout(() => set({q: input.value}), 150);});
  form?.addEventListener('submit', event => {event.preventDefault(); set({q: input.value}, true);});
  more?.addEventListener('click', () => {
    const shown = cards.filter(card => !card.hidden).length;
    state.limit += PAGE;
    render();
    cards.filter(card => !card.hidden)[shown]?.querySelector('h3 a')?.focus({preventScroll: true});
  });
  window.addEventListener('hashchange', fromLocation);
  if (topics) topics.hidden = false;
  fromLocation();
})();

// Artigo: destaca no índice a seção que está sendo lida.
(() => {
  const toc = document.querySelector('[data-art-toc]');
  if (toc && matchMedia('(max-width: 1000px)').matches) toc.open = false;
  const links = [...document.querySelectorAll('[data-art-toc] a[href^="#"]')];
  if (!links.length || !('IntersectionObserver' in window)) return;
  const byId = new Map(links.map(link => [decodeURIComponent(link.hash.slice(1)), link]));
  const headings = [...byId.keys()].map(id => document.getElementById(id)).filter(Boolean);
  const observer = new IntersectionObserver(entries => {
    entries.forEach(entry => {
      if (!entry.isIntersecting) return;
      links.forEach(link => link.removeAttribute('aria-current'));
      byId.get(entry.target.id)?.setAttribute('aria-current', 'location');
    });
  }, {rootMargin: '0px 0px -70% 0px'});
  headings.forEach(h => observer.observe(h));
})();
