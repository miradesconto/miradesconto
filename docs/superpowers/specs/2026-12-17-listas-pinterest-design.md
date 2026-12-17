# Listas para o Pinterest (parte B) — desenho

**Status:** aprovado pelo dono em 17/12/2026 ("Está certo, pode seguir").
**Depende de:** PR #109, a página de oferta (parte A). Esta branch parte de `oferta/pagina-pinterest` e reaproveita `integracoes/oferta_dados.py` e os campos novos de `_data/ofertas_site.json`.

## Por que

Quase todo o tráfego do site vem do Pinterest. Hoje os pins comerciais vão direto para o link de afiliado:
- a automação `integracoes/pinterest/escala/` publica até 5 pins por dia de achados da Shopee;
- `PADRAO-QUALIDADE-PINS.md` proíbe o site como destino.

O resultado é que essas visitas não contam no site, não aparecem no Analytics e veem um produto só. O dono decidiu:
1. Os novos pins apontam para o site.
2. As listas incluem os achados da Shopee.
3. As listas são páginas geradas pelo Python, no mesmo modelo das páginas de oferta (jeito 1).

**Sucesso:** os pins diários trazem visitas a `/lista/<tema>/`, e a pessoa clica em mais de um produto por visita (evento `affiliate_click` com `link_location` de lista).

## Metas, não-metas e anti-metas

- **Metas:**
  - 14 páginas de lista temáticas que se atualizam sozinhas;
  - um hub `/listas/`;
  - a automação de pins da Shopee apontando para a lista do produto.
- **Não-metas:**
  - mudar pins já publicados;
  - criar página individual para itens da Shopee;
  - mudar o menu principal;
  - mudar a arte dos pins;
  - criar listas escritas à mão.
- **Anti-metas** (falha mesmo funcionando):
  - preço sem data, ou com mais de 24 horas;
  - número de vendas, avaliação ou desconto inventado na página;
  - página vazia ou quebrada quando um tema fica sem produtos;
  - um pin publicado para um produto que não aparece na lista de destino;
  - quebrar a geração reproduzível do CI.

## Restrições

- Jekyll 3.10 no GitHub Pages, sem plugins próprios. Os dados vêm de Python, que escreve em `_data/` e em uma coleção.
- **Reprodutibilidade:** o CI roda os geradores de novo e exige `git diff` vazio. A geração não lê o relógio.
- **Preço:** só aparece se foi conferido há até 24 horas. O Liquid decide no build e o `oferta.js`, ou equivalente, repete a checagem no navegador. A data e a hora são as de Brasília, formatadas no Python.
- **Links de loja:** `rel="sponsored nofollow noopener noreferrer"`, `target="_blank"`, `data-item-id` e `data-link-location`. O aviso "Publicidade · link de afiliado" fica junto do botão.
- **Menu:** `tests/verify-built-site.py` exige o menu principal `['/', '/blog/', '/sobre.html']`. As listas entram pela home e pelo rodapé.
- A fonte da Shopee é `_data/shopee_gamer_publicados.json`, com 218 itens, atualizado uma vez por dia (`shopee-afiliados.yml`, 11h20 UTC). Campos: `item_id`, `title`, `price_min_brl`, `price_max_brl` (strings), `image_url`, `keyword`, `checked_at`, `affiliate_url`, `sales`.
- A fonte do Mercado Livre é `_data/ofertas_site.json`, da parte A, com 72 ofertas: `shortName`, `priceVerified`, `priceCheckedAt`, `priceCheckedText`, `priceText`, `availability`, `category`, `landingUrl`.

## Abordagens consideradas

1. **Páginas geradas pelo Python (escolhida).** Dados em `_data/listas_site.json`, uma página por lista na coleção `_listas` e renderização no build. SEO e leitura pelo Pinterest completos, e atualização automática pela sincronização.
2. **Página única montada no navegador.** Descartada: o Pinterest e o Google veriam uma página quase vazia.
3. **Listas como artigos do blog.** Descartada como base: o preço envelhece e não escala com 5 pins por dia. Pode servir de complemento depois.

## O que foi decidido

### Definição das listas — `dados/listas.json` (fonte, editada à mão)

Cada lista tem estes campos:
- `slug`, `title` (H1), `intro` (2 linhas), `seoTitle`, `description`;
- `shopeeKeywords`: lista de `keyword` exatos;
- `mlCategories`: lista de `category` de `ofertas_site.json`;
- `maxPrice`: opcional.

As 14 listas iniciais:

| slug | Shopee (`keyword`) | Mercado Livre (`category`) |
|---|---|---|
| `setup-gamer-barato` | headset gamer, mouse gamer sem fio, mousepad gamer, teclado mecanico switch red, apoio de pulso, microfone usb, suporte headset | — |
| `organizar-mesa` | organizador de cabos, suporte para monitor, suporte notebook, suporte celular mesa, luminaria monitor, fita led usb, hub usb, painel perfurado organizador, leitor cartao usb, kit limpeza teclado | Setup |
| `organizacao-casa` | potes hermeticos, organizador de cozinha, organizador guarda roupa, nicho parede, utensilios silicone, escova limpeza, prateleira decorativa | — |
| `achados-pet` | brinquedo pet, comedouro pet | — |
| `viagem` | necessaire viagem, organizador viagem, garrafa termica | — |
| `volta-as-aulas` | material escolar | — |
| `bolsas-e-acessorios` | bolsa feminina, acessorios cabelo | — |
| `carro` | acessorios carro | — |
| `celulares` | power bank usb c | Celulares |
| `fones-e-audio` | — | Áudio |
| `casa-inteligente` | — | Smart Home |
| `games` | controle dualsense, controle xbox series, console playstation 5, boneco gamer | Gaming |
| `pc-e-hardware` | placa de video rtx, monitor gamer 144hz, ssd nvme 1tb | PC e hardware, Notebooks, Impressoras |
| `tvs-e-projetores` | — | TVs e projetores |

Os keywords da Shopee que não estão na tabela ficam fora das listas, e os pins desses itens não são publicados. O teste lista esses keywords para o dono decidir depois.

### Gerador — `integracoes/listas.py`

Funções puras, mais um `render(root)` e um `--check`, no mesmo modelo de `campanha.py`.

- **Item da Shopee:** `id = "shopee-<item_id>"`, `shortName` (via `oferta_dados.short_name`), `store = "Shopee"`, `affiliateUrl`, `imageUrl`.
  - Preço: `priceFrom` = `price_min_brl` como float.
  - `priceText`: é "R$ x" se o mínimo e o máximo forem iguais, e "a partir de R$ x" se forem diferentes.
  - `priceCheckedAt` e `priceCheckedText` vêm de `checked_at`.
  - Preço inválido ou ausente: sem preço.
- **Item do Mercado Livre:** reaproveita os campos da oferta e acrescenta `detailUrl = landingUrl`. Entra só se `availability == 'available'`.
- **Ordem:**
  1. primeiro os itens com preço verificado, pela data de conferência mais recente em blocos de dia (chave estável);
  2. depois a Shopee por `sales` decrescente e o Mercado Livre por `rank`;
  3. em caso de empate, o `id`.
- **Limite:** 24 itens por lista.
- **Sem duplicatas:** um item aparece em uma lista só (a primeira da tabela que o contém).
- **Saídas:**
  - `_data/listas_site.json`: listas e itens;
  - `_listas/<slug>.md`: front matter `layout: lista`, `permalink: /lista/<slug>/`, `lista_id`, `title`, `description`;
  - `docs/pinterest-listas.json`: mapa `item_id` da Shopee → `slug` e URL de destino, que a automação consome.
- Uma lista com menos de 3 itens continua gerada com `thin: true`.
- **Itens com pin ficam fixos** (decisão minha, pela revisão do construtor). O gerador lê `integracoes/pinterest/estado_escala.json`, que está no repositório e por isso mantém a geração reproduzível.
  - Todo item com status `published` cujo destino é uma lista fica sempre naquela lista, mesmo além do limite de 24 e mesmo sem preço recente.
  - A pertença é registrada em `docs/pinterest-listas.json` e nunca muda depois de publicada.
  - Se o item some da fonte da Shopee, o cartão continua com foto e nome, sem preço, com a mensagem "Este achado pode ter saído da loja".
- Se `?item=<id>` aponta para um id que não está na página, o JS mostra no topo: "Esse achado não está mais nesta lista; veja os outros abaixo".

### Página `/lista/<slug>/` — `_layouts/lista.html` + `lista.css`

- Breadcrumb "Início › Listas › título", com Listas apontando para `/listas/`. JSON-LD `BreadcrumbList` com `item` em todas as posições, menos a última.
- H1 e intro. Uma linha discreta: "Preços conferidos nas lojas; podem mudar."
- **Grade de cartões** (2 colunas no celular, 4 no computador). Cada cartão tem:
  - foto, nome curto e loja;
  - preço com "conferido em …", se tiver até 24 horas;
  - o botão "Ver na Shopee ↗" ou "Ver no Mercado Livre ↗", com `data-link-location="list-item"`;
  - nos itens do Mercado Livre, também "Detalhes e histórico" para a página de oferta.
- **Âncora:** cada cartão tem `id="p-<id>"`. Destino do pin: `/lista/<slug>/?item=<id>&utm_source=pinterest&utm_medium=organic_social&utm_campaign=lista&utm_content=<id>#p-<id>`. Com `:target` e uma classe aplicada por JS a partir de `?item=`, o cartão fica destacado e rolado até a tela.
- "Outras listas": links para as demais.
- **Lista fina** (`thin`): `robots noindex,follow`, a mensagem "Poucos achados neste tema agora" e "Outras listas" em destaque.
- **Metadados:**
  - title "{seoTitle} | MiraDesconto", description, canonical, `og:type=website` e `og:image` com a foto do primeiro item;
  - JSON-LD `CollectionPage` com `ItemList` de `ListItem`. Cada item é um `Product` com `name`, `image` e `url` (página de oferta do Mercado Livre ou âncora da lista), e `offers.price` só com preço de até 24 horas.
- **Scripts:** só um JS pequeno, com a checagem de 24 horas nos cartões e o destaque do `?item=`, mais `analytics-config.js` e `analytics.js`.
- Nunca mostra `sales`, avaliação ou desconto.

### Hub `/listas/` — `listas/index.html`

- Grade com as listas que não são finas: título, intro, número de achados e 3 fotos.
- JSON-LD `CollectionPage` e `ItemList`. Entra no `sitemap.xml` junto com as listas que não são finas.
- Link na home ("Listas de achados") e no rodapé das páginas que usam `campanha-footer.html`.

### Automação dos pins — `integracoes/pinterest/escala/`

- `candidatos()` só considera itens presentes em `docs/pinterest-listas.json`.
- O `link` do pin passa a ser a URL da lista com âncora. A conferência pós-publicação (`normalize(conferido.link) == normalize(link)`) continua valendo.
- **Antes de publicar** (decisão minha, pela revisão do construtor): o publicador baixa a URL da lista no site publicado e confirma que `id="p-<id>"` está na página. Se não estiver, por falha ou atraso do GitHub Pages, o item é pulado nesta execução, sem registro, e tentado de novo depois. Esse é o mesmo cuidado que `fila_automatica.py` já tem com os pins do blog.
- **Duplicatas:** um item fica de fora se já estiver no estado ou se existir pin com o link de afiliado dele ou com a URL de lista dele.
- A descrição do pin continua com o aviso de afiliado (`affiliate_description`). Ela passa a dizer que o link leva à lista do MiraDesconto.
- `integracoes/pinterest/PADRAO-QUALIDADE-PINS.md`: a regra "não usar miradesconto.com.br como destino" é trocada por "o destino é a lista ou a página de oferta do MiraDesconto; os links de afiliado ficam na página". Fica registrada a data da decisão (17/12/2026).

### Reconferência de preço da Shopee a cada 6 horas (decisão do dono)

- Script novo `integracoes/shopee/reconferir_listas.py`, que usa `afiliados.verified_product(api, shop_id, item_id)`.
  - **Quais itens:** os itens da Shopee que estão em alguma lista, incluindo os fixos por pin.
  - **Item encontrado:** atualiza `price_min_brl`, `price_max_brl` e `checked_at` em `_data/shopee_gamer_publicados.json`.
  - **Item não encontrado ou com erro:** não mexe no item. O preço envelhece e some pela regra de 24 horas.
  - Não cria nem troca link de afiliado.
- Workflow novo `shopee-precos-listas.yml`, com cron a cada 6 horas e `workflow_dispatch`, usando os mesmos secrets `SHOPEE_APP_ID` e `SHOPEE_APP_SECRET`.
  - Passos: reconferir, rodar `listas.py`, fazer `git add` só dos arquivos de dados e das saídas das listas, fazer o commit se houver mudança, e pedir o build do Pages, como em `shopee-afiliados.yml`.
- **Limites:** no máximo uns 250 itens por rodada, com pausa entre as chamadas. Se a API cair, a rodada termina sem gravar nada. O ritmo exato fica com quem constrói, conforme o que `afiliados.py` já usa.

### Sincronização e CI

- `mercadolivre-sync.yml` (a cada 15 minutos) e `shopee-afiliados.yml` (diário) rodam `python integracoes/listas.py` depois de `campanha.py`, quando houver, e fazem `git add` de `_data/listas_site.json`, `_listas` e `docs/pinterest-listas.json`.
- `catalogo-check.yml` roda `listas.py --check` e inclui essas saídas na lista do "Confirmar geração reproduzível".
- `tests/verify-built-site.py`:
  - cada lista tem 1 H1, canonical e description;
  - o JSON-LD é válido;
  - o preço exibido bate com os dados e tem até 24 horas;
  - todo link interno existe;
  - lista fina tem `noindex`;
  - o hub só linka listas existentes.

## O que fica para quem constrói

- O texto de `intro`, `seoTitle` e `description` de cada lista. Tom do site, sem prometer preço ou desconto.
- O visual exato dos cartões, seguindo `oferta.css`.
- Se o JS de lista reaproveita `oferta.js` ou é um arquivo próprio.

## Decisões minhas, para o dono conferir

- Limite de 24 itens por lista, e cada item em uma lista só.
- Keywords fora da tabela não viram pin até entrarem numa lista.
- `utm_campaign=lista` nos pins de lista.
