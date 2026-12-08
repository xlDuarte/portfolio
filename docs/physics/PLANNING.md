# Demanda, hierarquia e tráfego com dados reais

Fase 8b do [plano científico](../PLANO-CIENTIFICO.md): projetos #027, #062 e #065.

| Projeto | Dados | Página |
|---|---|---|
| #027 Volume de forjados | Produção industrial de materiais duráveis (IPDMAT) e novas encomendas de bens duráveis (AMDMNOx), FRED-MD 1959–2025; não versionado | [/cases/027/](https://gabriel-automotive-industrial-lab.vercel.app/cases/027/) |
| #062 S&OP hierárquico | Vendas diárias de 118 SKUs de massa de 4 marcas, 2014–2018 (UCI nº 611, CC BY 4.0); versionado em `data/hier-sales/` | [/cases/timeseries/062/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/062/) |
| #065 Tráfego de mensagens e APIs | 16,8 milhões de requisições reais ao serviço de código do Azure LLM inference trace 2024 (CC BY 4.0); contagens por segundo versionadas em `data/azure-llm/` | [/cases/timeseries/065/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/065/) |

**Código:**

- [`planning/statespace.py`](../../planning/statespace.py): nível local, tendência local, AR e VAR com variância acumulada.
- [`planning/hierarchy.py`](../../planning/hierarchy.py): matriz de soma, suavização exponencial vetorizada, OLS, WLS, MinT com covariância encolhida.
- [`planning/arrivals.py`](../../planning/arrivals.py): ciclo diário, binomial negativa, MMPP por EM, quantil da mistura, dispersão por escala.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch fred-md`
2. `python scripts/fetch_hier_sales.py --verify` e `python scripts/fetch_azure_llm.py --verify` (conferem os arquivos versionados; sem `--verify`, baixam de novo)
3. `python scripts/build_planning_8b.py` (cerca de 1,5 min; requer statsmodels)

O resultado vai para `site/data/planning-8b.json`. **Testes:** `python -m unittest tests.test_planning_8b`.

---

## 1. Procedência

**FRED-MD.** É o mesmo espelho da fase 8a (`autogluon/fev_datasets` @ `d3e7e72`, safra de 2025), com as séries IPDMAT e AMDMNOx. Não há série pública de vendas de forjados; materiais duráveis é o agregado mais próximo.

**Vendas de massa.** Fonte: Mancuso, Piccialli e Sudoso (2021), *Expert Systems with Applications*, DOI 10.17632/njdkntcpc9.1, UCI nº 611, CC BY 4.0. O espelho é `autogluon/fev_datasets`, config `hierarchical_sales_1D` (via Salesforce/GiftEval), no mesmo commit.

- O SHA-256 do parquet é igual ao id do objeto LFS no Hub. Isso confere a integridade, não a origem.
- São 1.825 dias, de 2014-01-02 a 2018-12-31.
- Há 27 dias sem nenhuma venda em nenhum SKU: Páscoa, 1º de maio, 15 de agosto, Natal e Ano-Novo, com a loja fechada. Esses dias entram como zero.
- A flag de promoção da base original não está no espelho.

**Tráfego.** Fonte: Azure Public Dataset, "Azure LLM inference trace 2024", serviço de código (Stojkovic et al., HPCA 2025), CC BY 4.0, baixado das releases do repositório `Azure/AzurePublicDataset`.

- O original tem 692 MB e não é versionado. O manifesto guarda o SHA-256 dele (`71de5c55…`) e o das contagens por segundo derivadas.
- O trace cobre 604.800 segundos a partir de 2024-05-10 00:00 UTC, uma sexta-feira.
- São 16.803.695 requisições, sem linhas fora de ordem. Há 2.391 segundos sem nenhuma requisição.

**Avaliados e não adotados:**

- *Azure Functions 2021:* vem em RAR, sem descompactador neste ambiente.
- *Azure LLM 2023:* cobre só uma hora.
- *M5, Favorita e turismo australiano:* hierarquias maiores ou de outro domínio. A base de massa tem a forma total → família → item do S&OP.

---

## 2. #027 — espaço de estados e indicador antecedente

Procedimento:

- Modelos no log do índice, com janela móvel de 360 meses.
- 294 origens mensais, de jan/2000 a jun/2024.
- Os modelos de componentes não observados são reestimados a cada 12 origens e refiltrados entre elas.

| Modelo | CRPS 1 mês | CRPS 12 meses | Cobertura 80 % a 12 meses |
|---|---|---|---|
| Passeio aleatório | 0,0070 | 0,0406 | 67 % |
| Nível local (Kalman) | 0,0071 | 0,0405 | 71 % |
| Tendência local (Kalman) | 0,0069 | 0,0628 | 92 % |
| AR(2) nas variações | 0,0069 | 0,0436 | 87 % |
| VAR(2) com encomendas | 0,0070 | 0,0435 | 88 % |

- **O ruído de medida sai praticamente zero.** A variância do ruído do nível local fica em 10⁻⁸ da variância total, então o nível local é o passeio aleatório. Uma variante com ciclo AR(1) degenera do mesmo jeito e foi descartada.
- **Projetar a inclinação piora a previsão.** A tendência local erra mais a 12 meses: diferença de CRPS +0,022, IC 95 % [0,006; 0,043]. Mesmo olhando para trás, a inclinação estimada tem faixa de ±11 pontos percentuais ao ano.
- **As encomendas quase não antecipam a produção.** A correlação das variações é 0,38 no mesmo mês e 0,19 com um mês de defasagem. O VAR melhora o CRPS do AR(2) em 0,2 % a 12 meses, com IC que exclui o zero por pouco; de 1 a 6 meses, não há diferença.
- **Na crise de 2008** (18 origens, horizonte de 6 meses), o intervalo de 80 % do passeio aleatório contém o valor real em 11 % das vezes.

## 3. #062 — reconciliação hierárquica

Procedimento:

- Vendas semanais (segunda a domingo) em 260 semanas e 123 séries: 1 total, 4 marcas e 118 SKUs.
- Previsões-base por suavização exponencial simples, uma por série.
- 104 origens semanais, horizontes de 1 a 8 semanas.

MASE médio de 1 a 8 semanas:

| Método | Total | Marcas | SKUs | Todas |
|---|---|---|---|---|
| Base (separadas) | 1,224 | 1,230 | 0,941 | 0,953 |
| Bottom-up | 0,980 | 1,194 | 0,941 | 0,950 |
| Top-down (proporções) | 1,224 | 1,305 | 1,030 | 1,040 |
| OLS | 1,155 | 1,266 | 1,031 | 1,039 |
| WLS estrutural | 1,034 | 1,221 | 0,963 | 0,972 |
| WLS variância | 0,998 | 1,194 | 0,940 | 0,949 |
| MinT shrink | 1,056 | 1,200 | 0,943 | 0,952 |

- **As previsões separadas não somam.** A soma dos SKUs difere do total previsto em 16 %, em média.
- **Contra a base, o MinT corta o erro do total em 13,8 %** (IC [−19,0 %; −8,6 %]) e não muda os SKUs.
- **Contra o bottom-up, o MinT é 7,7 % pior no total** (IC [+2,3 %; +13,6 %]). Com 118 SKUs e 150 a 250 semanas de resíduos, a covariância é mal estimada mesmo encolhida (λ médio 0,17).
- **O WLS pela variância empata com o bottom-up.** Ele usa só a diagonal da covariância.

## 4. #065 — chegadas em rajada

Procedimento:

- Contagens a cada 10 s.
- O ciclo diário de dias úteis e de fim de semana é estimado nos 5 dias de treino (sexta a terça).
- O teste é feito na quarta e na quinta: 17.280 janelas, com previsão de um passo.

| Modelo | Log score | Acima do P99 (meta 1 %) | Capacidade P99 / média |
|---|---|---|---|
| Poisson constante | −121,95 | 48,5 % | 0,77 |
| Poisson com ciclo (NHPP) | −8,74 | 37,2 % | 1,03 |
| Binomial negativa com ciclo | −5,39 | 2,0 % | 1,39 |
| MMPP, 6 regimes (BIC) | −5,08 | 1,85 % | 1,33 |

- **A dispersão das contagens por minuto é 1.221 vezes a de Poisson.** Em torno do ciclo diário, ela vai de 10 em 10 s a 1.971 em 3 h.
- **A diferença de log score MMPP − binomial negativa é 0,30**, com IC [0,26; 0,34] por blocos de uma hora.
- **Os regimes do MMPP duram cerca de 20 s.** O modelo reproduz a autocorrelação a 10 s (0,66 contra 0,62 nos dados), mas não a de 5 min (0,00 contra 0,23) nem a dispersão em horas.
- **O BIC ainda cai em K = 6.** A carga varia de forma contínua e em várias escalas, perto de memória longa.
- **O volume dos dias de teste ficou 9 % acima do ciclo do treino.** Isso explica parte das excedências acima da meta.

---

## 5. Limites

- **#027:** agregado dos EUA, dessazonalizado, não a carteira de uma forjaria.
- **#062:** varejo, não indústria. São só 5 anos, sem promoções e sem previsões probabilísticas.
- **#065:** API de inferência, não broker MQTT. É uma semana só, e o ciclo diário vem de 3 dias úteis.
