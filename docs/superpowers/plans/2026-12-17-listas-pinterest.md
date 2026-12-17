# Listas para o Pinterest (parte B) — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 14 páginas `/lista/<tema>/` e um hub `/listas/`, com produtos da Shopee e do Mercado Livre e preço conferido. A automação de pins da Shopee passa a apontar para essas listas, e os preços da Shopee das listas são reconferidos a cada 6 horas.

**Architecture:** Um gerador puro, `integracoes/listas.py` (modelo de `campanha.py`), lê três fontes:
- `dados/listas.json` (definições);
- `_data/shopee_gamer_publicados.json` e `_data/ofertas_site.json` (produtos);
- `integracoes/pinterest/estado_escala.json` (itens com pin, que ficam fixos).

Ele escreve `_data/listas_site.json`, `_listas/*.md` e `docs/pinterest-listas.json`. O Jekyll exibe as listas. O publicador de pins usa `docs/pinterest-listas.json` para o destino. Um script novo reconfere os preços da Shopee item a item.

**Tech Stack:** Python 3.12 (unittest), Jekyll 3.10 / Liquid 4, JS sem dependências, GitHub Actions.

**Spec:** `docs/superpowers/specs/2026-12-17-listas-pinterest-design.md`

## Global Constraints

- **Preço:**
  - aparece só se foi conferido há até 24 horas, decidido no build (Liquid, `site.time`) e de novo no navegador;
  - a data e a hora vêm do Python (`oferta_dados.checked_text`, horário de Brasília);
  - mínimo e máximo diferentes viram "a partir de R$ x".
- **Nunca mostrar:** número de vendas, avaliação ou desconto nas páginas de lista.
- **Reprodutibilidade:** geradores sem relógio. `listas.py --check` precisa sair limpo depois de `listas.py`.
- **Links de loja:**
  - `target="_blank" rel="sponsored nofollow noopener noreferrer"`, `data-item-id`, `data-item-name`, `data-link-location="list-item"`;
  - aviso "Publicidade · link de afiliado" junto do botão.
- **Menu:** o menu principal não muda (`verify-built-site` exige `['/', '/blog/', '/sobre.html']`). As listas entram pela home e pelo rodapé.
- **Destino dos pins de lista:** `https://miradesconto.com.br/lista/<slug>/?item=<id>&utm_source=pinterest&utm_medium=organic_social&utm_campaign=lista&utm_content=<id>#p-<id>`. O `<id>` é `shopee-<item_id>`.
- **Itens com pin** (status `published` com link `/lista/<slug>/`) ficam sempre na lista do link, além do limite de 24 itens.
- **Dependência:** a branch parte de `oferta/pagina-pinterest` (PR #109). Usa `oferta_dados.short_name`, `brl`, `checked_text`, `history_summary` e os campos novos de `ofertas_site.json`.
- Rodar Python com `PYTHONUTF8=1` neste Windows. O CI é Linux.

## Review Focus

1. **Item da Shopee com preço inválido** (`price_min_brl` nulo, vazio, `"0"` ou mínimo > máximo): o cartão aparece sem preço, sem erro e sem `offers` no JSON-LD. Teste na Task 1 (`test_shopee_item_bad_price`).
2. **Pin antigo cujo item sumiu da fonte da Shopee:** o cartão fixo continua, sem preço, com "Este achado pode ter saído da loja". Teste na Task 1 (`test_pinned_missing_item_kept`).
3. **`?item=` com id que não está na página:** o aviso no topo aparece e a página não quebra. Conferência no navegador na Task 2 (Step 5).
4. **Lista do Pinterest indisponível ou atrasada no ar:** o publicador pula o item sem gravar estado. Teste na Task 4 (`test_pula_item_se_lista_no_ar_nao_tem_o_cartao`).
5. **API da Shopee fora do ar no meio da reconferência:** nada é gravado e o arquivo fica intacto. Teste na Task 5 (`test_falha_geral_nao_grava`).

---

### Task 1: Definições e gerador das listas

**Files:**
- Create: `dados/listas.json`
- Create: `integracoes/listas.py`
- Create: `tests/test_listas.py`

**Interfaces:**
- Produces, em `dados/listas.json`: `{"schemaVersion": 1, "lists": [{"slug","title","intro","seoTitle","description","shopeeKeywords":[...],"mlCategories":[...]}]}`, com as 14 listas da tabela do desenho, na mesma ordem.
- Produces, em `integracoes/listas.py`:
  - `LIMIT = 24`, `MIN_ITEMS = 3`, `SITE = 'https://miradesconto.com.br'`.
  - `shopee_item(row: dict) -> dict | None`. Retorna `None` sem `item_id`, `title`, `image_url` ou `affiliate_url`. Campos:
    - `id`: `'shopee-'+item_id`;
    - `itemId`, `shortName`, `store`: `'Shopee'`, `affiliateUrl`, `imageUrl`, `sales` (só para ordenar);
    - `price` (float, de `price_min_brl`), `priceText`, `priceCheckedAt`, `priceCheckedText`.
    - Os campos de preço ficam ausentes se o preço for inválido.
  - `ml_item(offer: dict) -> dict | None`. Retorna `None` se `availability != 'available'`. Campos: `id` (MLB…), `shortName`, `store`, `affiliateUrl`, `imageUrl`, `rank`, `detailUrl` (= `landingUrl`), e os campos de preço só se `priceVerified`.
  - `pinned_items(state: dict) -> dict[str, str]`: `item_id` da Shopee → `slug`, para posts `published` cujo `link` contém `/lista/<slug>/`.
  - `build_lists(definitions: list, shopee_rows: list, offers: dict, pinned: dict) -> list[dict]`. Cada lista é a definição mais `items`, `thin` (`len(items) < MIN_ITEMS`) e `count`.
    - **Ordem:** chave `(0 se tem preço senão 1, -int(dia AAAAMMDD de priceCheckedAt), -sales ou rank, id)`. Itens da Shopee usam `-sales`. Itens do ML usam `rank` (menor primeiro).
    - **Corte:** primeiro corta em `LIMIT`, depois acrescenta os fixados da lista que ficaram fora.
    - **Uma lista por item:** cada item entra só na primeira lista, na ordem do arquivo, cujo `shopeeKeywords` contém o `keyword` dele (ou cujo `mlCategories` contém a `category`). Item fixado vai sempre para a lista do pin.
    - **Item fixado ausente da fonte:** entra como `{'id','itemId','shortName': nome do estado ou 'Achado da Shopee','store':'Shopee','missing': True}`, sem preço e sem link de loja.
  - `destinations(lists: list) -> dict`: `{'shopee-<id>': {'slug': s, 'url': SITE+'/lista/<s>/?item=…&utm_…#p-…'}}` para todo item da Shopee que não seja `missing`, ordenado por chave.
  - `unlisted_keywords(definitions, shopee_rows) -> list[str]`: keywords da fonte que não estão em nenhuma lista, ordenadas.
  - `render(root=ROOT) -> dict[str, str]`: caminho → conteúdo de `_data/listas_site.json` (`{slug: lista}`, pretty), `_listas/<slug>.md` e `docs/pinterest-listas.json`.
  - `generate(check=False)`: escreve, ou com `--check` falha com `SystemExit('Listas desatualizadas: <arquivo>')`. Apaga `_listas/*.md` órfãos, como `campanha.generate`. Ao gravar, usar `write_bytes(text.encode())` para não converter para CRLF no Windows.
  - O front matter de `_listas/<slug>.md` tem `layout: "lista"`, `permalink: "/lista/<slug>/"`, `lista_id`, `title` (seoTitle) e `description`, com valores em JSON, como `_ofertas`.

- [ ] **Step 1: Write the failing tests** em `tests/test_listas.py`:
  - `test_definitions_valid`: 14 listas, slugs únicos e no formato `^[a-z0-9-]+$`, e toda `mlCategories` existe em `_data/ofertas_site.json`.
  - `test_shopee_item_price_text`: com mínimo `'92.90'` e máximo `'92.90'` → `priceText == 'R$ 92,90'`. Com `'10.00'` e `'25.00'` → `'a partir de R$ 10,00'`. `priceCheckedText` vem de `checked_at`.
  - `test_shopee_item_bad_price`: para `None`, `''`, `'0'` e `('30','20')`, o resultado não tem `price` nem `priceText`, mas tem `id`.
  - `test_ml_item_requires_available`: `availability='paused'` → `None`. Sem `priceVerified`, não há `priceText`.
  - `test_order_cap_and_unique`: 30 linhas da Shopee com o mesmo keyword, com preços e datas variados e algumas sem preço:
    - `count == 24`;
    - os sem preço vêm por último;
    - o dia mais recente vem antes;
    - no mesmo dia, mais vendido primeiro;
    - um keyword presente em duas listas põe o item só na primeira.
  - `test_pinned_beyond_cap_and_fixed_list`: um item fixado na lista B, cujo keyword pertence à lista A e que estaria fora do corte, aparece na lista B e não aparece na A.
  - `test_pinned_missing_item_kept`: item fixado que não está na fonte aparece com `missing: True`, sem `affiliateUrl` e sem preço. `destinations` não inclui esse item.
  - `test_pinned_items_parses_state`: posts com status `published` e `existing`, links de lista e de Shopee → só `published` com `/lista/` entram.
  - `test_thin_list`: lista com 2 itens → `thin is True`.
  - `test_destinations_url`: a URL tem exatamente o formato das Global Constraints.
  - `test_render_reproducible_and_check`: `render(ROOT) == render(ROOT)`. Todo slug tem arquivo `_listas/<slug>.md`. `docs/pinterest-listas.json` está em `files`.
  - `test_no_sales_in_output`: nenhum item de `_data/listas_site.json` gerado tem as chaves `sales`, `rating` ou `discount`. Remover `sales` na serialização, depois de ordenar.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `python -m unittest tests.test_listas -v`
  Expected: FAIL (`ModuleNotFoundError: listas`).

- [ ] **Step 3: Implementar** `dados/listas.json`, com as intros de 2 linhas em tom neutro e sem prometer preço, e `integracoes/listas.py`.

- [ ] **Step 4: Rodar, gerar e checar**
  Run: `python -m unittest tests.test_listas -v && python integracoes/listas.py && python integracoes/listas.py --check && python -c "import sys;sys.path.insert(0,'integracoes');import listas,json;print(listas.unlisted_keywords(json.load(open('dados/listas.json',encoding='utf-8'))['lists'], json.load(open('_data/shopee_gamer_publicados.json',encoding='utf-8'))))"`
  Expected: OK. O `--check` sai sem erro e imprime as keywords fora das listas (registrar no ledger para o resumo final).

- [ ] **Step 5: Commit** dos arquivos da task mais as saídas geradas: `git commit -m "Gera listas temáticas a partir dos achados da Shopee e das ofertas"`.

---

### Task 2: Páginas de lista e hub

**Files:**
- Modify: `_config.yml` (coleção `listas: {output: true}`)
- Create: `_layouts/lista.html`, `_includes/lista-card.html`, `listas/index.html`, `lista.css`, `lista.js`
- Modify: `index.html` (link "Listas de achados" na seção editorial da home), `_includes/campanha-footer.html` (link "Listas"), `sitemap.xml` (`/listas/` e as listas com `thin == false`)

**Interfaces:**
- Consumes: `site.data.listas_site[page.lista_id]` da Task 1.
- Produces, com seletores fixos para a Task 3:
  - `h1.list-title`;
  - `article.list-card#p-<id>`;
  - preço `.list-price[data-checked-at]`;
  - botão de loja `a[data-link-location="list-item"]`;
  - `a.list-detail` (ML);
  - aviso `.list-missing-target[hidden]`;
  - seção `#outras-listas`.

- [ ] **Step 1: Layout `lista.html`** (base visual: `oferta.css`, mesma ordem e textos do desenho):
  - **Variáveis:** `now_s` e a idade por cartão, como em `_includes/oferta-card.html`.
  - **`<title>`:** `{{ l.seoTitle }} | MiraDesconto`. Com `l.thin`: `<meta name="robots" content="noindex,follow">`; sem ele: `index,follow,max-image-preview:large`.
  - **Metadados:** canonical, description, `og:type=website`, `og:title` e `og:image` com a foto do primeiro item que tiver imagem.
  - **Breadcrumb:** Início (`/`) › Listas (`/listas/`) › título. JSON-LD `BreadcrumbList` com `item` nas posições 1 e 2.
  - **JSON-LD `CollectionPage`:** `mainEntity` `ItemList`, com `ListItem` (position, `item` `Product`: name, image, url = `detailUrl` absoluto ou URL da lista + `#p-<id>`). `offers` só com preço de até 24 horas.
  - **Cartão:**
    - `missing` → foto, se houver, nome e "Este achado pode ter saído da loja", sem botão;
    - ML → também `a.list-detail` "Detalhes e histórico →" para `detailUrl`.
  - **Lista fina:** antes da grade, a mensagem "Poucos achados neste tema agora. Veja outras listas:" e `#outras-listas`.
  - **Scripts:** `/lista.js`, `/analytics-config.js` e `/analytics.js?v=20261216affiliates2`. O nav é `{% include campanha-nav.html %}` e o rodapé é `campanha-footer.html`.

- [ ] **Step 2: `lista.js`:**
  1. esconde `.list-price` com mais de 24 horas (mesma função `stale` de `oferta.js`);
  2. lê `?item=`; se `#p-<item>` existe, adiciona a classe `is-target` e rola até ele (`scrollIntoView({block:'center'})`); se não existe, mostra `.list-missing-target`.

- [ ] **Step 3: Hub `listas/index.html`:** `layout: null`, `permalink: /listas/`.
  - Uma grade com as listas que não são finas: título, intro, `count` achados e até 3 fotos.
  - JSON-LD `CollectionPage` + `ItemList` das URLs.
  - Title "Listas de achados por tema | MiraDesconto", canonical, description.

- [ ] **Step 4: Links e sitemap.**
  - Home: um cartão "Listas de achados" na grade `.editorial-grid`, apontando para `/listas/`.
  - Rodapé: link "Listas".
  - `sitemap.xml`: `<url><loc>…/listas/</loc></url>` e um laço em `site.listas`, pulando as finas via `site.data.listas_site[entry.lista_id].thin`.

- [ ] **Step 5: Build e navegador**
  - Run: build Jekyll em `<scratch>/site` (Ruby em `C:\Ruby33-x64\bin`) e servir com `python -m http.server`.
  - Abrir em 375px e 1440px:
    - `/listas/`;
    - `/lista/organizacao-casa/`;
    - `/lista/games/`, que mistura as lojas;
    - `/lista/organizacao-casa/?item=shopee-22998524934#p-shopee-22998524934`, que deve destacar o cartão;
    - `/lista/organizacao-casa/?item=shopee-1#p-shopee-1`, que deve mostrar o aviso;
    - uma lista fina, se houver, para conferir o `noindex`.
  - Expected: sem rolagem lateral, preço com data e botões com aviso.

- [ ] **Step 6: Commit** — `git commit -m "Páginas de lista e hub de listas para o Pinterest"`.

---

### Task 3: Verificação do HTML das listas

**Files:**
- Modify: `tests/verify-built-site.py`

**Interfaces:**
- Consumes: os seletores da Task 2, `_data/listas_site.json` e `built_at` (já calculado no bloco de ofertas).

- [ ] **Step 1: Adicionar o bloco de checagens** para cada lista em `_data/listas_site.json`:
  - página `lista/<slug>/index.html` com 1 `h1`, canonical igual à URL e description;
  - JSON-LD contém `CollectionPage` e `BreadcrumbList`;
  - todo `offers.price` do `ItemList` é igual ao preço do item nos dados, e o `priceCheckedAt` está a até 24 horas de `built_at`;
  - `thin` ↔ `noindex` presente;
  - links internos existem;
  - todo `a[data-link-location="list-item"]` tem `rel` com `sponsored`;
  - nenhum texto `vendid` na página (vendas);
  - o hub `listas/index.html` só linka `/lista/<slug>/` existentes e não finos.
  - Saída: `OK: N listas e hub com dados, preço até 24h e links válidos`.

- [ ] **Step 2: Ver falhar e passar.** Rodar contra uma cópia do build da Task 2 com um preço trocado no JSON-LD de uma lista. Depois rodar contra o build limpo.
  - Expected: primeiro `AssertionError`, depois todas as linhas `OK`.

- [ ] **Step 3: Commit** — `git commit -m "Verifica dados, preço e links das páginas de lista no HTML gerado"`.

---

### Task 4: Pins da Shopee apontando para as listas

**Files:**
- Modify: `integracoes/pinterest/escala/candidatos.py` (`candidatos`)
- Modify: `integracoes/pinterest/escala/publicar.py` (`run`, `_textos`, nova `confere_lista`)
- Modify: `integracoes/pinterest/PADRAO-QUALIDADE-PINS.md`, `integracoes/pinterest/README.md` (seção "Escala automática")
- Test: `tests/test_pinterest_escala.py`

**Interfaces:**
- Consumes: `docs/pinterest-listas.json` da Task 1.
- Produces:
  - `candidatos(rows, usados, destinos: dict | None = None)`: com `destinos`, só os itens com `'shopee-'+item_id` em `destinos`. Cada item ganha `destino` (URL) e `lista` (slug). `None` mantém o comportamento antigo, para não quebrar testes alheios.
  - `confere_lista(url: str, item_id: str) -> None`: baixa a URL (User-Agent `MiraDesconto-Pins/1.0`, timeout 25s) e exige `id="p-shopee-<item_id>"` no HTML. Caso contrário, `RuntimeError`.
  - `run(..., destinos=None, check_live=confere_lista)`. O `main` carrega `ROOT/'docs/pinterest-listas.json'` e passa em `destinos`.

- [ ] **Step 1: Write the failing tests** em `tests/test_pinterest_escala.py`, usando o `_run` existente com `destinos={'shopee-1': {'slug':'setup-gamer-barato','url':'https://miradesconto.com.br/lista/setup-gamer-barato/?item=shopee-1#p-shopee-1'}}` e `check_live=lambda url, item: None`:
  - `test_link_do_pin_e_a_lista`: o pin criado tem `link` igual à URL de `destinos`. O estado grava `link` com a URL da lista e `affiliate` com o link da Shopee.
  - `test_item_fora_das_listas_nao_vira_pin`: com só `shopee-2` em `destinos`, o `publicado` é `'2'`.
  - `test_pula_item_se_lista_no_ar_nao_tem_o_cartao`: `check_live` levanta `RuntimeError` para o item 1 → nenhum estado gravado para `'1'`, e publica o `'2'`, se estiver em `destinos`.
  - `test_duplicata_pelo_link_de_afiliado`: `ApiFalsa.existing` contém o link da Shopee do item 1 → status `existing`, sem POST.
  - `test_descricao_menciona_lista`: a descrição contém "lista do MiraDesconto" e o aviso de afiliado.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `python -m unittest tests.test_pinterest_escala -v`
  Expected: os 5 testes novos falham. Os antigos passam.

- [ ] **Step 3: Implementar.**
  - **Em `run`:**
    - `link = item.get('destino') or item['affiliate_url']`;
    - duplicata quando `normalize(link)` ou `normalize(item['affiliate_url'])` está em `existentes`;
    - `check_live(link, item['item_id'])` em `try`, antes de baixar a foto: em caso de erro, `print` e `continue`, sem `marcar`;
    - estado: `{'status', 'link': link, 'affiliate': affiliate_url, ...}`.
  - **`_textos`:** a legenda passa a ser `f"{titulo}: achado da Shopee com {vendas}. Veja este e outros achados na lista do MiraDesconto"`.
  - **Docs:**
    - em `PADRAO-QUALIDADE-PINS.md`, trocar o item "O link do pin deve levar diretamente…" pela regra nova, com a data 17/12/2026 e o motivo, mantendo a integridade dos links de afiliado dentro da página;
    - no README, explicar o destino de lista e a conferência no ar.

- [ ] **Step 4: Rodar e ver passar**
  Run: `python -m unittest tests.test_pinterest_escala -v`
  Expected: OK, todos.

- [ ] **Step 5: Commit** — `git commit -m "Pins da Shopee passam a levar à lista do tema no site"`.

---

### Task 5: Reconferência de preço da Shopee a cada 6 horas e automação

**Files:**
- Create: `integracoes/shopee/reconferir_listas.py`, `.github/workflows/shopee-precos-listas.yml`, `tests/test_reconferir_listas.py`
- Modify: `.github/workflows/mercadolivre-sync.yml`, `.github/workflows/shopee-afiliados.yml`, `.github/workflows/catalogo-check.yml`

**Interfaces:**
- Consumes: `afiliados.Shopee(app_id, secret)`, `afiliados.verified_product(api, shop_id, item_id) -> dict` (`price_min_brl`, `price_max_brl`) e `afiliados.ApiError`. Consome também `_data/listas_site.json`.
- Produces: `refresh(rows: list, listed_ids: set[str], api, now: datetime, pause: float = 0.5, limit: int = 250) -> tuple[list, dict]`.
  - Devolve novas linhas e um resumo `{'checked','updated','missing','errors'}`.
  - Item encontrado: atualiza `price_min_brl`, `price_max_brl` e `checked_at = now.isoformat()`.
  - `ApiError` de item: conta como `missing`, sem mexer no item.
  - Se as 5 primeiras chamadas falharem todas: `RuntimeError` (API fora), sem gravar.
  - `main()` lê os secrets `SHOPEE_APP_ID`/`SHOPEE_APP_SECRET` do ambiente, os ids das listas (itens Shopee não `missing` de `_data/listas_site.json`) e grava `_data/shopee_gamer_publicados.json` só se mudou (JSON no mesmo formato do arquivo atual: conferir indentação e `ensure_ascii` antes).

- [ ] **Step 1: Write the failing tests** em `tests/test_reconferir_listas.py`, com uma API falsa:
  - `test_atualiza_so_itens_das_listas`: 3 linhas, 2 listadas → só as 2 mudam o preço e o `checked_at`.
  - `test_item_nao_encontrado_fica_intacto`.
  - `test_falha_geral_nao_grava`: todas as chamadas levantam `ApiError` → `RuntimeError`.
  - `test_respeita_limite`: `limit=2` com 5 listadas → 2 consultas.

- [ ] **Step 2: Rodar e ver falhar**
  Run: `python -m unittest tests.test_reconferir_listas -v`
  Expected: FAIL (`ModuleNotFoundError`).

- [ ] **Step 3: Implementar** o script e os workflows:
  - **`shopee-precos-listas.yml`:**
    - `on: schedule: cron '40 */6 * * *'` e `workflow_dispatch`, `concurrency` igual ao de `shopee-afiliados.yml`;
    - passos: checkout, python 3.12, `python3 integracoes/shopee/reconferir_listas.py`, `python3 integracoes/listas.py`;
    - `git add _data/shopee_gamer_publicados.json _data/listas_site.json _listas docs/pinterest-listas.json`;
    - commit "Reconfere preços da Shopee nas listas" se houver diff, push com retry (copiar o bloco de `shopee-afiliados.yml`) e pedir o build do Pages.
  - **`mercadolivre-sync.yml`:** `python integracoes/listas.py` depois de `campanha.py`, e os mesmos caminhos no `git add` da linha 116.
  - **`shopee-afiliados.yml`:** `python3 integracoes/listas.py` antes do commit, e os caminhos no `git add` da linha 132.
  - **`catalogo-check.yml`:** `python integracoes/listas.py --check` ao lado do `campanha.py --check`. Na etapa "Confirmar geração reproduzível", rodar `listas.py` e acrescentar `_data/listas_site.json _listas docs/pinterest-listas.json` ao `git diff --exit-code`.

- [ ] **Step 4: Rodar**
  Run: `python -m unittest tests.test_reconferir_listas -v && python -c "import yaml" 2>/dev/null; for f in .github/workflows/shopee-precos-listas.yml .github/workflows/mercadolivre-sync.yml .github/workflows/shopee-afiliados.yml .github/workflows/catalogo-check.yml; do python -c "import sys,yaml;yaml.safe_load(open(sys.argv[1]))" $f && echo ok $f; done`
  Expected: OK e `ok` para os 4 workflows. Se `yaml` não estiver instalado, `pip install pyyaml` no scratch.

- [ ] **Step 5: Commit** — `git commit -m "Reconfere preços da Shopee das listas a cada 6 horas e gera listas nas sincronizações"`.

---

### Task 6: Suíte completa e publicação

- [ ] **Step 1:** Rodar a suíte do CI.
  - `python integracoes/catalogo.py check`, `python integracoes/campanha.py --check`, `python integracoes/listas.py --check`;
  - `python -m unittest discover -s tests`;
  - os comandos `node` e `python` de `catalogo-check.yml`;
  - build Jekyll e `verify-built-site.py`.
  - Expected: tudo OK.
- [ ] **Step 2:** `git fetch origin` e merge de `origin/main` e de `origin/oferta/pagina-pinterest`, se tiver mudado. Regenerar com `campanha.py` e `listas.py` se houver conflito em dados, e repetir o Step 1.
- [ ] **Step 3:** Revisão independente da branch inteira, e depois o push e o PR.
  - Base: `oferta/pagina-pinterest` enquanto o #109 não tiver merge; senão, `main`.
  - O corpo do PR informa:
    - a dependência do #109;
    - a mudança de regra dos pins;
    - os novos secrets usados (os mesmos da Shopee);
    - as keywords fora das listas;
    - o pedido para o dono rodar uma vez o workflow "shopee-precos-listas" manualmente depois do merge.
