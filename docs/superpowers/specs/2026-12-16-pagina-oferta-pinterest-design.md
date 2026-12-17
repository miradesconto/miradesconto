# Página de oferta que vende (Parte A) — desenho

Data: 2026-12-16 · Branch: `oferta/pagina-pinterest` · Depois desta parte vem a B (listas para o Pinterest), em outro desenho.

## Por que

Quase todo o tráfego do MiraDesconto vem do **Pinterest**, segundo o dono do site. A maioria dos pins leva para as páginas de oferta (`/oferta/<id>/`, 72 páginas geradas por `integracoes/campanha.py` a partir de `_data/ofertas_site.json`). Uma parte leva para artigos do blog e alguns vão direto para o link de afiliado.

Quem chega está no celular e quer saber, em segundos: quanto custa, se o preço está bom e onde comprar. Hoje a página de oferta:

- mostra "Consultar preço na loja" até o JavaScript carregar `produtos.js` (cerca de 42 KB) e preencher o preço;
- tem breadcrumb de "Black Friday", que já passou, e título igual ao nome cru do anúncio;
- não tem histórico de preço, embora existam 726 históricos em `historico/` e o Radar (`_data/radar.json`);
- não oferece produtos parecidos: depois do botão, a pessoa não tem para onde ir;
- não detecta anúncio pausado. A checagem de preço marca o preço como "verificado" mesmo quando o cartão do Mercado Livre diz "Anúncio pausado", e todo produto fica com `availabilityStatus: "unknown"`. Na auditoria de links, 7 pins caíam em anúncio pausado;
- usa JSON-LD `WebPage`, sem `Product`/`Offer`, então o Pinterest não mostra preço no pin (Rich Pin de produto).

**Sucesso:** mais cliques no botão da loja por visita vinda do Pinterest e mais páginas vistas por visita. Medição: GA4 (`G-8Z1ZPKFYVG`, já instalado com consentimento), eventos de clique com `data-link-location` e `utm_source=pinterest`.

## Objetivos

1. Preço, data da conferência e veredito do preço visíveis **no HTML estático**, sem depender de JavaScript.
2. Botão de compra sempre ao alcance do polegar no celular (barra fixa embaixo).
3. Histórico de preço resumido (gráfico pequeno e mínimo/média/máximo) quando houver dados.
4. "Parecidos": até 4 alternativas disponíveis da mesma categoria, para manter a pessoa no site.
5. Anúncio pausado ou encerrado vira página de alternativas, e não um beco sem saída. Pins para produtos pausados entram num relatório.
6. Rich Pins de produto: JSON-LD `Product` + `Offer` e metatags `og:price`/`product:availability` corretas.
7. Página mais leve: sem `produtos.js`, `produtos-extras.js`, `qualidade.js` e `campanha.js` nas páginas de oferta.

## Não-objetivos

- Listas e coleções para o Pinterest (fica para a Parte B).
- Redesenhar a home, o catálogo ou o Radar.
- Criar páginas para os 833 produtos do catálogo. Continuam as que `campanha.py` já gera, com a mesma regra de seleção.
- Postar pins ou mudar a automação do Pinterest. A única exceção é o relatório de pins para anúncios pausados.

## Anti-objetivos (o que torna o trabalho um fracasso mesmo funcionando)

- **Inventar** preço, desconto, nota, estrelas, "mais vendido" ou histórico. Todo número na página precisa vir de dado verificado e mostrar a data. Isso segue as regras editoriais do projeto (`blog/PROMPT-EDITORIAL.md`, `qualidade.py`) e o `campanha.py`, que recusa preço sem verificação.
- Mostrar preço velho como se fosse atual. Preço fora da janela de frescor usa o texto "Consultar preço na loja".
- Esconder que o link é de afiliado. O aviso de publicidade continua visível perto do botão.
- Usar `aggregateRating` ou `review` no JSON-LD sem avaliação própria.
- Quebrar os destinos dos pins já publicados. As URLs `/oferta/<id>/` são permanentes e uma oferta antiga nunca vira 404: ela continua com `available=false`, como `campanha.py` já faz.

## Restrições

- GitHub Pages com Jekyll 3.10, sem plugins próprios. Toda conta pesada (estatísticas, alternativas) é feita em Python, no gerador (`integracoes/campanha.py`), e gravada em `_data/ofertas_site.json`. O Liquid só exibe.
- `ofertas_site.json` é regenerado pelos workflows a cada sincronização (`mercadolivre-sync.yml` roda a cada 15 minutos e faz commit dos dados). O passo "Confirmar geração reproduzível" do CI exige que o gerador seja determinístico.
- Os testes de CI precisam continuar passando (`tests/verify-built-site.py`, `tests/test_campanha.py`, `node test-catalogo.cjs` etc.). Novas checagens entram nesses testes.
- Imagens são do Mercado Livre (mlstatic) e da Shopee. Não há processamento de imagem.

## Abordagens consideradas

| | Abordagem | Prós e contras | Decisão |
|---|---|---|---|
| A | **Página de oferta que vende**: preço estático, histórico, parecidos, tratamento de pausados e Rich Pins | Ganho rápido com o tráfego que já existe, mas não traz público novo | **Escolhida, primeiro** |
| B | Listas e coleções para o Pinterest geradas do catálogo | Traz mais tráfego, mas depende de A para converter | Escolhida, **depois** |
| C | Reposicionar o site inteiro para o Google (home e categorias) | Retorno lento, e o público vem do Pinterest | Fora, por enquanto |

Dentro de A, decidimos renderizar o preço de forma estática a partir de `ofertas_site.json`, em vez de manter o preenchimento por JS. Assim o preço aparece para o Pinterest, para o Google e para quem está sem JS, e a página fica mais leve. O dado se atualiza porque o site é reconstruído a cada commit de sincronização.

## Desenho

### 1. Dados (gerador `integracoes/campanha.py`)

Cada item de `_data/ofertas_site.json` ganha os campos abaixo, todos opcionais e determinísticos:

- `shortName`: nome para título e H1, com até cerca de 70 caracteres, cortado em palavra inteira e sem sufixos como "- Distribuidor Autorizado". O nome completo continua em `name`.
- `priceCheckedAt` (da evidência `priceCheck.checkedAt`) e `price`/`oldPrice` verificados por `qualidade.usable_price` **sem olhar o relógio** (ver "Política de preço" abaixo). O gerador não grava nada que dependa da hora em que roda, para manter a geração reproduzível exigida pelo CI.
- `history`: a partir de `historico/<ID>.json`, quando houver pelo menos 2 dias de observações. Traz `min`, `avg` e `max` dos últimos 90 dias (com os textos `R$` formatados), `days`, `observations` e `points`: até 30 pontos diários (último preço de cada dia), para desenhar o gráfico. Se o produto estiver no Radar (`_data/radar.json`), copia `label` e `reason` do Radar como veredito. Se não estiver, não há veredito, só os números.
- `availability`: `available`, `paused`, `closed` ou `unknown`. Vem do status do anúncio que `api_intelligence.py` já lê da API oficial (`listingStatus`). O próprio passo de sincronização que roda `api_intelligence.py` grava esse status em `dados/catalogo.json` (`availabilityStatus`, com data `availabilityCheckedAt`). `under_review` e `inactive` contam como `paused`. Se a API falhar, o último status conhecido é mantido por até 48 horas e depois volta a `unknown`. Na coleta pública (`public_prices.py`), o cartão principal com `poly-component__paused` passa a marcar `paused`. `unknown` é tratado como disponível. *(Decisão de quem desenhou.)*
- `related`: até 4 IDs de outras ofertas **disponíveis** da mesma `category`, ordenadas por proximidade de preço e, no empate, pelo ID. Itens sem preço verificado vão para o fim, em ordem de ID (não há data estável de cadastro). Nunca inclui o próprio produto. *(Decisão de quem desenhou.)*

Também gera `docs/pins-pausados.json`: varre todos os JSON de `integracoes/pinterest/` e `docs/pinterest-destinos.json` atrás de URLs (`/oferta/<id>/` ou links de afiliado), liga cada uma a um produto pelo ID ou pelo `affiliateUrl` do catálogo e lista as que apontam para produtos `paused`/`closed`, com o arquivo de origem. Isso cobre pins publicados e em fila. Serve para o dono trocar o link ou o destino do pin. *(Decisão de quem desenhou.)*

Os destinos novos em `docs/pinterest-destinos.json` passam a usar `utm_campaign=oferta`, no lugar de `black_friday_2026`. Pins já publicados não mudam.

### 2. Página (`_layouts/oferta.html` + CSS novo `oferta.css`)

Mobile-first. De cima para baixo:

```
Início › Ofertas › Áudio                              (breadcrumb sem "Black Friday"; "Ofertas" = /)
[ foto grande, fundo branco, proporção fixa ]
Áudio · Mercado Livre
Fone JBL Tune 780NC Bluetooth com cancelamento de ruído   (H1 = shortName)
R$ 589,90   de R$ 785,00 · 25% OFF            (oldPrice só se verificado)
Conferido em 16/12/2026 às 22:37
[ Abaixo da média de 90 dias ]                (selo do Radar, se houver)
[ Ver na loja ↗ ]                              (botão principal)
Publicidade · link de afiliado
── Histórico de preço ──
[ gráfico de linha simples, SVG inline gerado no Liquid ]
Menor R$ 512 · Média R$ 571 · Maior R$ 640 · 72 dias acompanhados
── Antes de comprar ──
checklist (o atual, mantido) + link "Ler o guia" se houver guideUrl
── Parecidos ──
4 cartões (foto, nome curto, preço com data, link para /oferta/<id>/)
Ver todo o catálogo →                          (o catálogo não tem filtro por URL; fora do escopo)
```

- **Barra fixa no celular:** aparece depois que o botão principal sai da tela (IntersectionObserver, poucas linhas de JS). Mostra o preço e "Ver na loja". Sem JS, não aparece, e o botão principal continua no lugar.
- **Não exibir** `rating` nem `salesText` ("+10mil vendidos"): são números da loja que não conferimos. Também não entram no JSON-LD.
- **Loja:** `store` é nulo em 41 das 72 ofertas. Nesses casos, vale o domínio do `affiliateUrl` (Mercado Livre, Shopee ou Amazon).
- **Pausado ou encerrado:** no lugar do bloco de preço e botão, aparece "Este anúncio está pausado na loja" e os Parecidos sobem logo para baixo da foto. Com `available=false` vindo do gerador ("fora da seleção"), o comportamento é o mesmo.
- **Gráfico:** SVG desenhado no Liquid a partir de `history.points`, já normalizados pelo gerador (`x`, `y` de 0 a 100). Fica sem eixos complexos, com a linha, um ponto no preço atual e um `aria-label` com o resumo em texto.
- Os eventos de clique seguem o padrão de `analytics.js` (`data-item-id`, `data-link-location`), com locais distintos: `offer-main`, `offer-sticky`, `offer-related`.

### 3. Metadados e Rich Pins

- `<title>`: `{shortName} — preço e histórico | MiraDesconto`. A `description` é montada a partir de preço e data quando há preço fresco; quando não há, usa a frase atual.
- JSON-LD `Product` (`name`, `image`, `category`, `brand` só se já existir no dado) com `offers` do tipo `Offer`: `price`, `priceCurrency: BRL`, `availability` (`InStock`, ou `OutOfStock` para pausado/encerrado), `url` da página e `priceValidUntil` igual à data da conferência mais 1 dia. Sem preço fresco, nada de `offers`. Mais um `BreadcrumbList`.
- Open Graph: `og:type=product`, `og:price:amount`, `og:price:currency`, `product:availability` e `og:image` com a foto. É o que o Pinterest lê para o Rich Pin de produto. A validação no Pinterest (Rich Pins Validator) é feita pelo dono do site depois do deploy.
- `robots`: `index,follow,max-image-preview:large` em todas. Não há regra de `noindex` por tempo encerrado, porque nada registra desde quando a oferta está encerrada. *(Decisão de quem desenhou.)*
- `brand` não entra no JSON-LD: o dado não existe de forma confiável.
- O veredito do Radar só aparece nos produtos que estão em `_data/radar.json` (hoje 30 das 72). Os outros mostram só os números do histórico.

### 4. Peso da página

Sai o carregamento de `produtos.js`, `produtos-extras.js`, `qualidade.js` e `campanha.js` nas ofertas. Ficam `afiliados.js` (se ainda for necessário para os cliques; quem implementa confere), `analytics-config.js`, `analytics.js` e o JS novo da barra fixa. A imagem principal mantém `fetchpriority="high"` e dimensões declaradas.

### 5. Testes

- `tests/test_campanha.py`: `shortName`, frescor, `history` (com dados sintéticos de `historico/`), `related` (mesma categoria, disponíveis, sem o próprio, ordem determinística), `availability` e `pins-pausados`.
- `tests/verify-built-site.py`: toda `/oferta/*/index.html` tem 1 H1, canonical e `Product`. O `offers.price` bate com `ofertas_site.json` quando o preço está fresco, e não há `offers` quando não está. Os links de Parecidos existem.
- Teste do parser público: um HTML de exemplo com `poly-component__paused` resulta em `paused`.

## Política de preço (decidida pelo dono: 24 horas)

Nas páginas de oferta, o último preço verificado aparece **com data e hora** ("R$ 589,90 · conferido em 16/12 às 22:37") por até **24 horas** depois da conferência. Passado esse prazo, a página mostra "Consultar preço na loja". A regra de 2 horas (`MAX_PRICE_AGE_HOURS` em `qualidade.py` e `gerar_radar.py`) continua valendo para a home, o Radar e as vitrines. Ela não muda.

Como isso funciona numa página estática:
- **No build (Liquid):** o preço, o `offers` do JSON-LD e o `og:price` só saem se `site.time - priceCheckedAt <= 24h`. É o Liquid que decide, não o gerador, então a geração reproduzível do CI não é afetada.
- **No navegador (JS pequeno):** se a página for aberta mais de 24 horas depois de `priceCheckedAt` (o build pode ficar parado quando nada muda), o script troca o preço por "Consultar preço na loja" e tira o preço da barra fixa. Sem JS, vale o que o build decidiu.
- `priceValidUntil` = data de `priceCheckedAt` + 1 dia.
- O aviso "confirme preço, frete e condições na loja" continua sempre junto ao preço.

Onde o desenho diz "preço fresco", entenda: conferido há até 24 horas.

## Fica para quem implementa

Estilo visual fino (cores, espaçamentos dentro do padrão de `blog/editorial-v2.css`), forma exata da limpeza do `shortName`, se `afiliados.js` ainda é necessário e como integrar o status da API ao `catalogo.json` sem quebrar a geração reproduzível.
