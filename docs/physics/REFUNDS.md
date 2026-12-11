# Conciliação de notas de crédito e provisão para estornos, com faturas reais

Fase 9h do [plano científico](../PLANO-CIENTIFICO.md): projeto #088.

**Página:** [/cases/business/088/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/088/).

**Dados:** Online Retail II (UCI 502, CC BY 4.0), 1.067.371 linhas de fatura de dezembro de 2009 a dezembro de 2011. A planilha original é baixada e conferida por `scripts/fetch_online_retail.py` (procedência em `data/online-retail/manifest.json`) e fica em cache local; o site publica agregados.

**Código:**

- [`refunds/matching.py`](../../refunds/matching.py): separa vendas, notas de crédito de produto e ajustes, e concilia nota a venda (LIFO e FIFO).
- [`refunds/provision.py`](../../refunds/provision.py): triângulo de estornos, alvo da provisão, taxa por defasagem, chain-ladder e intervalo a partir dos erros em fechamentos anteriores, com reamostragem de clientes.

**Como gerar os dados do site:**

1. `python scripts/fetch_online_retail.py --verify`
2. `python scripts/build_refunds_9h.py` (cerca de 75 s)

O resultado vai para `site/data/refunds-9h.json`. **Testes:** `python -m unittest tests.test_refunds_9h`.

## Conciliação

| Item | Linhas | Valor |
|---|---|---|
| Linhas de venda de produto (cliente identificado, sem duplicata exata) | 776.577 | £ 17,07 milhões |
| Linhas de nota de crédito (prefixo C) | 18.390 | |
| Ajustes, descontos, frete e taxas (códigos M, D, POST, BANK CHARGES etc.) | 804 | £ 374.860 |
| Notas de crédito de produto | 17.586 | £ 709.953 |
| Conciliadas com venda anterior (LIFO) | | £ 675.823 (95,2 %) |
| Sem venda anterior do item ao cliente | 1.530 | £ 29.621 |
| Quantidade maior que o que restava a estornar | 181 | £ 4.510 |

- **Regra:** cada nota é alocada por quantidade às vendas anteriores do mesmo item ao mesmo cliente, da mais recente para a mais antiga. O valor conciliado usa o preço da nota (o estorno contabilizado); em 97 % do valor esse preço é igual ao da venda.
- **Sem venda anterior:** a parte do valor estornado sem venda anterior é de 60 % em dezembro de 2009 e cai com o tempo, porque são devoluções de compras feitas antes de a base começar. A partir de agosto de 2010 fica em cerca de 2 %, com picos de 10 % a 11 % em abril e julho de 2011.
- **Correções de lançamento:** duas notas do mesmo dia acima de £ 10 mil anulam pedidos de 74.215 unidades (18/01/2011) e de 80.995 unidades (09/12/2011) de um só item, somando £ 245.653, ou 36 % do valor conciliado. Ficam fora da provisão.
- **Defasagem:** por linha conciliada, a mediana é de 11 dias, o percentil 90 de 90 dias e o 99 de 340 dias. Com FIFO, a mediana iria a 39 dias e o percentil 90 a 353. Clientes que compram o mesmo item muitas vezes tornam a defasagem dependente da regra.
- **Concentração no tempo:** 72 % do valor estornado volta em até 30 dias. Por mês de venda, 59 % sai no próprio mês e 21 % no mês seguinte.

## Provisão

- **Triângulo:** 25 meses de venda × defasagem em meses. Os estornos de produto conciliados, sem as correções, somam 2,5 % do faturado.
- **Alvo:** num fim de mês T, os estornos dos 5 meses seguintes sobre vendas faturadas até T. Os fechamentos de junho de 2010 a junho de 2011 têm esse horizonte completo nos dados.
- **Métodos**, todos com dados até T:
  - **sem provisão:** zero;
  - **taxa por defasagem:** estornos na defasagem k divididos pelas vendas dos meses que já a atingiram, aplicados às vendas em aberto;
  - **chain-ladder:** fatores de desenvolvimento ponderados por volume sobre o acumulado.
- **Intervalo de 90 %:** a estimativa multiplicada pelos quantis da razão realizado/estimado que o método teve nos fechamentos anteriores T′ com T′ + 5 ≤ T, com 100 reamostragens de clientes por fechamento. Os fechamentos com menos de 5 meses de histórico ficam de fora, porque nelas as defasagens do horizonte ainda não podem ser estimadas.

| Fechamento | Realizado | Taxa por defasagem | Chain-ladder | Intervalo de 90 % |
|---|---|---|---|---|
| jun/10 | 8.695 | 16.793 | 35.456 | — |
| jul/10 | 10.748 | 14.849 | 25.561 | — |
| ago/10 | 22.224 | 14.388 | 18.197 | — |
| set/10 | 15.914 | 16.534 | 20.578 | — |
| out/10 | 25.049 | 18.668 | 22.904 | 7.372 a 13.788 (não cobre) |
| nov/10 | 13.213 | 25.137 | 26.524 | 9.915 a 17.982 |
| dez/10 | 11.177 | 18.642 | 18.221 | 7.605 a 16.848 |
| jan/11 | 28.522 | 18.015 | 17.101 | 7.436 a 42.901 |
| fev/11 | 28.111 | 13.757 | 11.501 | 5.790 a 28.856 |
| mar/11 | 29.569 | 13.077 | 11.021 | 5.594 a 26.294 (não cobre) |
| abr/11 | 7.283 | 14.543 | 12.101 | 6.075 a 28.124 |
| mai/11 | 11.323 | 15.761 | 11.851 | 6.597 a 29.302 |
| jun/11 | 13.943 | 16.072 | 12.799 | 6.615 a 39.312 |

Valores em £.

| Método | Erro absoluto médio | Viés | Erro relativo médio |
|---|---|---|---|
| Taxa por defasagem | £ 7,8 mil | −£ 0,7 mil | 50 % |
| Chain-ladder | £ 9,7 mil | +£ 1,4 mil | 70 % |
| Sem provisão | £ 17,4 mil | −£ 17,4 mil | 100 % |

- **Comparação dos métodos:** a taxa por defasagem erra menos que o chain-ladder em 7 dos 13 fechamentos.
- **Cobertura do intervalo:** cobriu o realizado em 7 dos 9 fechamentos em que pôde ser calculado.
- **Provisão em 30/11/2011:** £ 25,2 mil, intervalo de £ 10,4 mil a £ 76,5 mil, sobre £ 3,08 milhões de vendas nos três meses anteriores.

**Limites.**

- Os estornos se concentram em poucos clientes e notas grandes, por isso os erros relativos ficam perto de 50 % e os intervalos são largos.
- A base não informa motivo do estorno nem política de devolução.
- A defasagem depende da regra de conciliação.
- São só 13 fechamentos de avaliação.
