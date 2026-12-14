# Scorecard de fornecedores com ajuste de risco, gráfico em funil e Bayes empírico

Fase 9j do [plano científico](../PLANO-CIENTIFICO.md): projeto #091.

**Página:** [/cases/advanced/091/](https://gabriel-automotive-industrial-lab.vercel.app/cases/advanced/091/).

**Dados:** pedidos da Olist de 2017 e 2018 (CC BY-NC-SA 4.0), pelo manifesto `data/hf/olist.json`. Os arquivos só são baixados; o site publica agregados e nenhum identificador de vendedor.

**Código:** [`supplier/scorecard.py`](../../supplier/scorecard.py) reúne:

- pedidos e indicador;
- esperado sem o vendedor;
- O/E por vendedor;
- limites do funil;
- φ e τ²;
- Gama–Poisson e posterior;
- p de Poisson;
- Benjamini–Hochberg.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch olist`
2. `python scripts/build_supplier_9j.py` (cerca de 20 s)

**Testes:** `python -m unittest tests.test_supplier_9j`.

## Indicador e ajuste de risco

- **Pedidos usados:** pedidos de um único vendedor já entregues à transportadora (96.305 de 99.441).
- **Atraso:** a entrega à transportadora ocorre depois da data-limite de envio dos itens. Isso acontece em 9,1 % dos pedidos. Entre os pedidos atrasados nessa etapa, 21 % chegam ao cliente depois da data prometida, contra 5 % dos demais.
- **Esperado:** vem de uma regressão logística sem o vendedor, com semana da compra, log do número de itens e log do peso. Cada ano tem o seu próprio modelo. O é a soma dos atrasos do vendedor e E a soma das probabilidades.

| Ano | Pedidos | Vendedores | Atraso |
|---|---|---|---|
| 2017 | 43.478 | 1.687 | 9,4 % |
| 2018 (até agosto) | 52.554 | 2.314 | 8,7 % |

## Funil e dispersão

- **Funil:** limites exatos de Poisson para O dado E. Em 2017, 63 dos 904 vendedores com E ≥ 0,5 ficam acima do limite de 99,8 %, contra cerca de 1 esperado pelo acaso.
- **Dispersão entre vendedores com E ≥ 5:**
  - φ dos escores z winsorizados (10 % em cada cauda) = 9,4 (7,3 em 2018);
  - τ² de DerSimonian–Laird no log da razão = 0,66 (τ = 0,82; 0,69 em 2018).
- **Com a dispersão no limite:** com φ, 12 vendedores ficam fora; com τ² como efeito aleatório, nenhum. A diferença entre vendedores é estrutural, e a pergunta útil vira quem está no fim da fila com confiança.

## Bayes empírico

- **Modelo:** O ~ Poisson(E·λ), λ ~ Gama(a, a); a = 0,64 pela verossimilhança marginal binomial negativa.
- **Efeito no ranking:** dos 10 piores pela razão bruta, 8 têm menos de 20 pedidos (6 atrasos em 7 pedidos dão razão 11,5). Pelo Bayes empírico são 6, e sobem vendedores com volume, como 28 atrasos em 37 pedidos (posterior 7,2 [5,1; 9,5]).

## Validação fora do tempo

As estimativas de 2017 preveem a razão de 2018 de 267 vendedores com E ≥ 3 em 2018:

| Previsão | Erro quadrático ponderado por E | Desvio de Poisson | Spearman |
|---|---|---|---|
| Razão bruta de 2017 | 0,947 | 5.311 | 0,60 |
| Bayes empírico de 2017 | 0,751 | 1.541 | 0,63 |
| Todos iguais (razão 1) | 1,040 | 2.427 | — |

A redução do erro quadrático com o Bayes empírico é de 0,20, IC 95 % [0,07; 0,34] por bootstrap de vendedores.

**Regras de sinalização em 2017:**

| Regra | Sinalizados (com menos de 10 pedidos) | Na validação | O/E 2017 → 2018 | Demais em 2018 | Acima do esperado em 2018 |
|---|---|---|---|---|---|
| p < 0,05 sem correção | 161 (61) | 43 | 2,7 → 2,22 | 0,67 | 74 % |
| Benjamini–Hochberg, q < 0,10 | 91 (18) | 33 | 2,9 → 2,18 | 0,74 | 82 % |
| Bayes empírico, P(λ > 1,5) > 0,9 | 93 (19) | 32 | 3,05 → 2,42 | 0,70 | 84 % |

**Limites.**

- O prazo de envio é fixado pelo marketplace e a base não traz o motivo do atraso.
- O ajuste de risco não inclui a categoria nem a região do vendedor, porque elas fazem parte do desempenho que se quer comparar.
- A validação usa só os vendedores com volume nos dois anos.
