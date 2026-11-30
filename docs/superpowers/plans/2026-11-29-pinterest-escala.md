# Pinterest em escala — plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Publicar sozinho até 5 pins por dia dos achados mais vendidos da Shopee, com arte no padrão atual, gerada automaticamente e revisada pelo Gemini.

**Architecture:** Pacote novo `integracoes/pinterest/escala/`:
- `candidatos.py` (seleção, textos, rótulos);
- `gemini.py` (título curto e revisão visual);
- `arte.py` + `modelo.html` (HTML → PNG via Playwright/Chromium);
- `publicar.py` (orquestra e publica reaproveitando `api.py`, `fila_automatica.existing_pins/normalize/checkpoint`, `publicar_lote.find_board`, `fila_afiliados.validate_affiliate`, `link_rules.affiliate_description`).

Workflow novo agendado, com trava por variável do repositório.

**Tech Stack:** Python 3.12, `unittest`, Pillow, Playwright (Chromium no CI; Edge local via `PIN_BROWSER_CHANNEL=msedge`), API Gemini REST (`gemini-3.5-flash-lite`), API Pinterest v5.

**Spec:** `docs/superpowers/specs/2026-11-29-pinterest-escala-design.md`

## Global Constraints
- Arte PNG **1000×1500**, padrão de `integracoes/pinterest/PADRAO-QUALIDADE-PINS.md`:
  - fundo claro com ondas verdes;
  - logo original;
  - "TECNOLOGIA PARA O SEU DIA A DIA";
  - título em 2 linhas (preto `#0b0f14` / verde `#0f8a2e`);
  - subtítulo;
  - até 3 pílulas com ícone verde;
  - foto real do produto;
  - botão verde "VER OFERTA" com seta;
  - rodapé "miradesconto.com.br" + "Publicidade • Link de afiliado".
- **Nunca** preço, desconto, estoque ou frete na arte ou na descrição.
- Pílulas permitidas: texto de vendas (`vendas_txt`), "Bem avaliado na Shopee", rótulo da categoria. Nada além disso.
- Destino do pin = `affiliate_url` original, validado por `validate_affiliate(url, "shopee")`, nunca alterado.
- Pasta do Pinterest: `"Ofertas de Tecnologia e Achadinhos | MiraDesconto"`.
- Limites: 1 pin por execução, máximo 5 em 24 h, nunca o mesmo `item_id` duas vezes.
- Publicação só em `GITHUB_ACTIONS=true`, `GITHUB_REF=refs/heads/main` e `MIRA_PINTEREST_ESCALA_ENABLED=true`.
- Qualquer falha (rede, Gemini, imagem, render) → **não publica** (falha fechada).
- Imagens geradas não são commitadas: vão como artefato da execução (30 dias).
- Sem segredos em log: não imprimir tokens nem corpos de erro das APIs.

## Review Focus
1. Gemini fora do ar, cota esgotada ou JSON malformado → título cai na regra fixa e a revisão reprova (não publica). Testes nas Tasks 2 e 4.
2. Título da Shopee com emoji, "|", "–", tudo em maiúsculas ou muito longo (140+ caracteres) → as linhas cabem: linha 1 ≤ 16 caracteres por palavra e ≤ 22 no total, linha 2 ≤ 22, subtítulo ≤ 40. Testes na Task 1.
3. Imagem da Shopee pequena (< 700 px), fora do ar ou não-JPEG/PNG → produto pulado e marcado `imagem_ruim`. Testes nas Tasks 3 e 4.
4. Execução interrompida depois do POST (estado `uncertain`) → próximas execuções param e pedem revisão manual, sem repostar. Teste na Task 4.
5. Duas execuções no mesmo minuto (agenda + disparo manual) → `concurrency` no workflow impede publicação dupla. Verificação na Task 5.

---

### Task 1: Candidatos, textos e rótulos

**Files:** Create `integracoes/pinterest/escala/__init__.py` (vazio), `integracoes/pinterest/escala/candidatos.py`, `tests/test_pinterest_escala.py`

**Interfaces (Produces):**
- `MIN_VENDAS = 500`
- `vendas_txt(sales: int) -> str` — ≥1000: `"+{sales//1000} mil vendidos"`; 100–999: `"+{sales//100*100} vendidos"`; <100: `""`.
- `rotulo(keyword: str) -> str`, com o mapeamento:
  - "Decoração de setup": `boneco gamer`, `prateleira decorativa`, `nicho parede`, `fita led usb`, `luminaria monitor`;
  - "Organização": `organizador de cabos`, `painel perfurado organizador`, `suporte headset`, `suporte celular mesa`, `suporte notebook`, `suporte para monitor`;
  - "Periféricos": `mousepad gamer`, `apoio de pulso`, `mouse gamer sem fio`, `teclado mecanico switch red`, `headset gamer`, `microfone usb`, `hub usb`, `leitor cartao usb`, `kit limpeza teclado`, `power bank usb c`;
  - "Games": `controle dualsense`, `controle xbox series`, `console playstation 5`, `console xbox series`;
  - qualquer outra: "Achado Shopee".
- `titulo_regra(titulo: str) -> tuple[str, str, str]` → `(linha1, linha2, subtitulo)`:
  - remove emojis e termos promocionais (`promoção`, `atualizar`, `oferta`, `frete grátis`, `envio imediato`, `pronta entrega`, `original`, `lançamento`, `kit` só se seguido de número);
  - normaliza maiúsculas para "Título Natural" e mantém siglas ≤4 letras em maiúsculas (USB, LED, RGB, PS5);
  - o núcleo é o que vem antes do primeiro `para|com|-|–|\||,`;
  - linha1 = primeiras palavras até 22 caracteres, linha2 = resto do núcleo até 22 caracteres (corta em palavra inteira);
  - subtítulo = trecho começando em "Para …" até 40 caracteres, ou `""`.
- `candidatos(rows: list[dict], usados: set[str]) -> list[dict]`:
  - filtra `sales >= MIN_VENDAS`, `item_id not in usados`, `affiliate_url` válida (`validate_affiliate(url,"shopee")`) e host de `image_url` == `cf.shopee.com.br`;
  - ordena por `sales` desc;
  - cada item ganha `linha1, linha2, subtitulo, pilulas`, onde `pilulas = [vendas_txt, "Bem avaliado na Shopee", rotulo]` sem vazios.

- [ ] **Step 1: Testes** em `tests/test_pinterest_escala.py`:
```python
self.assertEqual(vendas_txt(9272), "+9 mil vendidos"); self.assertEqual(vendas_txt(640), "+600 vendidos"); self.assertEqual(vendas_txt(80), "")
self.assertEqual(rotulo("prateleira decorativa"), "Decoração de setup"); self.assertEqual(rotulo("xyz"), "Achado Shopee")
l1, l2, sub = titulo_regra("Mini Jesus Sentado Decorativo Oratório Para Monitor Mesa Prateleira Nicho Carro Kit")
self.assertEqual((l1, l2), ("Mini Jesus Sentado", "Decorativo Oratório")); self.assertTrue(sub.startswith("Para Monitor"))
l1, l2, sub = titulo_regra("PROMOÇÃO! Atualizar! Suporte Para Celular e Tablet Dobrável 🔥")
self.assertEqual(l1, "Suporte"); self.assertNotIn("promo", (l1 + l2 + sub).lower()); self.assertNotIn("atualizar", (l1 + l2 + sub).lower())
for t in ["X" * 140, "KIT 2 MOUSEPAD GAMER RGB | 80x30 – USB 😀"]:
    a, b, c = titulo_regra(t); self.assertLessEqual(len(a), 22); self.assertLessEqual(len(b), 22); self.assertLessEqual(len(c), 40)
self.assertIn("RGB", " ".join(titulo_regra("mousepad gamer rgb grande")))
rows = [dict(item_id="1", sales=9272, affiliate_url="https://s.shopee.com.br/abc", image_url="https://cf.shopee.com.br/file/x", title="Mini Jesus Sentado", keyword="prateleira decorativa"),
        dict(item_id="2", sales=100, affiliate_url="https://s.shopee.com.br/d", image_url="https://cf.shopee.com.br/file/y", title="Mouse", keyword="mouse gamer sem fio"),
        dict(item_id="3", sales=5000, affiliate_url="https://evil.com/x", image_url="https://cf.shopee.com.br/file/z", title="Hub", keyword="hub usb")]
c = candidatos(rows, usados=set()); self.assertEqual([x["item_id"] for x in c], ["1"])
self.assertEqual(c[0]["pilulas"], ["+9 mil vendidos", "Bem avaliado na Shopee", "Decoração de setup"])
self.assertEqual(candidatos(rows, usados={"1"}), [])
```
- [ ] **Step 2:** `python -m unittest tests.test_pinterest_escala -v` → FAIL (módulo inexistente). Os testes importam com `sys.path.insert(0, "integracoes/pinterest")`, como os testes atuais de Pinterest.
- [ ] **Step 3:** Implementar `candidatos.py`.
- [ ] **Step 4:** Rodar → PASS. Rodar também em `_data/shopee_gamer_publicados.json` real e imprimir os 10 primeiros `(linha1, linha2, subtitulo)` para conferência visual.
- [ ] **Step 5:** Commit `feat(pinterest): seleção dos mais vendidos e textos curtos para pins`

### Task 2: Gemini — título curto validado

**Files:** Create `integracoes/pinterest/escala/gemini.py`; Modify `tests/test_pinterest_escala.py`

**Interfaces:**
- Consumes: `titulo_regra` (Task 1).
- Produces:
  - `gemini_json(api_key: str, prompt: str, imagem_png: bytes | None = None, http=urlopen) -> dict`:
    - POST `https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent`, header `x-goog-api-key`;
    - `generationConfig.responseMimeType="application/json"`, timeout 30 s;
    - imagem como `inline_data` `image/png` base64;
    - devolve o JSON do texto da 1ª candidata;
    - qualquer erro → `RuntimeError("Gemini indisponível")`, sem corpo de erro.
  - `palavras_validas(texto: str, original: str) -> bool` — toda palavra com ≥ 3 letras (sem acento, minúscula) de `texto` existe em `original`.
  - `titulo_curto(titulo: str, api_key: str | None, http=urlopen) -> tuple[str, str, str]`:
    - pede `{"linha1","linha2","subtitulo"}` com os limites 22/22/40;
    - aceita só se `palavras_validas` em cada campo e os limites forem respeitados;
    - senão, ou sem chave, ou em erro → `titulo_regra(titulo)`.

- [ ] **Step 1: Testes** (com `http` falso que devolve resposta em memória):
```python
ok = fake_http({"linha1": "Mini Jesus", "linha2": "Decorativo", "subtitulo": "Para mesa e monitor"})
self.assertEqual(titulo_curto("Mini Jesus Sentado Decorativo Para Mesa Monitor", "k", http=ok)[0], "Mini Jesus")
inventado = fake_http({"linha1": "Mini Jesus", "linha2": "Promoção Imperdível", "subtitulo": ""})
self.assertEqual(titulo_curto("Mini Jesus Sentado Decorativo", "k", http=inventado), titulo_regra("Mini Jesus Sentado Decorativo"))
self.assertEqual(titulo_curto("Mouse Gamer", "k", http=fake_http_error()), titulo_regra("Mouse Gamer"))
self.assertEqual(titulo_curto("Mouse Gamer", None), titulo_regra("Mouse Gamer"))
self.assertEqual(titulo_curto("Mouse Gamer", "k", http=fake_http_raw("não é json")), titulo_regra("Mouse Gamer"))
```
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar. **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `feat(pinterest): título curto pelo Gemini com validação contra invenção`

### Task 3: Arte no padrão atual

**Files:**
- Create:
  - `integracoes/pinterest/escala/modelo.html`
  - `integracoes/pinterest/escala/arte.py`
  - `assets/pinterest/marca/logo-miradesconto.png` (recorte do logo de `assets/pinterest/2026-10-23-final/machenike-k500b-b87.png`, só o ícone + "MiraDesconto", sem a linha verde vizinha)
  - `assets/pinterest/marca/fontes/` (Poppins Bold/ExtraBold/Medium, OFL, com `OFL.txt`)
- Modify: `tests/test_pinterest_escala.py`

**Interfaces:**
- Produces:
  - `imagem_ok(dados: bytes) -> bool` — Pillow abre, formato JPEG/PNG/WEBP, largura e altura ≥ 700.
  - `render(item: dict, foto: bytes, saida: Path, canal: str | None = os.getenv("PIN_BROWSER_CHANNEL")) -> Path`:
    - preenche `modelo.html` (textos via escape HTML; foto como data URI; logo e fontes por caminho `file://`);
    - Playwright Chromium com viewport 1000×1500 e `device_scale_factor=1`;
    - screenshot PNG em `saida`;
    - confere com Pillow que o arquivo tem 1000×1500, senão `RuntimeError`.
- Layout de `modelo.html` (em px de 1000×1500):
  - logo em (55, 60), altura 90;
  - texto de canto em (800, 65), Poppins Medium 18, espaçamento 0.35em, cinza `#3a4048`;
  - título a partir de y 220: linha1 Poppins ExtraBold 104 preto, linha2 a mesma em verde `#0f8a2e` (reduz até 72 se não couber em 900 px);
  - subtítulo Poppins Medium 46 `#1d232b`;
  - pílulas a partir de y 600 em coluna à esquerda (largura 330, altura 92, círculo verde `#0f8a2e` com ícone SVG branco, texto Poppins Bold 30);
  - foto em cartão branco arredondado (raio 36, sombra suave) à direita, 560×560, centro em (690, 860), `object-fit: contain`;
  - fundo com ondas verdes em SVG no lado direito (gradientes `#0f8a2e`→`#7be495` com 35–60% de opacidade);
  - botão 540×110 centralizado em y 1270, verde `#39d96b`, texto "VER OFERTA" Poppins ExtraBold 52 preto, círculo preto com seta branca;
  - rodapé em y 1400: "miradesconto.com.br" Poppins Bold 34 e "Publicidade • Link de afiliado" Medium 26 cinza.

- [ ] **Step 1: Testes:**
```python
self.assertFalse(imagem_ok(png_bytes(300, 300))); self.assertTrue(imagem_ok(jpeg_bytes(1024, 1024))); self.assertFalse(imagem_ok(b"html"))
p = render(ITEM_FIXTURE, jpeg_bytes(1024, 1024), tmp / "a.png")
self.assertEqual(Image.open(p).size, (1000, 1500))
p = render({**ITEM_FIXTURE, "linha1": "<script>x</script>"}, jpeg_bytes(1024, 1024), tmp / "b.png")   # escape: não quebra
```
Pular `render` com `skipUnless(playwright instalado)`.
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar o recorte do logo (Pillow, salvo uma vez), as fontes, `modelo.html` e `arte.py`. **Step 4:** Rodar → PASS.
- [ ] **Step 5: Conferência visual.** Gerar 3 artes com produtos reais (o Mini Jesus mais vendido, um item de "Organização" e um de "Periféricos") e montar uma imagem lado a lado com `machenike-k500b-b87.png` e `prateleira-setup.jpg`. Ajustar até o padrão bater: hierarquia, margens, verde, legibilidade no celular (ver a 400 px de largura).
- [ ] **Step 6:** Commit `feat(pinterest): arte automática no padrão visual dos pins`

### Task 4: Revisão visual e publicador

**Files:** Create `integracoes/pinterest/escala/publicar.py`, `integracoes/pinterest/estado_escala.json` (`{"schemaVersion":1,"posts":{}}`); Modify `integracoes/pinterest/escala/gemini.py`, `tests/test_pinterest_escala.py`

**Interfaces:**
- Consumes: Tasks 1–3; `existing_pins`, `normalize`, `checkpoint` de `fila_automatica`; `find_board` de `publicar_lote`; `pinterest_request` de `api`; `affiliate_description` de `link_rules`.
- Produces:
  - `revisar(api_key: str | None, png: bytes, titulo_original: str, http=urlopen) -> dict` → `{"aprovado": bool, "motivos": list[str]}`. O prompt pede reprovação se houver:
    - foto borrada ou pixelada;
    - texto cortado ou sobreposto;
    - produto da foto incompatível com o título original;
    - qualquer preço ou desconto escrito.

    Sem chave ou em erro → `{"aprovado": False, "motivos": ["revisão indisponível"]}`.
  - `run(rows, state, token, gemini_key, publish=False, save=None, baixar=None, render_fn=render, revisar_fn=revisar, agora=None, limite_dia=5) -> dict` — retorna `{"publicado": item_id | None, "motivo": str}`:
    - `state["posts"][item_id]` = `{"status": "uncertain"|"published"|"existing"|"reprovado"|"imagem_ruim", "pinId"?, "link", "sha256"?, "motivos"?, "at"}`;
    - aborta se houver `uncertain`;
    - conta `published` nas últimas 24 h e respeita `limite_dia`;
    - percorre `candidatos(rows, usados=set(state["posts"]))`:
      - baixa a foto; se falhar `imagem_ok` → `imagem_ruim` e segue;
      - título via `titulo_curto`, depois render e `revisar`; reprovado → `reprovado` e segue;
      - se o link já existe no Pinterest (`existing_pins`) → `existing` e segue;
    - em modo prévia (`publish=False`): salva o PNG em `saida/pin-<item_id>.png`, imprime `PRÉVIA <item_id>` e para no 1º aprovado;
    - em publicação:
      - grava `uncertain` → `save`;
      - POST `/pins` com `board_id`, `title = (linha1+" "+linha2).strip()[:100]`, `description = affiliate_description(f"{linha1} {linha2}: achado da Shopee com {vendas_txt}. Veja detalhes e condições no anúncio")`, `link = affiliate_url`, `alt_text`, `media_source` PNG base64;
      - confere o pin criado (link e pasta), como `fila_afiliados.run`;
      - grava `published` com `pinId` e `sha256`;
      - imprime `PUBLICADO <item_id>: https://www.pinterest.com/pin/<id>/`.
  - `main()`: lê `_data/shopee_gamer_publicados.json` e o estado. `--publish` exige `GITHUB_ACTIONS=true`, `GITHUB_REF=refs/heads/main` e `MIRA_PINTEREST_ESCALA_ENABLED=true`, senão `RuntimeError`. `save = lambda s: checkpoint(s, path=STATE_ESCALA, persist_git=True)`.

- [ ] **Step 1: Testes** (tudo injetado, sem rede):
```python
r = run(ROWS, novo_estado(), "tok", "k", publish=True, save=saves.append, baixar=foto_ok, render_fn=render_falso, revisar_fn=aprova, api=api_falsa)
self.assertEqual(saves[0]["posts"]["1"]["status"], "uncertain")            # grava antes do POST
self.assertEqual(api_falsa.posts[0]["link"], "https://s.shopee.com.br/abc") # link original
self.assertNotRegex(api_falsa.posts[0]["description"], r"R\$|%|desconto")
self.assertIn("Publicidade", api_falsa.posts[0]["description"])
r = run(ROWS, estado_com("1", "uncertain"), ...);  → assertRaises(RuntimeError)
r = run(ROWS, estado_com_5_publicados_hoje(), ...) → r["publicado"] is None and "limite" in r["motivo"]
r = run(ROWS, novo_estado(), ..., revisar_fn=reprova) → nada postado; estado "reprovado" com motivos
r = run(ROWS, novo_estado(), ..., baixar=foto_pequena) → "imagem_ruim"; segue para o próximo
self.assertEqual(revisar(None, b"x", "t")["aprovado"], False); self.assertEqual(revisar("k", b"x", "t", http=fake_http_error())["aprovado"], False)
os.environ.pop("MIRA_PINTEREST_ESCALA_ENABLED", None); assertRaises(RuntimeError, main_com_args, ["--publish"])
```
`run` recebe `api=` (padrão: objeto com `existing_pins`, `find_board`, `request`) para os testes trocarem a API.
- [ ] **Step 2:** Rodar → FAIL. **Step 3:** Implementar. **Step 4:** Rodar → PASS; rodar também `python -m unittest discover -s tests -p 'test_pinterest*.py'` → tudo verde.
- [ ] **Step 5:** Commit `feat(pinterest): publicador automático com revisão Gemini e travas`

### Task 5: Workflow, padrão atualizado e amostras para o Caio

**Files:** Create `.github/workflows/pinterest-escala.yml`; Modify `integracoes/pinterest/PADRAO-QUALIDADE-PINS.md`, `integracoes/pinterest/README.md`

- [ ] **Step 1: Workflow:**
  - `schedule` 5× ao dia (`0 12,15,18,21 * * *` e `0 0 * * *` UTC = 9h, 12h, 15h, 18h e 21h em Brasília), mais `workflow_dispatch` e `pull_request` nos caminhos da escala;
  - `concurrency: {group: pinterest-escala, cancel-in-progress: false}`;
  - job `validar`: instala `pillow playwright`, `playwright install --with-deps chromium`, roda `test_pinterest_escala.py` e `publicar.py` (prévia), e envia `saida/*.png` como artefato;
  - job `publicar`: `if: github.ref == 'refs/heads/main' && vars.MIRA_PINTEREST_ESCALA_ENABLED == 'true' && github.event_name != 'pull_request'`, `permissions: contents: write`, envs `PINTEREST_ACCESS_TOKEN`, `GEMINI_API_KEY`, `MIRA_PINTEREST_ESCALA_ENABLED: ${{ vars.MIRA_PINTEREST_ESCALA_ENABLED }}`, roda `publicar.py --publish` e envia a arte e o estado como artefato (30 dias).
- [ ] **Step 2: Padrão:** acrescentar em `PADRAO-QUALIDADE-PINS.md` a seção "Pins automáticos (aprovado pelo Caio em 29/11/2026)":
  - a revisão visual humana pin a pin é substituída pela revisão do Gemini + travas desta automação;
  - o Claude confere amostras nas sessões;
  - o resto do padrão continua valendo.
- [ ] **Step 3:** `gh variable set MIRA_PINTEREST_ESCALA_ENABLED --body false`. Push da branch e PR. O CI deve passar e gerar as 3 artes de prévia.
- [ ] **Step 4: Parada para o Caio:**
  - mostrar as 3 artes ao lado das atuais;
  - pedir **uma** confirmação: "O Pinterest está cadastrado como canal no seu painel de afiliados da Shopee?";
  - **não integrar nem ligar sem as duas aprovações.**
- [ ] **Step 5:** Após aprovação: merge, `gh variable set MIRA_PINTEREST_ESCALA_ENABLED --body true`, disparar 1 execução manual, conferir o pin publicado (link, pasta, arte) e registrar em `STATUS-PROJETOS.md` da pasta de negócios.
