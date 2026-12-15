# Análise de gastos com contratos federais reais: concentração, concorrência, limite de compra e fim de ano

Fase 9l do [plano científico](../PLANO-CIENTIFICO.md): projeto #089.

**Página:** [/cases/business/089/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/089/).

**Dados:** transações de contratos primários do USAspending.gov (Award Data Archive), agência 014, o Departamento do Interior dos EUA, anos fiscais 2016–2025. É obra do governo dos EUA, em domínio público.

- **Espelho:** `abigailhaddad/usaspending-bulk-awards` no Hugging Face, fixado no commit `97468213c3c38305918c82b1cf74ec95f01fa138` pelo manifesto `data/hf/usaspending-interior.json`. São 11 arquivos, 119 MB, cada um conferido pelo SHA-256 do objeto LFS.
- **Conferência cruzada:** 1.000 transações de 2024 em 10 blocos espalhados, obtidas de um espelho independente (`zzsi/usaspending_2024_all_contracts`, outra pessoa e outro processo de conversão). Chave da transação, valor empenhado, data, fornecedor (UEI) e código de produto ou serviço coincidem em todas. Competição e número de propostas também coincidem; as únicas diferenças são de formato (`1.0` contra `1`, vazio contra vazio).

**Código:** [`spend/analytics.py`](../../spend/analytics.py) reúne:

- preparo das transações;
- Gini, HHI e concentração;
- estimador de amontoamento com intervalo por reamostragem;
- semanas até o fim do ano fiscal;
- medida de Liebman e Mahoney.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch usaspending-interior`
2. `python scripts/build_spend_9l.py` (cerca de 10 s)

**Testes:** `python -m unittest tests.test_spend_9l`.

## Base

| Item | Valor |
|---|---|
| Transações | 547.131 |
| Registros de veículo de contratação (IDV), retirados | 29.146 |
| Ações de contrato usadas | 517.985 |
| Contratos novos (modificação 0, valor positivo) | 207.018 |
| Empenho líquido | US$ 55,3 bilhões |
| Contratado pelo Interior com dinheiro de outros órgãos | 25 % do valor |

O Interior compra também para outros órgãos, sobretudo Saúde e Defesa, pelo seu centro de serviços compartilhados. As medidas principais usam tudo o que o Interior contratou. O amontoamento em US$ 250 mil e a medida de fim de ano são repetidos só com dinheiro do próprio Interior.

## Concentração

**Fornecedor:** a matriz informada (UEI), ou o próprio UEI na falta dela. Uma empresa com mais de uma matriz registrada conta como duas.

**Categoria:** o primeiro caractere do código de produto ou serviço. Letra é um grupo de serviços; número é produto.

**Medidas por ano fiscal:**

- parcela dos dez maiores;
- número e parcela de fornecedores que somam 80 % do gasto;
- Gini do empenho líquido positivo por fornecedor;
- HHI (0 a 10.000).

**Resultado:**

- Em 2025, 496 de 8.137 fornecedores (6,1 %) somam 80 % do gasto. O Gini fica entre 0,88 e 0,91 nos dez anos.
- Os dez maiores ficam com 12 % a 22 % do gasto, e o HHI do órgão inteiro fica abaixo de 100.
- Dentro das categorias o quadro muda. Serviços sociais tem 17 fornecedores e HHI de 4.820; educação e treinamento, HHI de 934. Construção, TI e serviços profissionais ficam abaixo de 250.

## Concorrência

**Classes de competição** (campo `extent_competed`):

- disputado: A, D, F e CDO;
- sem concorrência: B, C, G e NDO.

A proposta única é medida entre os contratos novos disputados com o número de propostas informado.

**Resultado:**

- A proposta única fica entre 30 % e 36 % por ano. Em valor, caiu de 31 % em 2016 para 20 % em 2025.
- Arquitetura e engenharia tem 72 % de proposta única e mediana de 1 proposta. É o esperado pela seleção por qualificação da Lei Brooks (FAR 36.6), em que o preço é negociado com a empresa mais bem classificada. Comparar categorias sem a regra de cada uma engana.
- Contratos sem concorrência ficam entre 17 % e 21 % por número de 2016 a 2024 e sobem para 32 % em 2025. A base não traz o motivo.

## Limite de compra simplificada

**Regra:** o limite de compra simplificada (SAT) era de US$ 150 mil e passou a US$ 250 mil pela seção 805 da NDAA FY2018 (Pub. L. 115-91, de 12/12/2017).

- A carta CAAC 2018-02, de 16/2/2018, permitiu aos órgãos adotar o novo valor por desvio de classe.
- A FAR só foi alterada em 2020.

**Períodos:**

- **Antes:** out/2015 a mai/2018.
- **Depois:** anos fiscais 2019–2025.
- jun–set/2018 fica de fora como transição.

**Estimador** (Chetty et al., 2011; Kleven, 2016):

- **Valor:** o empenho da modificação 0 de cada contrato novo, em faixas de US$ 2.500 fechadas à direita. Um contrato de exatamente US$ 250 mil fica abaixo, como a regra permite.
- **Ajuste:** um polinômio de grau 5 nas faixas a até US$ 100 mil do limite, fora da janela de ±US$ 15 mil. O ajuste inclui indicadores de faixas que terminam em múltiplos de 100, 50, 25 e 10 mil, para separar o amontoamento em valores redondos do efeito do limite.
- **Medidas:**
  - B é o excesso observado sobre o ajustado nas seis faixas abaixo;
  - M é a falta nas seis faixas acima;
  - b = B dividido pela contagem ajustada média por faixa, em faixas.
- **Intervalos:** 300 reamostragens de contratos.
- **Placebo:** dez valores redondos sem limite nenhum, de US$ 125 mil a US$ 400 mil.

**Resultado** (IC 95 %):

| Período e valor | Contratos na faixa | B | Excesso sobre o esperado | b |
|---|---|---|---|---|
| Antes, 150 mil (em vigor) | 11.368 | 187 [112; 260] | 32 % [18; 47] | 1,94 [1,11; 2,84] |
| Antes, 250 mil | 3.300 | 45 [6; 83] | 21 % [3; 42] | 1,28 [0,16; 2,52] |
| Depois, 150 mil | 34.164 | 116 [−10; 226] | 6 % [−0,5; 12] | 0,35 [−0,03; 0,69] |
| Depois, 250 mil (em vigor) | 12.552 | 384 [300; 472] | 45 % [34; 58] | 2,71 [2,05; 3,48] |
| Depois, 250 mil, só dinheiro do Interior | 12.051 | 390 [300; 467] | 49 % [36; 61] | 2,95 [2,18; 3,69] |

**Placebo:** b vai de −1,19 a 1,23 depois da mudança. A parcela de contratos logo abaixo de cada valor (até US$ 10 mil) mostra a troca ano a ano. Em 250 mil, ela sobe de 51–61 % para 63–69 %. Em 150 mil, cai de 63–67 % para 53–59 %.

**Logo abaixo e logo acima de US$ 250 mil** (2019–2023):

| Medida | US$ 240–250 mil | US$ 250–260 mil |
|---|---|---|
| Procedimento simplificado | 29 % | 22 % |
| Proposta única | 39 % | 36 % (diferença sem segurança) |
| Cresceram mais de 10 % depois | 19 % | 21 % (diferença sem segurança) |

**Leitura:** os valores reagem ao limite. Os dados não mostram que os contratos de baixo sejam inflados depois por aditivos. O estimador não diz se houve divisão de compras, ajuste de preço ou irregularidade.

**Sensibilidade:** com outras combinações de indicadores de valor redondo (só 25 e 10 mil; 50, 25 e 10 mil) e faixas de US$ 2.500 ou US$ 5.000, B em 250 mil depois da mudança fica entre 250 e 360. Na especificação da tabela, os placebos vão de −530 a +150; o extremo negativo é em 125 mil, onde a densidade cai rápido e o polinômio ajusta pior.

## Fim do ano fiscal

**Medida de Liebman e Mahoney (2017):** gasto por dia nos 7 últimos dias do ano fiscal (24 a 30 de setembro) dividido pelo gasto por dia no resto do ano. Em 14,6 milhões de contratos federais de 2004 a 2009, eles mediram 4,9 vezes, ou 8,7 % do ano na última semana.

**Semanas:** contadas a partir de 30 de setembro, 0 = últimos 7 dias. Os 1 ou 2 dias que sobram no início do ano entram na semana 51.

**Resultado:**

- No Interior, a medida sobe de 0,32 em 2016 para 2,92 em 2025. Só com dinheiro do Interior, vai de 0,44 a 2,92.
- Em todos os dez anos, a semana de maior empenho é a penúltima, de 17 a 23 de setembro, com 9 % a 14 % do ano. Setembro leva de 21 % a 33 %.
- Contratos novos assinados nos 30 últimos dias, contra o resto do ano:

| Medida | Últimos 30 dias | Resto do ano |
|---|---|---|
| Sem concorrência | 16,9 % | 20,2 % |
| Proposta única | 34,1 % | 34,1 % |
| Valor mediano | US$ 38 mil | US$ 22 mil |

**Limite:** a qualidade dos projetos, que Liebman e Mahoney mediram em notas de TI, não está nesta base.

## Limites

- **Tudo é observacional.** A página descreve como o gasto se distribui e reage a regras. Ela não mede economia nem desperdício.
- **Valores em dólares correntes,** sem correção por inflação.
- **Cobertura do espelho:** os anos antigos vêm do último processamento completo do espelho. O USAspending corrige registros com o tempo, e uma nova versão pode mudar números na última casa.
