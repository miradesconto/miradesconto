# Rodízio da vitrine — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A página inicial do MiraDesconto deixa de mostrar sempre os mesmos produtos e passa a exibir o selo real de vendas da Shopee.

**Architecture:** `vitrine-rodizio.js` expõe funções puras em `window.MiraRodizio` (e `module.exports` em Node). `carrossel.js` e `interface.js` passam a usá-las. O bloco "Fim de ano" de `index.html` troca a lista fixa por um rodízio em Liquid.

**Tech Stack:** JavaScript sem build, Jekyll/Liquid, testes Node (`node tests/*.cjs`).

**Spec:** `docs/superpowers/specs/2026-11-30-vitrine-rodizio-design.md`

## Global Constraints
- Sem mudança de layout nem de textos de seção.
- Selo só com `sales` real:
  - ≥ 1000 → `+N mil vendidos`, com N = floor(sales/1000);
  - 100 a 999 → `+N vendidos`, arredondado para baixo na centena;
  - < 100 → sem selo.
- Rodízio determinístico dentro da mesma hora (paginação e filtros não embaralham).
- Os testes existentes do `catalogo-check.yml` continuam passando.

## Review Focus
1. Lista vazia ou com 1 item → o rodízio devolve a lista sem erro. Teste na Task 1.
2. `sales` ausente, string ou negativo → sem selo e sem quebra. Teste na Task 1.
3. Menos de 4 produtos ML com foto local → "Fim de ano" mostra os que houver, sem loop vazio. Verificação na Task 3.
4. `sessionStorage` bloqueado (aba anônima) → o topo continua funcionando. Verificação estática na Task 2 (o acesso continua dentro de `try`).
5. Mini Jesus (rank alto) continua elegível, mas não fica em 1º todas as horas. Teste na Task 1 (`girar` muda o 1º item entre horas).

---

### Task 1: Módulo de rodízio e selo

**Files:** Create `vitrine-rodizio.js`, `tests/test-vitrine-rodizio.cjs`

**Interfaces (Produces, em `window.MiraRodizio` e `module.exports`):**
- `janela(now: number, horas = 1) -> number` = `Math.floor(now / (horas*3600000))`
- `girar(lista: any[], now: number, horas = 1) -> any[]` — rotação circular pelo offset `janela % length`; não altera a entrada.
- `porVendas(itens: {sales?, offerGroup?, category?}[], now: number) -> any[]`:
  - agrupa por `offerGroup || category`;
  - ordena cada grupo por `sales` decrescente (valor inválido conta como 0);
  - gira cada grupo por hora;
  - intercala os grupos, e a ordem dos grupos também gira por hora;
  - devolve todos os itens.
- `vendasTxt(sales: any) -> string` — regra das Global Constraints; valor não inteiro ou < 100 → `""`.

- [ ] **Step 1: Testes** (`tests/test-vitrine-rodizio.cjs`, com `assert/strict`):
  - **`girar`:**
    - `girar([],t)` → `[]`; `girar([1],t)` → `[1]`;
    - mesma hora → mesma ordem; em horas diferentes, o 1º item de uma lista de 5 muda;
    - nada se perde (mesmo conjunto) e a entrada não é alterada.
  - **`porVendas`:**
    - com 3 grupos × 4 itens, os 3 primeiros são de grupos distintos;
    - em 24 horas, o mais vendido de cada grupo aparece entre os 6 primeiros em pelo menos 1/3 das horas;
    - o 1º item muda em pelo menos 2 horas.
  - **`vendasTxt`:**
    - 9272 → `"+9 mil vendidos"`; 1000 → `"+1 mil vendidos"`; 640 → `"+600 vendidos"`;
    - 80, `"9272"`, `-5`, `null` → `""`.
- [ ] **Step 2:** `node tests/test-vitrine-rodizio.cjs` → falha (arquivo inexistente).
- [ ] **Step 3:** Implementar `vitrine-rodizio.js` em IIFE, terminando com `if (typeof module !== 'undefined') module.exports = api; else window.MiraRodizio = api;`.
- [ ] **Step 4:** Rodar → passa.
- [ ] **Step 5:** Commit `feat(site): módulo de rodízio da vitrine e selo de vendas`

### Task 2: Topo e "Ofertas da hora" usam o rodízio; selo nos cartões

**Files:**
- Modify:
  - `carrossel.js` (`best` e `start`);
  - `interface.js` (`affordableShopee` e `makeCard`);
  - `index.html`:
    - o feed `shopee-offers-data` ganha `"sales":{{ item.sales | jsonify }}`;
    - `<script src="vitrine-rodizio.js?v=20261130">` entra antes de `interface.js`;
    - os `?v=` de `carrossel.js` e `interface.js` mudam;
  - `site-polish.css` (`.sales-badge`).
- Test: `tests/test-vitrine-rodizio.cjs` (verificações estáticas), mais os existentes `tests/test-hero-shopee.cjs`, `tests/test-offer-rotation.cjs`, `tests/test-vitrine-cro.cjs`, `tests/test-site-ui.cjs`.

**Interfaces:** Consumes `MiraRodizio.girar/porVendas/vendasTxt` (Task 1).

- [ ] **Step 1: Testes estáticos** em `tests/test-vitrine-rodizio.cjs`:
  - `index.html` contém `"sales":{{ item.sales | jsonify }}`;
  - `vitrine-rodizio.js` aparece antes de `interface.js` e de `carrossel.js`;
  - `carrossel.js` não contém mais `fallbackSlides.length ? 0 :` e usa `MiraRodizio.girar`;
  - `interface.js` usa `MiraRodizio.porVendas` em `affordableShopee` e `MiraRodizio.vendasTxt` em `makeCard`.
- [ ] **Step 2:** Rodar → falha.
- [ ] **Step 3: Implementar.**
  - **`carrossel.js`:**
    - `best(store)` = candidatos da loja ordenados por `rank` decrescente → `MiraRodizio.girar(lista, Date.now())` → os 2 primeiros;
    - `start` passa a ser sempre aleatório, e o `sessionStorage` continua dentro de `try`.
  - **`interface.js`:**
    - `affordableShopee` mantém o filtro (preço conferido e `priceMax <= 300`) e troca a ordenação por `MiraRodizio.porVendas(lista, Date.now())`;
    - em `makeCard`, quando `p.platform === 'shopee'` e `vendasTxt(p.sales)` não estiver vazio, acrescenta `element('span','sales-badge', texto)` junto ao preço.
  - **`site-polish.css`:** `.sales-badge` é uma pílula com fundo `#e8f7ee`, texto `#0f7a37`, peso 700, 12px, `border-radius:999px`, `padding:2px 8px`.
- [ ] **Step 4:** `node tests/test-vitrine-rodizio.cjs && node tests/test-hero-shopee.cjs && node tests/test-offer-rotation.cjs && node tests/test-vitrine-cro.cjs && node tests/test-site-ui.cjs` → todos passam.
- [ ] **Step 5:** Commit `feat(site): topo e ofertas da hora em rodízio, com selo de vendas`

### Task 3: "Fim de ano" em rodízio diário e publicação

**Files:** Modify `index.html` (bloco `bf-home-products`), `tests/test-vitrine-rodizio.cjs`

- [ ] **Step 1: Teste estático:**
  - `index.html` não contém mais `MLB5879140276,MLB4027229133`;
  - o bloco usa `site.data.ofertas_automaticas`, `site.time | date: "%j"` e `modulo`.
- [ ] **Step 2:** Rodar → falha.
- [ ] **Step 3: Implementar em Liquid:**
  - a lista são os itens de `ofertas_automaticas` com `loja == "Mercado Livre"`, `imagem` contendo `/assets/ofertas/` e `link_afiliado` começando com `https://meli.la/`;
  - `offset = dia_do_ano modulo tamanho`; exibir até 4 itens a partir do offset, de forma circular;
  - manter a marcação `<article class="bf-home-item">`, com nome = `titulo`, foto = `imagem`, link = `link_afiliado` e categoria "Mercado Livre".
- [ ] **Step 4: Verificação e publicação.**
  - Todos os testes Node do `catalogo-check.yml` passam.
  - Push da branch e PR; o merge vem depois da revisão final.
  - No site publicado, conferir:
    - "Fim de ano" mostra 4 produtos com foto;
    - a fonte da página tem `sales-badge`;
    - o topo não abre sempre no mesmo produto (recarregar 3 vezes).
- [ ] **Step 5:** Commit `feat(site): seleção de fim de ano em rodízio diário`
