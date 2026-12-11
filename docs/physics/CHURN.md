# Churn de vendedores com análise de sobrevivência, com dados reais da Olist

Fase 9i do [plano científico](../PLANO-CIENTIFICO.md): projeto #031.

**Página:** [/cases/classification/031/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/031/).

**Dados:** 3.053 vendedores da Olist, de setembro de 2016 a agosto de 2018 (CC BY-NC-SA 4.0), pelo manifesto `data/hf/olist.json`.

- Nesta fase o manifesto passou a incluir `olist_order_reviews_dataset.csv`, com o mesmo SHA-256 (`012b61c7…`) no espelho independente `aviahYadler/Olist_Ecommerce_Dataset`.
- O manifesto foi refixado com 6 arquivos.
- Os arquivos só são baixados; o site publica coeficientes e agregados.

**Código:**

- [`churn/sellers.py`](../../churn/sellers.py): tempos de vida dos vendedores, censura e variáveis do marco de 90 dias.
- [`churn/survival.py`](../../churn/survival.py): Kaplan–Meier com Greenwood, concordância de Harrell, Brier e AUC dependente do tempo com pesos pela censura, e calibração por décimo.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch olist`
2. `python scripts/build_churn_9i.py` (alguns segundos)

**Testes:** `python -m unittest tests.test_churn_9i`.

## Definições

- **Atividade:** datas de compra dos itens do vendedor, sem pedidos cancelados ou indisponíveis, até 31/08/2018. Setembro e outubro de 2018 têm só 20 pedidos.
- **Abandono:** declarado após 90 dias sem venda. O tempo vai da primeira venda até a última venda mais 90 dias, e o evento só é observado se a última venda mais 90 dias cair até o fim da base. Quem vendeu nos últimos 90 dias é censurado no fim da base.
- **Marco de 90 dias:** entram os 2.158 vendedores ainda ativos 90 dias depois da primeira venda, isto é, com alguma venda depois do dia 0. Todas as variáveis usam vendas, entregas e avaliações datadas até o marco, sem informação futura e sem viés de tempo imortal.
- **Divisão no tempo:**

  | Conjunto | Primeira venda | Vendedores | Abandonos |
  |---|---|---|---|
  | Treino | antes de 01/10/2017 | 1.176 | 619 |
  | Teste | a partir de 01/10/2017 | 982 | 265 |

## Resultados

- **Vida dos vendedores:** 19 % venderam num único dia. Com 90 dias, 15 % já tinham saído; com um ano, 50 % ainda vendiam; a vida mediana pelo Kaplan–Meier é de 361 dias.
- **Riscos proporcionais violados:** nos resíduos de Schoenfeld, recência, atraso e região têm correlação significativa com o tempo.
- **Recência como contagem regressiva:** a regra de 90 dias faz a recência no marco funcionar assim. Com o efeito da recência livre antes e depois de um corte (30, 60 ou 90 dias), a verossimilhança do treino escolhe 30 dias: razão de risco de 4,04 [2,72; 6,00] por desvio-padrão nos primeiros 30 dias e 0,98 [0,86; 1,11] depois.

**Discriminação no teste:**

| Ordenação | Concordância | AUC em 90 dias | AUC em 180 dias | Concordância (ativos nos últimos 30 dias, 623 vendedores) |
|---|---|---|---|---|
| Cox com recência dividida no tempo | 0,777 [0,749; 0,801] | 0,725 | 0,696 | 0,694 |
| Cox de riscos proporcionais | 0,717 | 0,694 | 0,666 | 0,625 |
| Só dias com venda | 0,711 | 0,704 | 0,677 | 0,712 |
| Só dias desde a última venda | 0,773 | 0,710 | 0,683 | 0,684 |
| Só número de pedidos | 0,703 | 0,700 | 0,673 | 0,709 |

- **Cox contra regras simples:** com estas variáveis, o modelo multivariado não supera regras de uma variável, nem entre os vendedores ainda ativos, que é o grupo que interessa para retenção.
- **Atividade:** cada desvio-padrão a mais de dias com venda (10 dias) dá razão de risco de 0,53 [0,40; 0,69]. Vender em mais categorias dá 0,85 [0,75; 0,97].
- **Experiência do cliente:** atraso, nota média e fração de notas baixas não têm efeito distinguível de zero com a atividade no modelo.

**Calibração em 180 dias** (risco observado no teste pelo Kaplan–Meier: 36,4 %):

| Previsão | Média prevista | Brier com pesos pela censura |
|---|---|---|
| Base do treino | 26,6 % | 0,2224 |
| Base recalibrada nas coortes de abril a setembro de 2017 (multiplicador 1,14) | 29,5 % | 0,2173 |
| Só a taxa do treino | 27,6 % | 0,2394 |

As coortes do teste abandonaram mais nos primeiros 180 dias que as do treino, por isso o modelo herda uma taxa antiga. Recalibrar só a base, com dados do treino, reduz o viés, mas não o elimina.

**Limites.**

- Abandonar a Olist não é fechar a empresa.
- Não há dado de contrato, comissão ou ação de retenção, então a página mede risco, não efeito.
- O acompanhamento do teste é de no máximo 8 meses.
