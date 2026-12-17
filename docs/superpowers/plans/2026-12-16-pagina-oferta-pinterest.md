# Página de oferta para tráfego do Pinterest — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transformar `/oferta/<id>/` numa página que vende para quem chega do Pinterest: preço com data e hora, histórico, parecidos, tratamento de anúncio pausado e Rich Pins.

**Architecture:** A coleta pública de cartões do Mercado Livre passa a registrar anúncio pausado no catálogo. O gerador `integracoes/campanha.py` enriquece `_data/ofertas_site.json` com nome curto, textos de preço, histórico resumido, veredito do Radar, disponibilidade e parecidos, e produz `docs/pins-pausados.json`. O layout Jekyll `_layouts/oferta.html` só exibe: decide no build se o preço tem até 24 horas, e um JS pequeno refaz essa checagem no navegador.

**Tech Stack:** Python 3.12 (unittest), Jekyll 3.10 / Liquid 4 (GitHub Pages), JS sem dependências, CSS.

**Spec:** `docs/superpowers/specs/2026-12-16-pagina-oferta-pinterest-design.md`

## Global Constraints

- Nada de preço, desconto, nota, "vendidos" ou histórico inventado. Todo preço exibido vem com data e hora da conferência.
- Página de oferta: o preço aparece se `priceVerified` e a conferência tiver **até 24 horas** (no build, via `site.time`, e no navegador). Fora disso: "Consultar preço na loja". A regra de 2 horas (`MAX_PRICE_AGE_HOURS`) fica intocada em `qualidade.py` e `gerar_radar.py`.
- O gerador não pode usar o relógio. O CI ("Confirmar geração reproduzível") roda `campanha.py` de novo e exige `git diff` vazio. Toda janela de tempo é relativa aos timestamps dos próprios dados.
- URLs `/oferta/<id>/` são permanentes. Oferta antiga continua gerada com `available=false`.
- Sem `aggregateRating`, `review`, `brand`, `rating` ou `salesText` na página ou no JSON-LD.
- Aviso "Publicidade · link de afiliado" junto a todo botão de loja. Links de loja com `rel="sponsored nofollow noopener noreferrer"` e `target="_blank"`.
- `rel`, `data-item-id` e `data-link-location` em todo link de loja. Locais: `offer-main`, `offer-sticky`, `offer-related`.
- Novos destinos de pin usam `utm_campaign=oferta`.
- **Ajuste ao desenho:** a API oficial de itens está bloqueada (HTTP 403 em `integracoes/mercadolivre/api-status.json`). O status "pausado" vem **só** do cartão público (`poly-component__paused`). O status vale até a próxima conferência do mesmo produto (não há relógio no gerador). Avisar o dono no PR.

## Review Focus

1. Produto sem `historico/<ID>.json`, ou com observações de um dia só: a página renderiza sem o bloco de histórico e sem erro de Liquid. Teste na Task 2 (`test_history_none_when_insufficient`) e na Task 4 (página de produto sem histórico no build).
2. Anúncio pausado: não mostra preço nem botão principal de loja, mostra "Este anúncio está pausado na loja" e os parecidos logo abaixo da foto. O JSON-LD traz `OutOfStock` e nenhum `price`. Testes na Task 1 (parser) e na Task 4 (página).
3. Preço com mais de 24 horas no build: "Consultar preço na loja", sem `offers.price` e sem `og:price:amount`. Teste na Task 4, com uma oferta de checagem antiga.
4. Categoria em que esta é a única oferta disponível: sem seção "Parecidos" (sem título vazio). Teste na Task 2 (`related_ids` vazio) e na Task 3 (layout condiciona a seção).
5. Nome com aspas, `&`, acentos ou emoji: título e H1 escapados, JSON-LD válido. Teste na Task 2 (`short_name`) e na Task 4 (o parse de JSON-LD de todas as ofertas no verificador falha se o JSON for inválido).

---

### Task 1: Detectar anúncio pausado no cartão público

**Files:**
- Modify: `integracoes/mercadolivre/product_card.py` (`extract`)
- Modify: `integracoes/mercadolivre/rebuild_catalog.py` (`refresh_one`)
- Modify: `integracoes/mercadolivre/public_prices.py` (`update`)
- Modify: `integracoes/catalogo.py` (`validate`: aceitar os novos campos)
- Test: `tests/test_public_prices.py`, `tests/test_listing_status.py` (novo)

**Interfaces:**
- Produces: `extract(...)` retorna também `'paused': bool`. Produto no catálogo ganha `listingStatus: 'active' | 'paused'` e `listingStatusCheckedAt: str` (ISO com fuso). Ausente = desconhecido.
- Produces: com `paused=True`, `refresh_one` devolve o produto com **preço e `priceCheck` anteriores intactos**, mais `listingStatus='paused'` e `listingStatusCheckedAt`. Com `paused=False`, o comportamento atual é mantido, mais `listingStatus='active'` e `listingStatusCheckedAt` igual ao `checkedAt`.
- Produces: em `public_prices.update`, produto pausado entra no resultado, mas **não** em `fresh_ids` nem na contagem `confirmed` (não entra na vitrine pela rotação).

- [ ] **Step 1: Write the failing tests** em `tests/test_listing_status.py`:
  - `test_extract_marks_paused_card`: HTML mínimo de um `poly-card` com título `<a class="poly-component__title" href="https://produto.mercadolivre.com.br/MLB-5174506341-x-_JM">`, bloco `poly-component__price` com `poly-price__current` 274 e `<span class="poly-component__paused">Anúncio pausado</span>` → `extract(html,'MLB5174506341','https://produto.mercadolivre.com.br/MLB-5174506341-x-_JM')['paused'] is True`.
  - `test_extract_active_card`: mesmo HTML sem o span → `paused is False` e `price == 274`.
  - `test_refresh_one_paused_keeps_price`: `refresh_one` com `fetch_affiliate_page` mockado devolvendo o HTML pausado e produto antigo `price=300, priceCheck={...300...}` → resultado com `price == 300`, `priceCheck` igual ao antigo, `listingStatus == 'paused'` e `listingStatusCheckedAt` igual ao `collected_at` passado.
  - `test_catalog_accepts_listing_status`: `catalogo.validate` não levanta erro para um produto com `listingStatus='paused'` e um `listingStatusCheckedAt` ISO válido, e levanta `ValueError` para `listingStatus='sold'`.
  - Em `tests/test_public_prices.py`, `test_paused_product_not_confirmed_nor_rotated`: `refresh_one` mockado devolve um produto com `listingStatus='paused'` → ele aparece em `updated['products']`, mas `apiSync.pricesConfirmed` não o conta.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `python -m unittest tests.test_listing_status tests.test_public_prices -v`
  Expected: FAIL (KeyError `'paused'` / asserts).

- [ ] **Step 3: Implementar**
  - `extract`: `paused = bool(card.find('poly-component__paused'))` no cartão exato, incluído na tupla de resultados (cartões conflitantes continuam conflitando).
  - `refresh_one`: com `observation['paused']`, devolver `dict(old, listingStatus='paused', listingStatusCheckedAt=checked.isoformat(timespec='seconds'))`, antes da checagem de `price_jump`.
  - `public_prices.update`: depois de `future.result()`, se `fresh.get('listingStatus') == 'paused'`, gravar em `result['products'][index]`, somar em `changed` se mudou e `continue` sem tocar em `confirmed`/`fresh_ids`.
  - `catalogo.validate`: se `listingStatus` existir, exigir valor em `('active','paused')` e `listingStatusCheckedAt` parseável por `datetime.fromisoformat`. Caso contrário, `ValueError(f'Status de anúncio inválido: {item_id}')`. Não mexer na regra "Cartão de preço não confirma estoque" (`available`/`availabilityStatus` seguem `None`/`'unknown'`).

- [ ] **Step 4: Rodar e ver passar**
  Run: `python -m unittest tests.test_listing_status tests.test_public_prices tests.test_catalogo -v && python integracoes/catalogo.py check`
  Expected: OK.

- [ ] **Step 5: Commit** — `git commit -m "Registra anúncio pausado lido no cartão público do Mercado Livre"` (arquivos desta task).

---

### Task 2: Enriquecer `ofertas_site.json` e gerar `pins-pausados.json`

**Files:**
- Create: `integracoes/oferta_dados.py` (funções puras)
- Modify: `integracoes/campanha.py` (`render`)
- Test: `tests/test_oferta_dados.py` (novo), `tests/test_campanha.py`

**Interfaces:**
- Consumes: `listingStatus` da Task 1; `historico/<ID>.json` (`{"observations":[{"at": ISO, "price": float, ...}]}`); `_data/radar.json` (`byId[id].label`, `.reason`).
- Produces, em `integracoes/oferta_dados.py`:
  - `brl(value: float) -> str`: `brl(589.9) == 'R$ 589,90'`, `brl(3752) == 'R$ 3.752,00'` (mesmo formato de `gerar_radar.money`).
  - `short_name(name: str, limit: int = 70) -> str`: remove o sufixo ` - Distribuidor Autorizado` (sem diferenciar maiúsculas) e espaços duplicados, e corta na última palavra inteira que caiba em `limit`, sem reticências.
  - `history_summary(observations: list[dict]) -> dict | None`: janela de 90 dias que termina na última observação. Um ponto por dia (último preço do dia, em ordem). `None` se houver menos de 2 dias. Retorna `{'days': int, 'observations': int, 'min','avg','max': float, 'minText','avgText','maxText': str, 'points': [{'x': float, 'y': float}]}`, com no máximo 30 pontos (amostragem uniforme que sempre inclui o primeiro e o último). `x` de 0 a 100 pela posição. `y = round(100*(max-p)/(max-min),2)`, ou 50 se `max == min`. Arredondar a 2 casas.
  - `availability(item: dict) -> str`: `'unavailable'` se `item.get('available') is False`; `'paused'` se `listingStatus == 'paused'`; senão `'available'`.
  - `related_ids(item_id: str, offers: dict[str, dict], limit: int = 4) -> list[str]`: mesma `category`, `availability == 'available'`, nunca o próprio. Ordem: com `priceVerified`, por `abs(preço - preço do item)` e depois por id; os sem preço vão para o fim, por id. Se o próprio item não tem preço, a ordem é só por id.
  - `paused_pins(root: Path, offers: dict[str, dict]) -> list[dict]`: varre `docs/pinterest-destinos.json` e `integracoes/pinterest/**/*.json` (ignorando JSON inválido). Para cada string que contém `/oferta/<id>/` (case-insensitive) ou que é igual ao `affiliateUrl` de uma oferta, liga à oferta. Lista as que têm `availability` em `('paused','unavailable')`. Linhas `{'file': relpath posix, 'url': str, 'id': str, 'name': str, 'status': str}`, sem duplicatas, ordenadas por `(id, file, url)`. Pasta ausente = lista vazia.
- Produces, em cada item de `_data/ofertas_site.json`: `shortName`, `store` (preenchido pelo domínio do `affiliateUrl` quando nulo), `priceVerified: bool` (`qualidade.usable_price(item, now=<checkedAt do item>)`), `priceCheckedAt` (de `priceCheck.checkedAt`, ou ausente), `priceText`, `oldPriceText` (só se `oldPrice > price`), `history` (ou ausente), `verdict: {'label','reason'}` (só se o id está no Radar), `availability`, `related: [ids]`. Removidos do item: `rating`, `salesText`.
- Produces: `files['docs/pins-pausados.json']` e `utm_campaign=oferta` em `docs/pinterest-destinos.json`.

- [ ] **Step 1: Write the failing tests** em `tests/test_oferta_dados.py`:
  - `test_brl`: os dois exemplos acima.
  - `test_short_name`: `'Apple iPhone 15 (128 GB) - Azul - Distribuidor Autorizado'` → `'Apple iPhone 15 (128 GB) - Azul'`. Um nome de 100 caracteres sai com `len <= 70` e sem cortar palavra. `'Caneca "Gamer" & Café 🎮'` fica inalterada.
  - `test_history_summary`: observações sintéticas em 3 dias (preços 100, 120, 80, com duas no 2º dia: 130 e depois 120) → `days == 3`, `min == 80`, `max == 120`, `points` com 3 itens, `points[0]['x'] == 0`, `points[-1]['x'] == 100`, y do 120 igual a 0 e y do 80 igual a 100.
  - `test_history_none_when_insufficient`: observações num único dia → `None`; lista vazia → `None`.
  - `test_history_caps_30_points_and_90_days`: 200 dias de observações diárias → `len(points) <= 30` e `days <= 91`.
  - `test_availability`: os três casos.
  - `test_related_ids`: 6 ofertas (2 categorias, uma pausada, uma sem preço) → exclui a própria, a pausada e a outra categoria, ordena por proximidade de preço e deixa a sem preço por último. Categoria com só o próprio item → `[]`.
  - `test_paused_pins`: pasta temporária com `docs/pinterest-destinos.json` apontando para `/oferta/mlb1/` e `integracoes/pinterest/fila.json` com o `affiliateUrl` da oferta `MLB2` → as duas pausadas aparecem; uma ativa não aparece; um arquivo JSON inválido é ignorado.
  - Em `tests/test_campanha.py`, `test_offer_fields_and_reproducible`: `files=render(ROOT)`; todo item de `_data/ofertas_site.json` tem `shortName`, `availability`, uma lista em `related` e não tem `rating`/`salesText`; todo destino de pin contém `utm_campaign=oferta`; `'docs/pins-pausados.json' in files`; `render(ROOT) == files`.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `python -m unittest tests.test_oferta_dados tests.test_campanha -v`
  Expected: FAIL (`ModuleNotFoundError: oferta_dados` / asserts).

- [ ] **Step 3: Implementar** as funções em `integracoes/oferta_dados.py` e, em `campanha.render`, depois de montar `mapping`:
  1. enriquecer cada item (histórico lido de `root/'historico'/f'{id}.json'`, se existir);
  2. calcular `related` numa segunda passada sobre o `mapping` completo;
  3. trocar `utm_campaign`;
  4. gravar `docs/pins-pausados.json` com `catalogo.dumps(..., pretty=True)`.

  O teste `test_generation_preserves_primary_catalog_shards` copia sem `historico/`, então o código precisa tolerar a pasta ausente.

- [ ] **Step 4: Rodar e ver passar; regenerar dados**
  Run: `python -m unittest tests.test_oferta_dados tests.test_campanha -v && python integracoes/campanha.py && python integracoes/campanha.py --check`
  Expected: OK; `--check` sem erro (reproduzível).

- [ ] **Step 5: Commit** — inclui `_data/ofertas_site.json`, `docs/pinterest-destinos.json` e `docs/pins-pausados.json` regenerados: `git commit -m "Enriquece dados das ofertas: preço, histórico, parecidos e pins pausados"`.

---

### Task 3: Novo layout da página de oferta

**Files:**
- Modify: `_layouts/oferta.html` (reescrita)
- Create: `oferta.css`, `oferta.js` (raiz do site, como `campanha.css`/`campanha.js`)
- Create: `_includes/oferta-card.html` (cartão de parecido)

**Interfaces:**
- Consumes: campos do item da Task 2 (`site.data.ofertas_site[page.product_id]`).
- Produces: marcação que a Task 4 verifica, com seletores fixos: `h1.offer-title`, `[data-offer-price]` com `data-checked-at="<ISO>"`, `a[data-link-location="offer-main"]`, barra `.offer-sticky` com `a[data-link-location="offer-sticky"]`, seção `#parecidos` com `a[data-link-location="offer-related"]`, gráfico `svg.offer-chart`.

- [ ] **Step 1: Escrever o layout** seguindo a ordem e o texto do desenho (seção 2):
  - variáveis Liquid `age = site.time|date:'%s' - p.priceCheckedAt|date:'%s'`, `show_price = p.priceVerified and p.availability == 'available' and age <= 86400`, `paused = p.availability != 'available'`;
  - `<title>`: `{{ p.shortName }} — preço e histórico | MiraDesconto`;
  - `description`: com `show_price`, `{{ p.shortName }} por {{ p.priceText }} (conferido em dd/mm/aaaa). Veja histórico de preço e opções parecidas.`; sem ele, a frase atual do front matter;
  - breadcrumb `Início › Ofertas (/) › {{ p.category }}` + JSON-LD `BreadcrumbList`;
  - JSON-LD `Product` (`name`, `image`, `category`, `url`) e, com `show_price`, `offers` (`Offer`, `price`, `priceCurrency` BRL, `availability` InStock, `url`, `priceValidUntil` = data de `priceCheckedAt` + 1 dia); com `paused`, `offers` só com `availability` OutOfStock;
  - `og:type=product`, `og:price:amount`/`og:price:currency` e `product:availability` só com `show_price`; `robots` `index,follow,max-image-preview:large`;
  - selo do veredito (`p.verdict.label`, com `p.verdict.reason` em texto menor), só se `show_price` e `p.verdict`;
  - "Antes de comprar": a checklist atual, mantida, e "Ler o guia →" quando houver `p.guideUrl`;
  - gráfico: `<svg class="offer-chart" viewBox="0 0 100 40" role="img" aria-label="Menor {{minText}}, média {{avgText}}, maior {{maxText}} em {{days}} dias">` com `polyline` (y × 0,4);
  - parecidos via `_includes/oferta-card.html`, só se `p.related.size > 0`; com `paused`, a seção vai logo após a foto;
  - scripts: só `/afiliados.js` (manter apenas se ele trata cliques em `data-item-id`; conferir lendo o arquivo), `/oferta.js`, `/analytics-config.js` e `/analytics.js`. Saem `produtos.js`, `produtos-extras.js`, `qualidade.js` e `campanha.js`.

- [ ] **Step 2: `oferta.js`** (sem dependências): (a) se `Date.now() - Date.parse(data-checked-at) > 24h`, troca o texto de `[data-offer-price]` por "Consultar preço na loja", esconde `[data-offer-checked]` e o preço da barra; (b) `IntersectionObserver` no botão `offer-main`: mostra `.offer-sticky` quando ele sai da tela; sem suporte, a barra fica oculta.

- [ ] **Step 3: `oferta.css`** mobile-first no padrão visual de `blog/editorial-v2.css` (cores `--ink`/`--green`, cantos 14–16px). Barra fixa embaixo, só em `max-width: 760px`, com `padding-bottom` no `main` para não cobrir o rodapé.

- [ ] **Step 4: Build local e conferência visual**
  Run: `jekyll build -d <scratch>/site` (Ruby em `C:\Ruby33-x64\bin`), servir `<scratch>/site` e abrir `/oferta/mlb4508706691/` em 375px e 1440px, além de uma oferta pausada (de `docs/pins-pausados.json`) e uma sem histórico.
  Expected: build sem erro; preço com data; barra aparece ao rolar no celular; pausada sem botão e com parecidos no topo; sem rolagem horizontal.

- [ ] **Step 5: Commit** — `git commit -m "Nova página de oferta: preço conferido, histórico, parecidos e barra de compra"`.

---

### Task 4: Verificação do HTML gerado das ofertas

**Files:**
- Modify: `tests/verify-built-site.py`

**Interfaces:**
- Consumes: seletores e regras da Task 3; `_data/ofertas_site.json`.

- [ ] **Step 1: Adicionar checagens** (para cada `_ofertas/*.md`, página `oferta/<id>/index.html`):
  - 1 `h1`, canonical igual à URL, 1 description não vazia; JSON-LD contém `Product` e `BreadcrumbList` (o parser já falha com JSON inválido);
  - se o `Product` tem `offers.price`, ele é igual a `ofertas_site[id].price`, existe `og:price:amount` com o mesmo valor e `priceCheckedAt` está a até 24 horas do instante do build (o `<lastmod>` da home em `sitemap.xml`, que é `site.time`). Isso cobre o Review Focus 3: ofertas com conferência antiga não podem ter `offers.price`;
  - se `availability != 'available'`: nenhum `a[data-link-location="offer-main"]` e `offers.availability` termina em `OutOfStock`;
  - todo `href` interno da página existe em `_site` (reaproveitar a lógica de links do bloco editorial);
  - nenhum texto "Black Friday" no breadcrumb;
  - `print('OK: N ofertas com Product, preço coerente e links válidos')`.
  - a mensagem `OK` informa quantas ofertas saíram com e sem preço.

- [ ] **Step 2: Rodar contra o build da Task 3**
  Run: `PYTHONIOENCODING=utf-8 python tests/verify-built-site.py <scratch>/site`
  Expected: todas as linhas `OK`, incluindo a nova, com contagens de ofertas com e sem preço > 0.

- [ ] **Step 3: Suite completa** (a mesma do CI, sem rede)
  Run: `python integracoes/catalogo.py check && python integracoes/campanha.py --check && python -m unittest discover -s tests && node test-catalogo.cjs && node blog/verify.cjs && node tests/test-site-ui.cjs`
  Expected: tudo OK.

- [ ] **Step 4: Commit** — `git commit -m "Verifica Product, preço e links das páginas de oferta no HTML gerado"`.

---

### Task 5: Publicação

- [ ] **Step 1:** `git fetch origin && git merge origin/main` (resolver conflitos em dados regenerados rodando `python integracoes/campanha.py` de novo) e repetir o Step 3 da Task 4.
- [ ] **Step 2:** `git push -u origin oferta/pagina-pinterest` e abrir o PR para `main`. O corpo do PR inclui: o resumo, o ajuste "pausado vem do cartão público (API de itens com 403)", o pedido para o dono validar um link `/oferta/...` no Pinterest Rich Pins Validator depois do merge, e o conteúdo de `docs/pins-pausados.json`.
