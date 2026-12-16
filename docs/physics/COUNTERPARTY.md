# Risco de contraparte com contratos reais: rescisão por inadimplência

Fase 9p do [plano científico](../PLANO-CIENTIFICO.md): projeto #033.

**Página:** [/cases/classification/033/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/033/).

**Dados:** ações de contrato de cinco órgãos civis dos EUA no USAspending (domínio público), anos fiscais 2016–2025:

- Agricultura, Veteranos, Segurança Interna e Saúde vêm de `data/hf/usaspending-civilian.json` (40 parquets, 710 MB);
- Interior vem de `data/hf/usaspending-interior.json`, a mesma cópia do #089 e do #021.

As duas cópias estão fixadas no commit `9746821` do espelho `abigailhaddad/usaspending-bulk-awards`, e cada arquivo é conferido pelo SHA-256. Os arquivos são só baixados; o site publica agregados, sem nome de fornecedor.

**Código:** [`counterparty/default.py`](../../counterparty/default.py):

- montagem dos contratos novos, do evento e do histórico do fornecedor;
- variáveis do modelo;
- precisão média e captura no topo do escore.

**Como gerar os dados do site:** `scripts/build_counterparty_9p.py`, que leva cerca de 11 s.

**Testes:** `python -m unittest tests.test_counterparty_9p`.

## Procedência e conferência cruzada

- **Integridade:** os 40 arquivos novos batem com o SHA-256 do objeto LFS no commit fixado.
- **Conferência com outra cópia:** 115 transações do ano fiscal 2024 desses quatro órgãos, encontradas em 20 blocos de 100 linhas do espelho independente `zzsi/usaspending_2024_all_contracts`.
  - Todas existem na cópia fixada.
  - Coincidem nas 115: chave do contrato, data, fornecedor (UEI), código de produto, tipo de ação, número da modificação, número de propostas e tipo de preço. O tipo de ação é o campo que define a rescisão.
  - O valor difere em 3 modificações, nenhuma delas ação inicial: 2 no valor empenhado e 1 no valor com opções. É compatível com correções publicadas entre as duas cópias. O modelo usa só o valor da ação inicial.
- O outro espelho grava o código do órgão sem o zero à esquerda (`36` em vez de `036`).

## Medida

| Item | Definição |
|---|---|
| Exposição | Contrato novo: ação inicial (modificação 0) com valor com opções de US$ 25 mil ou mais |
| Evento | Ação de rescisão por inadimplência (código E, FAR 49.4) ou por justa causa (código X, FAR 12.403) em até 3 anos da assinatura |
| Histórico do fornecedor | Pelo UEI, nos 2 anos anteriores à assinatura e nos cinco órgãos: contratos de US$ 25 mil ou mais ganhos e contratos rescindidos por inadimplência (cada contrato conta uma vez, na data da primeira rescisão) |
| Treino | Contratos dos anos fiscais 2018–2020: 267.849, com 192 eventos |
| Teste fora do tempo | Contratos de 2021–2022: 175.191, com 119 eventos |

A janela fixa de 2 anos dá o mesmo sentido às variáveis em todos os anos. Os dados começam em outubro de 2015, por isso o treino começa em 2018. Contratos de 2023–2025 ainda não têm 3 anos de acompanhamento e ficam fora; 2025 tem só 16 eventos.

**Variáveis**, todas conhecidas na assinatura:

- log do valor;
- fornecedor novo (sem contrato nos 2 anos anteriores);
- rescisão anterior;
- pequena empresa;
- licitação reservada;
- concorrência: sem disputa, 1 proposta (referência), 2–5 ou 6+;
- item comercial;
- tipo de contrato: contrato, ordem de compra ou chamada de BPA, contra ordem sob contrato-quadro;
- produto contra serviço, e os grupos de serviço construção, reparo de imóveis, limpeza e utilidades, e serviços profissionais;
- órgão, contra o Interior.

**Variáveis fora do modelo:** o tipo de preço (307 dos 311 eventos são de preço fixo, o que separa os dados) e o log do número de contratos anteriores (separação com fornecedor novo).

## Resultados

**Base:** 443.040 contratos de 2018–2022 e 311 eventos, ou 7,0 por 10 mil [6,3; 7,8]. Por ano de assinatura a taxa fica entre 5,4 e 9,7 por 10 mil de 2016 a 2024. Não há tendência que mude a leitura.

**Taxas brutas, por 10 mil contratos:**

| Grupo | Taxa [IC 95 % de Wilson] |
|---|---|
| Fornecedor sem contrato nos 2 anos anteriores | 21,6 [17,5; 26,7] |
| Fornecedor com contratos nos 2 anos anteriores | 5,6 [4,9; 6,3] |
| Fornecedor com rescisão nos 2 anos anteriores | 28,8 [14,6; 56,7] |
| Pequena empresa | 9,9 [8,8; 11,1] |
| Outras empresas | 2,4 [1,7; 3,2] |
| Disputa com 6 ou mais propostas | 27,9 [23,1; 33,7] |
| Disputa com 1 proposta | 2,9 [2,1; 4,1] |
| Sem disputa | 1,8 [1,2; 2,8] |
| Limpeza, zeladoria e utilidades | 25,5 [18,4; 35,3] |

**Regressão logística (treino 2018–2020), razões de chances ajustadas:**

| Fator | RC [IC 95 %] |
|---|---|
| Valor ×10 | 1,82 [1,45; 2,29] |
| Fornecedor novo | 1,67 [1,19; 2,35] |
| Rescisão anterior | 3,40 [1,55; 7,48] |
| Pequena empresa | 1,71 [1,06; 2,76] |
| Sem disputa (contra 1 proposta) | 0,49 [0,26; 0,93] |
| 2 a 5 propostas | 2,06 [1,32; 3,22] |
| 6 ou mais propostas | 3,62 [2,25; 5,82] |
| Item comercial | 2,38 [1,52; 3,73] |
| Contrato (contra ordem sob contrato-quadro) | 3,18 [1,91; 5,29] |
| Ordem de compra | 3,91 [2,45; 6,24] |
| Chamada de BPA | 0,30 [0,09; 0,98] |
| Limpeza, zeladoria e utilidades | 3,26 [2,07; 5,16] |
| Reparo de imóveis | 1,87 [1,05; 3,33] |

O efeito da concorrência cresce com o número de propostas. Isso é coerente com a maldição do vencedor: em disputa cheia, quem ganha tende a ser quem subestimou o custo. Mas é associação, e outras explicações cabem, por exemplo mercados com muitos fornecedores pequenos e frágeis.

**Teste fora do tempo (contratos de 2021–2022):**

| Escore | AUC [IC 95 %] | Diferença para a logística (DeLong) | Precisão média | Captura 1 % / 5 % / 10 % |
|---|---|---|---|---|
| Regressão logística | 0,864 [0,833; 0,894] | — | 0,005 | 13 % / 37 % / 61 % |
| Árvores com gradiente | 0,855 [0,824; 0,886] | −0,008 [−0,022; +0,006] | 0,030 | 14 % / 34 % / 57 % |
| Regra: fornecedor novo | 0,696 [0,649; 0,744] | −0,167 [−0,216; −0,119] | 0,002 | 10 % / 18 % / 27 % |
| Regra: maior valor | 0,647 [0,598; 0,697] | −0,216 [−0,270; −0,163] | 0,001 | 0 % / 13 % / 24 % |

- **Calibração da logística:** intercepto −0,15 [−0,33; 0,03] e inclinação 0,97 [0,84; 1,09]. A média prevista é de 7,9 por 10 mil, contra 6,8 observados. O decil de cima prevê 46 e observa 41 por 10 mil.
- **Topo do escore:** os três decis de cima reúnem 107 dos 119 eventos.
- **As árvores** não ganham em AUC. A precisão média maior vem de poucos eventos postos no topo absoluto do ranking; com 119 eventos, isso não é evidência de modelo melhor.

## Leitura

- **O escore ordena bem, mas a chance absoluta é baixa.** Mesmo no 1 % de maior risco, a chance de rescisão em 3 anos é de 0,9 %, e no decil de cima, de 0,4 %. Recusar com base nele rejeitaria mais de 100 fornecedores bons para cada inadimplente.
- **O uso honesto é dosar o acompanhamento:** garantia de execução, fiscalização mais próxima, marcos de entrega e pagamento por etapa no topo do escore. O custo de um falso alarme aí é pequeno.

## Limites

- **O evento é o registrado.** Rescisões por conveniência negociadas para evitar a inadimplência, acordos e atrasos tolerados não aparecem. A taxa real de falha é maior que a medida.
- **O histórico cobre só cinco órgãos.** Um fornecedor "novo" aqui pode ter histórico em outros órgãos ou no setor privado.
- **Sem o sistema de desempenho.** O modelo não usa o CPARS (avaliações de desempenho), que não é público, nem a saúde financeira do fornecedor. Um analista de compras teria esses sinais.
- **Contratos de 2023–2025 ficam fora:** ainda não completaram 3 anos de acompanhamento.
- **As razões de chances são associações.** Não dizem que mudar a forma de contratar mudaria o risco.

## Referências

- FAR 49.4 (rescisão por inadimplência) e FAR 12.403 (rescisão por justa causa de itens comerciais).
- Thaler, R. (1988). The winner's curse. *Journal of Economic Perspectives* 2(1).
- DeLong, E., DeLong, D., Clarke-Pearson, D. (1988). Comparing the areas under two or more correlated ROC curves. *Biometrics* 44(3).
- Van Calster, B. et al. (2019). Calibration: the Achilles heel of predictive analytics. *BMC Medicine* 17.
