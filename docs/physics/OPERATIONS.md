# Estoque e filas com dados reais: demanda intermitente, política (s, S), lead time e escala de atendimento

Fase 7a do [plano científico](../PLANO-CIENTIFICO.md). Projetos #002, #094, #019, #013 e #067. A fase 7b (#010, #060, #066, #096) está em [NETWORKS-PROCESS.md](NETWORKS-PROCESS.md); a 7c (#016, #020, #059), em [ROUTES-PROCESS.md](ROUTES-PROCESS.md).

| Projeto | Dados | Página |
|---|---|---|
| #002 Reposição aftermarket | Vendas mensais reais de 2.674 peças automotivas (expsmooth, GPL-3, versionadas em `data/carparts/`) | [/cases/002/](https://gabriel-automotive-industrial-lab.vercel.app/cases/002/) |
| #094 Demanda e estoque | As mesmas peças; custos hipotéticos | [/cases/advanced/094/](https://gabriel-automotive-industrial-lab.vercel.app/cases/advanced/094/) |
| #019 Despacho de peças | Pedidos reais da Olist (CC BY-NC-SA 4.0, não versionados) | [/cases/019/](https://gabriel-automotive-industrial-lab.vercel.app/cases/019/) |
| #013 Armazéns | Horários reais de chegada da Olist; centro e manuseio hipotéticos | [/cases/013/](https://gabriel-automotive-industrial-lab.vercel.app/cases/013/) |
| #067 Ocupação de centros | Pedidos diários reais da Olist; hub hipotético | [/cases/timeseries/067/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/067/) |

Código: [`operations/`](../../operations/). Dados do site: `python scripts/fetch_hf.py fetch olist` (uma vez) e `python scripts/build_operations_data.py` (≈ 35 s, sementes fixas, saída idêntica byte a byte entre execuções) → `site/data/operations.json`. Navegador: [`frontend/science/operations.js`](../../frontend/science/operations.js). Testes: `python -m unittest tests.test_operations`.

---

## 1. Procedência

**Peças automotivas.** Objeto `carparts` do pacote R expsmooth (Hyndman, Koehler, Ord e Snyder, *Forecasting with exponential smoothing*, Springer, 2008; licença GPL-3). O arquivo `data/carparts.rda` tem o mesmo blob git (`111eac2`, 48.423 bytes) no repositório do autor (`robjhyndman/expsmooth`, commit `e7f8f6e`) e no espelho do CRAN (`cran/expsmooth`, commit `8447a9d`). O espelho do CRAN é gerado do pacote publicado pelo autor: a conferência é de integridade. O `.rda` fica versionado sem alteração; `carparts.csv.gz` é derivado dele (linhas = meses, colunas = peças, vazio = faltante). Os dois têm SHA-256 em `data/carparts/manifest.json`, conferido por teste. Contagens iguais à documentação: 51 meses (jan/1998 a mar/2002) × 2.674 séries, com 6.122 células faltantes. Ficam 2.509 séries completas e, delas, 2.404 com ao menos duas vendas nos 39 meses de treino.

**Olist.** Brazilian E-Commerce Public Dataset by Olist (Kaggle, `olistbr/brazilian-ecommerce`, CC BY-NC-SA 4.0). O Kaggle exige credencial; os arquivos vêm do espelho `bulutttt/olist-raw-data` no Hugging Face, fixado no commit `5acf1f3` por `data/hf/olist.json`. Os cinco arquivos usados têm o mesmo SHA-256 no espelho independente `aviahYadler/Olist_Ecommerce_Dataset` (commit `e8129bc`). Nenhum dos dois tem cartão; ambos são cópias do original, e a conferência é de integridade, não de origem. Contagens iguais à documentação: 99.441 pedidos, 112.650 itens, 32.951 produtos, 3.095 vendedores. Os arquivos ficam em `data/external/hf/olist/`, fora do git; o site publica só agregados, com citação e para uso não comercial.

**Qualidade da Olist.** Janela de 1/1/2017 a 31/8/2018 (99.092 pedidos); fora dela há poucos pedidos por mês. Marcados como faltantes na etapa correspondente: 1.359 pedidos com a entrega à transportadora antes da aprovação e 19 com a entrega ao cliente antes da transportadora. Ficaram de fora 8 pedidos "entregues" sem data de entrega.

---

## 2. #002 — demanda intermitente

Classes de Syntetos, Boylan e Croston (2005) nos 39 meses de treino: 2.098 intermitentes, 287 irregulares, 15 suaves, 4 erráticas. Mediana da demanda: 0,41 unidade/mês; 77 % dos meses de teste sem venda.

| Método (α = β = 0,1) | sMAE | sME | sMSE |
|---|---|---|---|
| SES | 1,642 | 0,089 | **13,94** |
| Croston | 1,902 | 0,000 | 15,96 |
| SBA | 1,862 | 0,057 | 15,86 |
| TSB | 1,675 | 0,051 | 14,05 |
| Previsão zero | **1,136** | 1,136 | 15,90 |

Erros da previsão plana do mês 39 contra os 12 meses de teste, divididos pela média de treino de cada peça. A previsão zero minimiza o erro absoluto porque a mediana de uma demanda intermitente é zero; métricas absolutas premiam a previsão que nunca repõe (Kourentzes, 2014).

**Níveis de reposição** (revisão mensal, prazo de 1 mês, hipótese): S é o quantil da demanda em 2 meses.

| Alvo | Normal: serviço / fill / estoque | Binomial negativa | Empírica |
|---|---|---|---|
| 80 % | 93,2 % / 72,4 % / 2,14 | 82,2 % / 41,4 % / 1,24 | 87,8 % / 58,3 % / 1,16 |
| 90 % | 95,6 % / 80,8 % / 2,78 | 85,9 % / 51,5 % / 1,95 | 93,9 % / 77,0 % / 2,09 |
| 95 % | 96,7 % / 85,4 % / 3,31 | 89,8 % / 63,2 % / 2,76 | 96,2 % / 85,0 % / 3,11 |
| 99 % | 98,2 % / 91,3 % / 4,34 | 98,7 % / 93,4 % / 5,65 | 97,3 % / 88,6 % / 3,81 |

A fórmula normal entrega serviço acima do pedido, com mais estoque. A regra empírica fica mais perto do alvo e domina a fronteira fill × estoque até ≈ 3 unidades. A binomial negativa, com variância dos erros de um passo, subestima a cauda em alvos moderados.

---

## 3. #094 — política (s, S)

Revisão periódica, prazo L = 1, faltas em atraso, custos por unidade e mês h = 1, b = 9, K ∈ {2, 10, 50} (hipóteses). Custo médio exato de cada (s, S) pela fórmula de renovação (Veinott e Wagner, 1965; Zheng e Federgruen, 1991); ótimo por busca exaustiva.

**Verificação** (binomial negativa, média 1,5 e variância 4; K = 10): busca exaustiva → (3, 10), custo 8,8698; iteração de valor relativa no MDP, sem supor a forma da política → mesma política, ganho 8,8698; simulação de 10⁶ períodos → 8,862 ± 0,022. Testes automatizados repetem a concordância e conferem que K = 0 leva ao estoque-base do jornaleiro com custo G(S).

**Demanda real** (12 meses de teste, políticas calculadas só com o treino, simulação a partir de estoque em S):

| K = 10 | Previsto | Realizado | Fill | Economia da ótima sobre ela (IC 95 %) |
|---|---|---|---|---|
| (s, S) ótima, binomial negativa | 4,69 | 5,02 | 77,4 % | — |
| (s, S) ótima, empírica | 4,65 | 4,99 | 78,4 % | −0,6 % [−1,6; 0,3] |
| Estoque-base | 6,09 | 6,11 | 71,6 % | 17,9 % [16,9; 18,9] |
| Ponto de pedido normal + lote econômico | 6,09 | 6,49 | 91,6 % | 22,6 % [20,9; 24,3] |

Com K = 2 o estoque-base fica a 3,4 % do ótimo; com K = 50 a ótima economiza 51 % sobre ele e 25 % sobre a regra de livro. O custo realizado da ótima fica 7 % acima do previsto: a demanda do teste não é estacionária em relação ao treino.

---

## 4. #019 — lead time

Lead time = da compra à entrega. Lognormal, gama e Weibull por máxima verossimilhança com locação 0; intervalo do quantil empírico pela distribuição binomial das estatísticas de ordem.

| Segmento | Pedidos | ΔAIC gama / Weibull | q95 real (IC 95 %) | Lognormal | Gama | No prazo prometido |
|---|---|---|---|---|---|---|
| Todos | 96.203 | 3.843 / 12.388 | 29,2 [29,0; 29,5] | 30,7 | 28,2 | 91,9 % |
| Peças automotivas | 3.801 | 342 / 729 | 29,8 [28,4; 31,8] | 30,5 | 28,6 | 91,4 % |
| Sudeste | 66.020 | 4.448 / 11.124 | 25,2 [25,0; 25,6] | 25,9 | 24,2 | 92,5 % |
| Nordeste | 9.015 | 709 / 2.470 | 40,5 [39,4; 41,2] | 40,2 | 38,9 | 85,6 % |
| Norte | 1.791 | 143 / 521 | 43,9 [41,4; 45,5] | 44,0 | 42,8 | 90,2 % |

A lognormal tem o menor AIC em todos os segmentos e erra o quantil de 95 % em até 1,5 dia. O SLA de 95 % fixado com o quantil empírico de 2017 cobre 94,4 % dos pedidos de 2018 no total e 89,4 % no Norte. Censura: 1.097 pedidos despachados nunca aparecem entregues até 17/10/2018. Como censurados à direita, o Kaplan–Meier leva o q95 de 29,2 para 31,8 dias, e o q99 deixa de ser identificável; os dois números delimitam a incerteza, porque parte desses pedidos provavelmente se perdeu. Etapas (todos os pedidos, medianas): aprovação 0,0 dia, separação 1,8, transporte 7,1. A correlação de postos entre separação e transporte é 0,04.

---

## 5. #013 — escala por hora

**Chegadas.** Contagens horárias de 77 semanas inteiras (6/3/2017 a 26/8/2018). Mediana da razão variância/média por hora da semana: 2,57. Com o nível de cada semana descontado, o qui-quadrado de Pearson por grau de liberdade ainda dá 1,57: as chegadas são superdispersas em relação a Poisson.

**Verificação do simulador** (M/M/c, μ = 5/h, 20 réplicas de 40 mil clientes): c = 1, λ = 4 → espera 47,3 ± 1,1 min contra 48,0 do Erlang C; c = 3, λ = 12 → 13,3 ± 0,4 contra 12,9; c = 6, λ = 27 → 14,3 ± 0,9 contra 14,8. A lei de Little medida nos registros (média temporal do número no sistema contra λ̂·Ŵ) fecha na terceira casa decimal.

**Escalas.** Manuseio lognormal com média de 12 min e CV² = 0,5; meta P(espera > 15 min) ≤ 20 % (hipóteses). SIPP: Erlang C hora a hora com as taxas das 8 semanas anteriores; teste nas 8 semanas seguintes de chegadas reais (12.917 pedidos).

| Escala | Servidor-horas/semana | ≤ 15 min | Espera média | p95 | Horas abaixo da meta |
|---|---|---|---|---|---|
| Constante no pico | 1.008 | 98,9 % | 0,7 min | 3,6 min | 1 |
| Hora a hora (SIPP) | 538 | 93,9 % | 3,2 min | 16,4 min | 12 |

---

## 6. #067 — previsão e G/G/c

**Allen–Cunneen** contra simulação (10⁶ clientes por caso, IC por 10 lotes; chegadas gama, serviço lognormal): erro de −1 % a +13 % com ocupação de 90 %. Com ocupação de 70 %, superestima até +45 % com baixa variabilidade (c<sub>a</sub>² = c<sub>s</sub>² = 0,5, c = 8) e subestima até −25 % com chegadas em rajada (c<sub>a</sub>² = 2). Com c<sub>s</sub>² = 1, a fórmula se afasta do exato porque o serviço lognormal não é exponencial.

**Previsão dos pedidos diários.** Log do nível móvel de 28 dias mais efeitos de dia da semana do ano anterior; faixas pelos erros empíricos por horizonte (43 origens, jun/2017 a mar/2018); teste em 20 origens semanais, de 2/4 a 26/8/2018, horizontes 1–14.

| | Erro % da mediana | Cobertura 80 % | Cobertura 95 % | CRPS |
|---|---|---|---|---|
| Modelo | 26,8 % | 70,4 % | 89,3 % | 35,9 |
| Semana anterior | 28,5 % | 67,1 % | 85,4 % | 39,8 |

**Capacidade** (hub hipotético de 16 h/dia, 12 min por pedido, meta de ocupação ≤ 85 %): planejando pelo quantil de 90 % da previsão, 95,7 % dos 280 dias de teste ficam na meta, com 1.360 servidor-dias. Pela mediana: 71,1 % dos dias, com 1.063 servidor-dias.

---

## 7. Limites

- Os custos de estoque, o prazo de 1 mês, o tempo de manuseio, as metas de atendimento e o hub são hipóteses de ordem de grandeza. Os números de custo e de escala mudam com elas; os métodos e as comparações relativas são o resultado.
- A Olist é um marketplace: os prazos e as chegadas não são de um centro de peças. Tratar todos os pedidos como entrada de um único centro é uma hipótese para ter volume plausível.
- Avaliações com uma divisão temporal só (#002, #094, #019) ou com 20 origens (#067). As diferenças entre métodos têm intervalo de bootstrap quando a tabela mostra; as demais não têm teste formal.
- As faixas de previsão da #067 cobrem menos que o nominal fora da amostra. A queda do fim de maio de 2018 coincide com a greve dos caminhoneiros; a relação não foi testada.
