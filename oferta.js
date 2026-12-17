/* Página de oferta: esconde preço com mais de 24 horas e mostra a barra de compra no celular. */
'use strict';
(function () {
  var MAX_AGE = 24 * 60 * 60 * 1000;
  function stale(node) {
    var at = Date.parse(node.getAttribute('data-checked-at') || '');
    return !isFinite(at) || Date.now() - at > MAX_AGE;
  }
  var price = document.querySelector('[data-offer-price]');
  if (price && stale(price)) {
    price.textContent = 'Consultar preço na loja';
    price.classList.add('offer-price-muted');
    document.querySelectorAll('[data-offer-checked], .offer-old, .offer-verdict, [data-sticky-price]').forEach(function (n) { n.hidden = true; });
  }
  document.querySelectorAll('.offer-card-price[data-checked-at]').forEach(function (n) { if (stale(n)) n.hidden = true; });

  var cta = document.querySelector('[data-link-location="offer-main"]');
  var bar = document.querySelector('.offer-sticky');
  if (!cta || !bar || !('IntersectionObserver' in window)) return;
  new IntersectionObserver(function (entries) {
    var e = entries[0];
    bar.hidden = e.isIntersecting || e.boundingClientRect.top > 0;
  }).observe(cta);
})();
