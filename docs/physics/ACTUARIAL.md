# Frequência, severidade e prêmio Tweedie com apólices reais

Fase 9c do [plano científico](../PLANO-CIENTIFICO.md): projetos #025 e #026. Os dois usam a freMTPL2 (pacote CASdatasets, GPL-2): 678.013 apólices de responsabilidade civil de automóveis na França, com exposição em anos, fatores de risco e o custo de cada sinistro.

| Projeto | Pergunta | Página |
|---|---|---|
| #025 Frequência × severidade | O que explica quantos sinistros acontecem e o que explica quanto custam? | [/cases/025/](https://gabriel-automotive-industrial-lab.vercel.app/cases/025/) |
| #026 Prêmio Tweedie | Um modelo Tweedie substitui os dois? Que cargas vão por cima do prêmio puro? | [/cases/026/](https://gabriel-automotive-industrial-lab.vercel.app/cases/026/) |

O projeto original #025 trata custo de saúde ocupacional. O método é o mesmo; a base pública disponível é de seguro de automóveis.

**Código:** [`actuarial/glm.py`](../../actuarial/glm.py) tem o preparo, o desenho, os GLMs de Poisson, gama e Tweedie, a densidade Tweedie pela série de Dunn e Smyth, o perfil de p, a curva de Lorenz e os desvios.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch fremtpl2` (38 MB, não versionado)
2. `python scripts/build_actuarial_9c.py` (cerca de 4 min e 6 GB de RAM no pico do statsmodels)

O resultado vai para `site/data/actuarial-9c.json`. **Testes:** `python -m unittest tests.test_actuarial_9c`.

## Procedência e preparo

- **Espelho:** `mabilton/fremtpl2` @ `b645a3d`, fixado em `data/hf/fremtpl2.json` com o SHA-256 da árvore. As contagens (678.013 apólices e 26.639 sinistros) conferem com a documentação do CASdatasets.
- **Licença:** GPL-2. O arquivo não é redistribuído; o site publica estatísticas e coeficientes.

**Inconsistências conhecidas da base:**

- 9.116 apólices têm sinistros na contagem, mas nenhum registro de custo.
- 195 sinistros com custo não têm apólice.

Como o produto frequência × severidade precisa contar sinistros com custo, a contagem modelada é o número de registros de custo, limitado a 4. É o mesmo tratamento do exemplo Tweedie do scikit-learn.

**Preparo dos fatores:**

- Exposição limitada a 1 ano.
- Idade do veículo limitada a 20 anos e agrupada em faixas; idade do condutor em 8 faixas.
- Bônus-malus limitado a 150 e em log; densidade em log.
- Marca, combustível, região e área categóricas, num total de 59 parâmetros.
- Sinistros individuais limitados a € 200 mil: 21 casos, com € 7,7 mi de excedente.

**Divisão:** aleatória, 75 % treino (508.624 apólices) e 25 % teste (169.389).

## #025 — resultados

| Frequência (teste) | Desvio de Poisson médio | Gini |
|---|---|---|
| Taxa única | 0,4799 | — |
| GLM de Poisson | 0,4582 | 0,286 |
| Gradient boosting (Poisson) | 0,4493 | 0,322 |

- **Frequência média:** 0,0737 sinistro com custo por ano.
- **Bônus-malus:** elasticidade de 2,08, IC [2,02; 2,14], na frequência. Na severidade, o coeficiente fica em 0,19, IC [−0,04; 0,41].
- **Dispersão:** a de Pearson é 1,71, mas o teste de Cameron–Trivedi não rejeita Poisson (t = 1,94). As exposições curtas inflam a dispersão aparente.
- **Calibração:** 6.590 sinistros previstos contra 6.696 observados no teste. Os decis 7 a 9 ficam 7 % a 12 % subestimados.
- **Severidade:** o coeficiente de variação é 3,4. O desvio do GLM gama cai de 1,337 para 1,333 (F = 1,87, p = 7×10⁻⁵), e os 1 % maiores sinistros somam 38 % do custo.
- **Idade do condutor (referência: 30 a 40 anos):**

  | Faixa | Frequência | Severidade |
  |---|---|---|
  | 18 a 20 anos | 1,42 | 1,92 |
  | 41 a 50 anos | 1,36 | 0,91 |
  | Mais de 70 anos | 1,40 | 1,47 |

## #026 — resultados

| p | 1,3 | 1,5 | 1,7 | 1,8 | 1,85 | **1,9** | 1,95 |
|---|---|---|---|---|---|---|---|
| Log-verossimilhança | −406.444 | −325.873 | −293.519 | −284.393 | −281.143 | **−279.086** | −280.239 |

- **Gini no teste:** 0,330 no Tweedie e 0,327 em frequência × severidade. A diferença tem IC [−0,006; 0,013]: empate.
- **Decil de maior prêmio:** os dois superestimam. O Tweedie prevê € 544 por ano, o produto € 472, e o custo real é € 376.
- **Total do teste:** custo real de € 12,49 mi, contra € 13,66 mi do Tweedie e € 13,26 mi do prêmio único de treino. A amostra de teste teve custo 6 % abaixo da média do treino.
- **Prêmio puro médio:** € 152 por ano.
- **Carga de grandes sinistros:** € 21,5 por ano, que repõe o excedente acima de € 200 mil.
- **Carga de segurança para 99,5 %** (aproximação normal com variância φμᵖ): 268 % para mil apólices, 85 % para 10 mil e 27 % para 100 mil.

## Limites

- Uma carteira francesa de um ano, sem histórico de sinistros por segurado nem desenvolvimento de sinistros: os custos são estimativas da época.
- A carga de segurança pela normal subestima a cauda real.
- O prêmio é só de risco: não inclui despesas, comissões, impostos nem margem.
