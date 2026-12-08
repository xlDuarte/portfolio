# Base de clientes com transações reais

Fase 9a do [plano científico](../PLANO-CIENTIFICO.md): projetos #039, #081 e #084. As três páginas usam os mesmos dados reais: Online Retail II (UCI nº 502, CC BY 4.0), uma atacadista online de presentes do Reino Unido cujos clientes são, na maioria, pequenos lojistas.

| Projeto | Pergunta | Página |
|---|---|---|
| #039 Recompra de peças | Quantas vezes cada cliente vai comprar no ano seguinte, e quem ainda está ativo? | [/cases/classification/039/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/039/) |
| #081 LTV | Quanto cada cliente vai gastar, e a ordenação acerta quem concentra a receita? | [/cases/business/081/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/081/) |
| #084 ABC/RFM | Os segmentos existem, são estáveis e preveem o futuro? | [/cases/business/084/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/084/) |

**Código:**

- [`customers/clv.py`](../../customers/clv.py): BG/NBD, MBG/NBD, gama-gama, simulação e métricas de ordenação.
- [`customers/segments.py`](../../customers/segments.py): variáveis RFM, k-means, silhueta, estabilidade por bootstrap, η².

**Como gerar os dados do site:**

1. `python scripts/fetch_online_retail.py --verify`
2. `python scripts/build_customers_9a.py` (cerca de 3 min)

O resultado vai para `site/data/customers-9a.json`. **Testes:** `python -m unittest tests.test_customers_9a`.

---

## 1. Procedência e limpeza

**Fonte.** Chen (2019), UCI nº 502, DOI 10.24432/C5CG6D, CC BY 4.0. O espelho é `michaelmallari/online-retail-ii` @ `433602b`, a pasta de trabalho original com duas planilhas.

- O SHA-256 da pasta de trabalho é igual ao id do objeto LFS no Hub.
- São 1.067.371 linhas. A contagem confere com a ficha da UCI e com um segundo espelho em CSV (`attik/Online-Retail-II-UCI` @ `0b3df9f`).

**Limpeza.** Cada etapa está contada em `data/online-retail/manifest.json`:

| Etapa | Linhas |
|---|---|
| Original | 1.067.371 |
| Sem linhas idênticas (as planilhas repetem 1 a 9/12/2010, 1.088 faturas) | 1.033.036 |
| Com cliente identificado | 797.885 |
| Sem cancelamentos (18.390), códigos que não são produto (2.858) e quantidade ou preço ≤ 0 (60) | 776.577 |

A tabela versionada (`invoices.csv.gz`, 565 kB) tem 36.594 faturas de 5.852 clientes. Uma compra é um dia com fatura; recompra é cada dia de compra depois do primeiro.

**Desenho.**

- Clientes com primeira compra até 30/09/2010: 3.538, com pelo menos 13 semanas de histórico.
- Calibração até 31/12/2010; teste de 01/01 a 09/12/2011 (49 semanas).
- A base começa em dezembro de 2009 e a empresa já existia antes, então a primeira compra vista não é a aquisição do cliente. Como checagem, o teste é refeito com os 1.844 clientes vistos pela primeira vez a partir de março de 2010.

---

## 2. #039 — BG/NBD e MBG/NBD

As fórmulas de E[X(t)], E[Y(t) | x, t_x, T] e P(ativo) dos dois modelos foram conferidas por simulação da história geradora (`tests/test_customers_9a.py`). Para o MBG/NBD, E[X(t)] = b/(a−1) · [1 − (α/(α+t))^r · ₂F₁(r, b+1; a+b; t/(α+t))], derivado na mesma linha do BG/NBD.

| | BG/NBD | MBG/NBD | Taxa histórica |
|---|---|---|---|
| Recompras previstas no teste (reais: 10.464) | 13.840 (+32 %) | 13.871 (+33 %) | 13.939 (+33 %) |
| Erro absoluto médio por cliente | 2,12 | 2,13 | 2,15 |
| Spearman | 0,64 | 0,64 | 0,63 |
| AUC da P(ativo) para comprar em 2011 | 0,38 | 0,68 | — |

- **O abandono não é identificável.** a e b têm IC de 0,03 a mais de 10⁴ (bootstrap de 100 reamostras de clientes), e a probabilidade média de abandono por compra sai em 0,3 % a 0,4 %. A verossimilhança dos dois modelos é praticamente igual (−38.827 e −38.828).
- **A P(ativo) do BG/NBD ordena pior que o acaso.** Ele dá P(ativo) = 1 a quem nunca recomprou, mas só 31 % desses clientes compraram em 2011. O MBG/NBD corrige isso (AUC 0,68), mas perde para a recência sozinha (0,77). Ordenar pelo número esperado de compras dá 0,79.
- **O ajuste das frequências na calibração é rejeitado:** χ² = 29,5 com 3 graus de liberdade.
- **O viés vem sobretudo da sazonalidade.** Com testes de 23 semanas, ele é de −9 % (calibração até jun/2010), +48 % (até dez/2010) e −5 % (até jun/2011). O modelo supõe ritmo constante, e a atacadista vende muito mais no último trimestre.
- **Com os clientes vistos a partir de março de 2010, o viés sobe para +42 %.**

## 3. #081 — gama-gama e valor do cliente

- **Parâmetros:** p = 2,18, q = 3,60, γ = 505. O gasto médio por compra é £ 423 pelo modelo, contra £ 421 observado, em 2.624 clientes com recompra.
- **Independência:** Spearman entre frequência e gasto médio de 0,19, com IC [0,15; 0,23]. A violação é leve.
- **Gasto por compra no ano seguinte** (1.968 clientes com recompra nos dois períodos): erro absoluto médio de £ 206 com o gama-gama, £ 208 com a média do cliente e £ 299 com a média geral.
- **Receita prevista para 2011:** £ 6,87 mi, contra £ 6,04 mi reais (+14 %).

| Ordenação | Receita de 2011 capturada pelos 20 % do topo | Gini normalizado |
|---|---|---|
| MBG/NBD × gama-gama | 74,9 % | 0,859 |
| Taxa histórica × gasto médio | 74,4 % | 0,859 |
| Receita na calibração | 74,0 % | 0,856 |
| Ordenação perfeita | 83,6 % | 1 |

A diferença entre o modelo e a receita passada é de 0,9 ponto, com IC [−0,1; 1,7] pontos por bootstrap de clientes.

## 4. #084 — segmentação RFM

| Segmentação | η² do log da receita de 2011 | Estabilidade (ARI médio; 5º percentil) |
|---|---|---|
| Pontuação RFM por quintis (3 a 15) | 36,6 % | — |
| Decis de valor (MBG/NBD × gama-gama) | 35,9 % | — |
| k-means, 5 grupos | 31,7 % | 0,92; 0,86 |
| k-means, 4 grupos | 30,7 % | 0,88; 0,78 |
| k-means, 2 grupos (melhor silhueta, 0,37) | 25,0 % | 0,97; 0,94 |

A silhueta fica entre 0,26 e 0,37 de 2 a 8 grupos: estrutura fraca, com clientes num contínuo. Os 2 grupos separam ativos frequentes (84 % compraram em 2011) de compradores de uma vez (43 %). Para prever, a pontuação RFM simples é tão boa quanto o modelo de valor e melhor que qualquer k-means.

---

## 5. Limites

- É um só varejista online, de 2009 a 2011. Os clientes são lojistas, mas o produto é presente, não peça industrial.
- Não há devoluções descontadas nem margem: o valor é receita, não lucro.
- O BG/NBD e o MBG/NBD são estacionários. Um fator sazonal ou um modelo com covariáveis no tempo é o passo seguinte para prever volume.
