# Risco e previsão com dados de mercado reais

Fase 8a do [plano científico](../PLANO-CIENTIFICO.md), com os projetos #068, #018 e #061. Os projetos #027, #062 e #065 ficam para a fase 8b.

| Projeto | Dados | Página |
|---|---|---|
| #068 Câmbio | Cotação diária de reais por dólar, Federal Reserve H.10 (DEXBZUS), de 1995 a 2026, versionada em `data/fx/` | [/cases/timeseries/068/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/068/) |
| #018 Ações de aço e automóveis | Preço diário ajustado de NUE, STLD, F e GM, de um espelho do S&P 500; não versionado | [/cases/018/](https://gabriel-automotive-industrial-lab.vercel.app/cases/018/) |
| #061 Preço de aço e ligas | PPI de metais e produtos metálicos (PPICMM), do FRED-MD, de 1959 a 2025; não versionado | [/cases/timeseries/061/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/061/) |

**Código:**

- [`markets/risk.py`](../../markets/risk.py): GARCH, EWMA, VaR/ES e os backtests.
- [`markets/forecast.py`](../../markets/forecast.py): previsões probabilísticas mensais.
- [`markets/data.py`](../../markets/data.py).

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch fred-md`
2. `python scripts/fetch_hf.py fetch sp500-daily`
3. `python scripts/build_markets_8a.py` (cerca de 6 min; requer statsmodels, de `requirements/timeseries.txt`).

O resultado vai para `site/data/markets-8a.json`.

**Testes:** `python -m unittest tests.test_markets_8a`.

---

## 1. Procedência

**Câmbio.** A série é a H.10 do Federal Reserve (DEXBZUS no FRED), obtida pelo pacote aberto `datasets/exchange-rates` (ODC-PDDL), commit `187f942`.

- São 8.321 dias úteis de jan/1995 a nov/2026. Em 323 deles, feriados nos EUA, não há cotação.
- A H.10 é a taxa de compra de Nova York ao meio-dia, não a PTAX do Banco Central. O portal do BCB e o FRED não são alcançáveis deste ambiente.
- O manifesto guarda o SHA-256 do arquivo do espelho e do subconjunto versionado.

**Ações.** Fonte: `jwigginton/timeseries-daily-sp500` @ `9a3bb40`, com componentes atuais do S&P 500 de 1980 a mar/2024, originalmente do Yahoo Finance.

- O espelho não declara licença. Por isso os preços não são redistribuídos e só se publicam estatísticas derivadas.
- O conjunto tem só as empresas que estão hoje no índice; a US Steel, por exemplo, não aparece.
- Ações brasileiras não têm fonte aberta alcançável daqui.

**PPI de metais.** Série PPICMM (BLS) na base FRED-MD, safra de 2025 (McCracken e Ng, 2016), obtida pelo espelho `autogluon/fev_datasets` @ `d3e7e72`. O espelho remete aos termos da fonte.

**Avaliado e descartado:** o pacote `datasets/commodity-prices`, com preços do FMI de minério de ferro e metais.

- O README remete aos termos do FMI, que proíbem redistribuição.
- O arquivo `_v2` tem colunas desalinhadas: a coluna de data contém valores de índice.

---

## 2. #068 — risco cambial dos dois lados

Procedimento:

- Retornos logarítmicos diários em %.
- Teste de 2005-01-03 a 2026-11-23, 5.485 dias.
- Janela móvel de 1.500 dias, com reestimação a cada 21 dias úteis.
- GARCH(1,1) por máxima verossimilhança em implementação própria. A recursão da variância usa `scipy.signal.lfilter`, e o ajuste foi conferido em série simulada.

**Alta do dólar** (perda do importador), VaR 1 %:

| Modelo | Violações | Kupiec p | Christoffersen p | Z2 (ES) | Log score |
|---|---|---|---|---|---|
| Constante | 1,46 % | 0,001 | 0,001 | −0,97 | −1,448 |
| Simulação histórica | 1,39 % | 0,007 | 0,004 | −0,45 | −1,411 |
| EWMA normal | 2,02 % | < 0,001 | 0,28 | −1,43 | −1,295 |
| GARCH normal | 1,62 % | < 0,001 | 0,69 | −0,93 | −1,281 |
| GARCH t | 1,22 % | 0,11 | 0,84 | −0,36 | −1,250 |

**Queda do dólar:** o GARCH-t viola em 0,51 % dos dias (Kupiec p < 0,001) e fica conservador demais. Nenhum modelo simétrico acerta as duas caudas. Mesmo do lado da alta, o GARCH-t subestima o ES (Z2 p = 0,007).

**Na crise de 2008** (144 dias, alta do dólar), as violações por modelo foram:

| Modelo | Violações |
|---|---|
| Constante | 21 |
| Simulação histórica | 15 |
| EWMA | 4 |
| GARCH normal | 3 |
| GARCH t | 1 |

**Previsão do nível.** Em 261 origens mensais, a 21 dias:

| Modelo | RMSE (% do nível) |
|---|---|
| Passeio aleatório | 4,31 % |
| Deriva | 4,36 % |
| AR(1) nos retornos | 4,32 % |
| Holt-Winters | 4,38 % |

Pelo teste de Diebold–Mariano, nenhum modelo supera o passeio aleatório. É o resultado de Meese e Rogoff (1983).

## 3. #018 — VaR de ações

Mesmo procedimento do #068, na cauda esquerda da posição comprada. Para NUE, STLD e F, o teste vai de 2005 a mar/2024 (4.829 dias). A GM abriu capital em nov/2010, então seu teste começa em nov/2016 (1.847 dias).

**VaR 1 %** — taxa de violação, com p de Kupiec e p de Christoffersen entre parênteses:

| Modelo | NUE | STLD | F | GM |
|---|---|---|---|---|
| Constante | 2,20 % (<0,001; 0,31) | 1,86 % (<0,001; <0,001) | 2,09 % (<0,001; <0,001) | 2,82 % (<0,001; <0,001) |
| GARCH t | 1,39 % (0,011; 0,17) | 1,16 % (0,28; 0,25) | 1,26 % (0,077; 0,80) | 1,03 % (0,90; 0,53) |

- O GARCH-t passa nos dois testes em 3 de 4 ações. A volatilidade constante não passa em nenhuma.
- A curtose dos retornos fica entre 7 e 15.
- O ν mediano do GARCH-t vai de 4,4 a 7,0, e a persistência α + β, de 0,983 a 0,991.

**Na crise de 2008**, as violações do VaR 1 % foram:

| Ação | Constante | GARCH-t |
|---|---|---|
| NUE | 26 | 5 |
| STLD | 36 | 2 |
| F | 17 | 4 |

O esperado era cerca de 1,5 violação em 146 pregões.

## 4. #061 — previsão probabilística do PPI de metais

Procedimento:

- Modelos no logaritmo do índice, com janela móvel de 360 meses.
- Uma origem por mês de 2000 a 2024, com horizontes de 1, 3, 6 e 12 meses.
- Nota principal: CRPS gaussiano.

| Modelo | CRPS 1 mês | CRPS 12 meses | Cobertura 80 % a 12 meses |
|---|---|---|---|
| Passeio aleatório | 0,0197 | 0,1055 | 63 % |
| Passeio com deriva | 0,0197 | 0,1041 | 63 % |
| Holt-Winters (A,A,A) | 0,0202 | 0,1638 | 84 % |
| ETS amortecido | 0,0190 | 0,1072 | 86 % |
| ARIMA(1,1,0) | 0,0189 | 0,1023 | 79 % |

Leitura dos resultados:

- A 12 meses, o Holt-Winters erra mais que o passeio aleatório: a diferença de CRPS é +0,058, com IC 95 % por bootstrap em blocos de [0,023; 0,103].
- O ARIMA(1,1,0) fica à frente em todos os horizontes, mas sem diferença significativa: o IC a 12 meses é [−0,008; 0,002].
- As variações mensais têm autocorrelação de 0,33. Por isso o passeio aleatório, que supõe incrementos independentes, dá faixas estreitas demais.

---

## 5. Limites

- **Câmbio:** a série é a H.10, não a PTAX. Os modelos são simétricos e unidimensionais, e o VaR é de um dia.
- **Ações:** dos EUA, com viés de sobrevivência e fonte sem licença declarada. O teste só cobre perdas de um dia.
- **Metais:** é um índice de preços dos EUA, não o preço do aço no Brasil. A previsão é univariada, sem câmbio, demanda ou estoques.
