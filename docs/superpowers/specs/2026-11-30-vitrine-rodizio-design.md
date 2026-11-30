# Rodízio da vitrine — design (mudança pequena)

Aprovado pelo Caio em 30/11/2026.

**Por quê:** a página inicial mostra sempre os mesmos produtos. Quem volta não vê novidade, e o Mini Jesus aparece primeiro em toda visita.

**Causas (verificadas no código):**
- **Topo** (`carrossel.js`): sempre usa os 2 "melhores" de cada loja por `sourceRank`, e começa sempre no slide 0. O `sourceRank` dá pontos para "monitor" e "notebook" mesmo quando aparecem em "…para Monitor Notebook".
- **"Ofertas da hora"** (`interface.js` → `affordableShopee`): ordena pelos mais baratos.
- **"Fim de ano"** (`index.html`): 4 IDs fixos no código.

**Objetivos:**
1. Topo: os slides giram entre os candidatos a cada hora e começam num slide aleatório por visita.
2. "Ofertas da hora": rodízio por hora, priorizando os mais vendidos (`sales` da Shopee) e misturando categorias.
3. "Fim de ano": 4 produtos do Mercado Livre de `ofertas_automaticas` (foto local + link `meli.la`), mudando por dia de build.
4. Selo "+N mil vendidos" nos cartões da Shopee, a partir de `sales` (mesma regra dos pins).

**Não objetivos:** mudar layout, textos de seção, preços ou regras de afiliado.

**Antiobjetivos:**
- número inventado;
- link de afiliado alterado;
- quebrar os testes atuais.

**Abordagem:**
- Um módulo pequeno, `vitrine-rodizio.js`, com funções puras testáveis em Node. Ele é usado por `carrossel.js` e `interface.js`.
- O "Fim de ano" sai em Liquid, usando o dia do build (`site.time`). O site recompila várias vezes por dia por causa dos robôs.

**Descartadas:**
- **Sorteio aleatório a cada visita:** a lista mudaria durante a paginação e os filtros.
- **Sorteio em Python no build:** não daria rodízio por hora.
