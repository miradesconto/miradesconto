/* Página de lista: esconde preço com mais de 24 horas e destaca o achado que veio do pin. */
'use strict';
(function () {
  var MAX_AGE = 24 * 60 * 60 * 1000;
  document.querySelectorAll('.list-price[data-checked-at]').forEach(function (node) {
    var at = Date.parse(node.getAttribute('data-checked-at') || '');
    if (!isFinite(at) || Date.now() - at > MAX_AGE) {
      var muted = document.createElement('p');
      muted.className = 'list-price-muted';
      muted.textContent = 'Ver preço na loja';
      node.replaceWith(muted);
    }
  });
  var wanted = new URLSearchParams(location.search).get('item');
  if (!wanted) return;
  var card = document.getElementById('p-' + wanted);
  if (card) {
    card.classList.add('is-target');
    card.scrollIntoView({ block: 'center' });
  } else {
    var notice = document.querySelector('.list-missing-target');
    if (notice) notice.hidden = false;
  }
})();
