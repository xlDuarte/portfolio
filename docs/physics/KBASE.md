# Uma base de conhecimento de engenharia como central de chamados

Fase 9u do [plano científico](../PLANO-CIENTIFICO.md): projeto #005.

**Página:** [/cases/005/](https://gabriel-automotive-industrial-lab.vercel.app/cases/005/).

**Dados:** o despejo oficial do Stack Exchange de 2021-06-07 (Internet Archive), site Engineering Stack Exchange, sob CC BY-SA 4.0.

- **Conteúdo:** 11.577 perguntas e 15.423 respostas, de janeiro de 2015 a maio de 2021.
- **Cópia usada:** espelho `flax-sentence-embeddings/stackexchange_xml`, fixado no commit `0bea7f6` ([`data/hf/se-engineering.json`](../../data/hf/se-engineering.json)) e conferido pelo SHA-256 do 7z (29 MB).
- **Extração:** `Posts.xml` e `PostLinks.xml` saem do 7z com `py7zr`.
- **O que o site publica:** só agregados, sem texto de posts nem nomes de usuários.

**Código:** [`kbase/stack.py`](../../kbase/stack.py), com a tabela de perguntas, os tempos censurados, Kaplan-Meier, a concentração e o desenho do modelo.

**Como gerar os dados do site:** `scripts/build_kbase_9u.py`, que leva cerca de 4 s.

**Testes:** `python -m unittest tests.test_kbase_9u`.

## Procedência

A conferência foi feita contra `bshada/engineering.stackexchange.com` @ `f20d6c6`, com pares de pergunta e resposta aceita de um despejo posterior, de 2024:

- As 4.226 perguntas em comum têm o mesmo horário de criação.
- Das 4.154 perguntas com resposta aceita em 2021, só 6 faltam na cópia posterior.
- 78 perguntas antigas aparecem aceitas só depois de junho de 2021.

As duas cópias vêm do mesmo site, mas de despejos diferentes.

## Medida

| Item | Definição |
|---|---|
| Chamado | Pergunta (`PostTypeId` 1) |
| Primeira resposta | A resposta mais antiga; perguntas sem resposta são censuradas em 2021-06-01 |
| Resolução | Resposta aceita pelo autor (aproximação) |
| Autoatendimento | Contador de leituras da página, acumulado desde a publicação; leituras por ano = leituras ÷ idade da pergunta |
| Capacidade | Contas que publicaram respostas no ano e a parte das respostas escritas pelas 10 mais ativas (contas usadas só como chave anônima) |
| Modelo | Logística para "resposta em 7 dias", com variáveis conhecidas ao postar: log do tamanho do texto, código, fórmula, imagem, link, título com "?", número de tags, primeira pergunta do autor, log das perguntas anteriores e as 15 tags mais comuns. Treino em 2015–2018, teste em 2019–2020 (≥ 5 meses de acompanhamento); árvores com gradiente comparadas por DeLong |

## Resultados

- **Respondidas:** 17 % em 1 h, 64 % em 24 h, 74 % em 7 dias, 77 % em 30 dias e 80 % em 1 ano. A mediana entre as respondidas é de 4,7 h. Das ainda abertas depois de uma semana, só 24 % são respondidas no ano.
- **Funil por ano:**

  | Ano | Respondidas em 7 dias | Resposta aceita | Respostas dos 10 mais ativos |
  |---|---|---|---|
  | 2015 | 81 % | 50 % | 31 % |
  | 2020 | 72 % | 30 % | 47 % |

  As contas que respondem por ano ficam estáveis: 427 em 2015 e 494 em 2020.
- **Concentração das leituras:** as 10 % de perguntas mais lidas recebem 78 % das 10,2 milhões de leituras, e o 1 % mais lido, 37 % (Gini 0,84). Por ano de vida, as 10 % do topo ficam com 70 %.
- **Leituras e validação:** 98 % das leituras caem em perguntas com resposta, mas só 54 % em perguntas com resposta aceita.
- **Lacunas:** finite-element-method (58 % em 7 dias), chemical-engineering (62 %) e control-engineering (66 %).
- **Modelo, razões de chances:**

  | Fator | Razão de chances [IC 95 %] |
  |---|---|
  | Texto 10 vezes maior | 0,55 [0,45; 0,67] |
  | Título com "?" | 1,41 [1,25; 1,59] |
  | Primeira pergunta do autor | 0,73 [0,59; 0,90] |
  | Cada tag a mais | 0,90 [0,85; 0,95] |

- **Modelo, teste em 2019–2020:**
  - AUC de 0,573 [0,553; 0,593]; as árvores perdem por 0,031 [−0,051; −0,011].
  - Brier de 0,205, contra 0,209 usando só a taxa média.
  - Calibração: intercepto −0,31 e inclinação 0,69.
  - Os 10 % de maior risco ficam sem resposta em 42 % dos casos, contra 29 % no geral.

## Leitura

1. **A primeira semana decide.** Uma central interna deve escalar uma pergunta sem resposta no terceiro dia; depois disso, a chance de alguém responder cai muito.
2. **Poucas páginas atendem quase toda a demanda.** Revisar e validar as poucas centenas de páginas mais lidas rende mais que escrever conteúdo novo.
3. **A dependência de poucos especialistas cresceu** enquanto a taxa de resposta caiu. É o risco de "bus factor" de qualquer base interna.
4. **Prever quais perguntas ficam sem resposta, pela forma, não funciona bem.** A hipótese que sobra, não testada aqui, é que pesa mais a disponibilidade de especialistas.

## Limites

- **Comunidade voluntária e pública,** não uma central paga.
- **Leituras incluem robôs** e buscas que não resolveram nada.
- **"Aceita" depende de o autor marcar.**
- **Despejo de 2021:** as perguntas de 2021 têm acompanhamento curto.

## Referências

- Stack Exchange, Inc. *Stack Exchange Data Dump* (Internet Archive, 2021-06-07), CC BY-SA 4.0.
- Kaplan, E. L., Meier, P. (1958). Nonparametric estimation from incomplete observations. *JASA* 53(282).
- Mamykina, L. et al. (2011). Design lessons from the fastest Q&A site in the West. *CHI '11*.
