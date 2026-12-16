# Matriz de risco contra o risco que ela deveria ordenar

Fase 9n do [plano científico](../PLANO-CIENTIFICO.md): projeto #086.

**Página:** [/cases/business/086/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/086/).

**Dados:** OSHA Severe Injury Reports, indústria de transformação (NAICS 31–33), estados sob a OSHA federal, 2015–2023. É o período da codificação OIICS 2.01. A procedência (cópia fixada, SHA-256 e segunda cópia independente) está em [INJURIES.md](INJURIES.md) e `data/osha/manifest.json`.

**Código:** [`riskmatrix/matrix.py`](../../riskmatrix/matrix.py) reúne:

- níveis, pontuação e cores;
- concordância, inversões e lacunas;
- estabilidade por sorteio;
- intervalo do risco.

**Como gerar os dados do site:** `scripts/build_riskmatrix_9n.py`, que leva cerca de 6 s.

**Testes:** `python -m unittest tests.test_riskmatrix_9n`.

## Desenho

**Perigo:** cada código de evento OIICS com 20 relatos ou mais. São 93 perigos, que cobrem 96,6 % dos 28.676 relatos.

**Eixos da matriz:**

- **Probabilidade:** relatos por ano. Níveis 1–5 pelos cortes 3, 10, 30 e 100, com fator ≈ 3 entre níveis.
- **Impacto:** parcela dos relatos com amputação ou perda de olho. Níveis 1–5 pelos cortes 5, 20, 40 e 60 %.

**Pontuação e cores:** pontuação = P × I. Cores: 1–4 baixo, 5–9 médio, 10–14 alto, 15–25 crítico.

**Risco de referência:** o produto dos eixos, ou seja, amputações ou perdas de olho esperadas por ano. A matriz é julgada contra o produto das próprias entradas, como em Cox (2008, *Risk Analysis* 28:497–512).

**Intervalo do risco:** contagem de relatos graves ~ Poisson.

## Medidas

**Concordância:** τ-b de Kendall entre pontuação e risco.

**Inversão:** par de perigos em que a pontuação mais alta fica com o risco mais de 2 vezes menor.

**Lacuna:** par de perigos com a mesma pontuação e risco mais de 10 vezes diferente.

**Desenhos alternativos:** mesmos dados com outros cortes:

- frequência com cortes dobrados ou pela metade;
- impacto em faixas iguais de 20 %;
- frequência em escala linear;
- quintis dos dois eixos.

**Ruído de amostragem:** 2.000 sorteios. Em cada um, relatos ~ Poisson(n) e graves ~ Binomial(relatos, k/n), mantendo as taxas observadas. Mede-se em quantos sorteios a cor original se mantém.

**Fora do tempo:** a mesma matriz em 2015–2019 e em 2020–2023, com taxas anuais de cada período.

## Resultados

**Concordância:**

- τ = 0,82.
- 95 inversões e 144 lacunas entre 3.915 pares comparáveis.

**Faixas:**

| Cor | Perigos | Parte das amputações esperadas | Faixa de risco |
|---|---|---|---|
| Crítico | 11 | 90 % | de 7,1 a 391 por ano (55 vezes) |
| Baixo | 58 | 1,5 % | cobre 28 % dos relatos |

**Exemplo de inversão:** "atingido por objeto que caiu de veículo ou máquina" tem 20,7 amputações por ano e fica alto. "Atingido por parte de veículo motorizado que girou" tem 7,1 e fica crítico, porque está numa linha de impacto acima.

**Desenhos alternativos:**

- **Cores trocadas:** de 17 % a 55 % dos perigos mudam de cor.
- **Críticos:** vão de 3 (escala linear, 62 % das amputações) a 22 (quintis).

**Ruído de amostragem:** 17 perigos mantêm a cor em menos de 80 % dos sorteios. A estabilidade média é 92 %.

**Fora do tempo:**

- **Cores:** 20 % dos perigos mudam de cor.
- **Ordem pelo risco:** quase não muda (Spearman 0,91).
- **Coincidências:** 9 dos 10 maiores riscos e 10 dos críticos são os mesmos nos dois períodos.

## Leitura e limites

- **O que a matriz acerta e esconde:** ela acerta o grosso, porque os maiores riscos ficam críticos. Mas esconde diferenças de dezenas de vezes dentro de uma cor, e a faixa do meio depende de cortes e de ruído. Com os números à mão, ordenar pelo produto é mais informativo e não custa mais.
- **Impacto é escolha de valor:** amputação ou perda de olho deixa de fora fraturas e internações por queda ou queimadura. Outra escala de impacto muda a ordem. A comparação é justa porque usa os próprios eixos da matriz, não porque esse seja o único dano que importa.
- **Não há exposição:** relatos por ano não são probabilidade por trabalhador.
