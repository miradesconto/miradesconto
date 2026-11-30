# Pinterest em escala — design

Aprovado pelo Caio em 29/11/2026 (conversa no Claude Code).

## Por quê
Em 4 meses: zero vendas, praticamente zero acessos e zero público em todos os canais. A mineração de ofertas funciona, mas a divulgação está parada: o Pinterest automático tem 1 pin aprovado (publicado em 20/11) porque cada arte é feita e aprovada à mão. O Pinterest é um buscador e traz público sem seguidores, então é o primeiro canal a escalar.

## Objetivos
- Publicar automaticamente **5 pins por dia** com os achados mais vendidos da Shopee (`_data/shopee_gamer_publicados.json`, campo `sales`).
- Arte gerada automaticamente **no mesmo padrão visual** dos pins aprovados (`integracoes/pinterest/PADRAO-QUALIDADE-PINS.md`; referências `assets/pinterest/2026-10-23-final/machenike-k500b-b87.png` e `assets/pinterest/20261113/prateleira-setup.jpg`).
- Revisão visual **automática** pelo Gemini antes de cada publicação.

## Não objetivos (ficam para as etapas 2 e 3)
Vídeos, Instagram, TikTok, YouTube, Telegram e mudanças no site.

## Antiobjetivos
- Pin com número, preço, desconto ou benefício inventado.
- Link diferente do link original de afiliado.
- Arte borrada, texto cortado ou produto diferente do anunciado.
- Ritmo que o Pinterest trate como spam (duplicatas, rajadas).
- Repositório público inchado com milhares de imagens.

## Decisões do Caio
- Etapa 1 = Pinterest em escala (depois: vídeos; depois: Telegram e site).
- Manter o padrão de layout das imagens (e futuramente dos vídeos).
- Produtos baratos, acessórios, miniaturas e decoração continuam: vendem mais fácil. Rotular decoração corretamente ("Decoração de setup"), não excluir.
- Revisão visual automática (Gemini) em vez de revisão humana pin a pin. O padrão de qualidade é atualizado para refletir isso; o Claude confere amostras nas sessões.

## Abordagens
1. **Escolhida — modelo HTML/CSS renderizado em PNG (Chromium headless no GitHub Actions):** tipografia e layout fiéis ao padrão, fácil de ajustar, sem custo.
2. Desenhar com Pillow: controle fino de texto difícil, visual inferior. Descartada.
3. Gerar cada arte com IA de imagem: lenta, pode inventar o produto, viola "produto real como protagonista". Descartada.

## Design
- **Arte 1000×1500 PNG** com:
  - logo original recortado de um pin aprovado;
  - "TECNOLOGIA PARA O SEU DIA A DIA";
  - título em 2 linhas (preto/verde) e subtítulo curto;
  - até 3 pílulas com fatos verificáveis: "+N mil vendidos" (arredondado para baixo, a partir de `sales`), "Bem avaliado na Shopee" (a mineração só aceita nota ≥ 4,5) e o rótulo da categoria;
  - foto real do produto (`image_url`, recusar se menor que 700 px);
  - botão "VER OFERTA" e rodapé "miradesconto.com.br · Publicidade • Link de afiliado".
  - **Sem preço na arte** (pin vive meses; preço muda).
- **Título curto:** o Gemini propõe título e subtítulo; um validador só aceita se toda palavra de conteúdo existir no título original da Shopee. Se falhar, vale a regra fixa: remove promoções e maiúsculas gritadas e corta nos conectores.
- **Revisão Gemini (visão):** recebe a arte + título original; responde JSON `{aprovado, motivos}`. Reprova se houver foto borrada, texto cortado ou produto incompatível. Reprovado não publica e fica registrado.
- **Publicação:** reaproveita `integracoes/pinterest/api.py` e as travas de `fila_afiliados.py` (estado "uncertain" antes do POST, conferência de link e pasta, sem duplicatas). Link = `affiliate_url` original.
- **Ritmo:** 1 pin por execução, 5 execuções por dia em horários espaçados; nunca repete produto (`item_id`).
- **Armazenamento:** a imagem não é commitada; fica como artefato da execução (30 dias). O estado guarda item, hash, pin e resultado da revisão.
- **Rotulagem nos pins:** decoração e miniaturas recebem a pílula "Decoração de setup". O filtro `is_tech` do site **não** é alterado nesta etapa, porque isso tiraria miniaturas do site; a etiqueta correta no site fica para a etapa 3.
- **Trava de ativação:** variável do repositório `MIRA_PINTEREST_ESCALA_ENABLED` (começa `false`). Só vira `true` depois que o Caio aprovar 3 amostras e confirmar que o Pinterest está cadastrado como canal no painel de afiliados da Shopee.

## Fica com o construtor
Fontes (livres, OFL) próximas às dos pins atuais, desenho das ondas verdes em SVG/CSS, horários exatos das execuções, prompt do Gemini.
