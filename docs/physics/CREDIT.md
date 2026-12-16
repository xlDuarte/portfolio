# Probabilidade de inadimplência, calibração e aprovação com custo assimétrico, com dados reais

Fase 9f do [plano científico](../PLANO-CIENTIFICO.md): projetos #040 e #032.

| Projeto | Dados | Página |
|---|---|---|
| #040 Inadimplência | 30.000 titulares de cartão em Taiwan, 2005 (UCI, CC BY 4.0), versionados em `data/credit-taiwan/` (960 kB) | [/cases/classification/040/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/040/) |
| #032 Aprovação de crédito | 1.000 créditos do Statlog German Credit (UCI, CC BY 4.0) e a documentação com a matriz de custos, versionados em `data/credit-german/` | [/cases/classification/032/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/032/) |

**Código:**

- [`credit/scoring.py`](../../credit/scoring.py): AUC e diferença de AUCs por DeLong, Brier com decomposição de Murphy, reta de calibração (inclinação e intercepto), teste de Spiegelhalter, erro de calibração, faixas de confiabilidade com Wilson.
- [`credit/decision.py`](../../credit/decision.py): matriz de custos, limiar de Bayes, correção da prevalência por pesos, teste t corrigido de Nadeau e Bengio.
- [`credit/data.py`](../../credit/data.py): leitura, variáveis e contagens de qualidade.

**Como gerar os dados do site:**

1. `python scripts/fetch_credit.py --verify`
2. `python scripts/build_credit_9f.py` (cerca de 3 min)

O resultado vai para `site/data/credit-9f.json`. **Testes:** `python -m unittest tests.test_credit_9f`.

## Procedência

O site da UCI não é alcançável deste ambiente.

**Taiwan.** Yeh e Lien (2009), UCI 350, doi:10.24432/C55S3H.

- **Cópia principal:** o .xls original no Hugging Face (`Heizsenberg/Default-of-Credit-Card-Clients-raw` @ `51b1cdf`), SHA-256 `30c6be3a…`.
- **Conferência:** outro autor, `xaitalk/credit-default-taiwan` @ `5b45fc5`, declara no cartão esse mesmo SHA-256 para o .xls baixado da UCI. Todos os valores do CSV dele coincidem com os do .xls; só a coluna ID falta. É uma conferência de integridade; a origem na UCI é declarada pelo segundo autor, não verificada aqui.
- **Arquivo versionado:** CSV comprimido. `PAY_0` foi renomeado para `PAY_1` e o alvo para `default`.

**German.** Hofmann (1994), UCI 144, doi:10.24432/C5NC77. `german.data` vem de `WinVector/zmPDSwR` @ `51bb16c` e de `awslabs/sagemaker-explaining-credit-decisions` @ `eab2ad9`, com o mesmo blob git `07a3ec1`. `german.doc` vem de `IBM/probzelus` @ `0e3bfb5` e de `bayesnet/bnt` @ `bebba5f`, com o mesmo blob `38b80dc`. A matriz de custos (aprovar um mau = 5, recusar um bom = 1) é lida desse arquivo.

**Problemas conhecidos (German).** Grömping (2019) publicou na UCI a versão corrigida South German Credit (522 e 573) e documentou três problemas:

- parte das tabelas de códigos de `german.doc` está errada;
- os maus pagadores foram fortemente sobreamostrados;
- os créditos são de 1973 a 1975.

Por isso a página não interpreta os atributos. O código combinado de sexo e estado civil e o indicador de trabalhador estrangeiro ficam fora do modelo: são protegidos e têm codificação errada.

## Qualidade (Taiwan)

| Item | Contagem |
|---|---|
| Inadimplentes | 6.636 (22,1 %) |
| Linhas repetidas, sem o ID | 35 |
| Escolaridade com código não documentado (0, 5, 6) | 345 |
| Estado civil com código 0 | 54 |
| Histórico de atraso com códigos −2 ou 0 (não documentados) | de 17.496 (setembro) a 21.493 (maio) por mês |
| Código 1 (um mês de atraso) | 3.688 em setembro; 28, 4, 2, 0 e 0 de agosto a abril |
| Clientes com alguma fatura negativa | 1.930 |

Os códigos não documentados entram como categorias próprias. A quase ausência do código 1 nos meses antigos indica mudança de registro: o modelo trata cada mês como uma variável separada.

## #040 — discriminação e calibração

Treino com 21.000 clientes e teste com 9.000, divisão estratificada com semente 40. Sexo e estado civil ficam fora dos modelos.

| Versão | AUC (IC 95 %) | Brier | Ganho sobre a taxa média | Inclinação | Prevista média |
|---|---|---|---|---|---|
| Logística | 0,786 [0,774; 0,798] | 0,1332 | 22,7 % | 1,05 | 22,2 % |
| Boosting (300 árvores, taxa 0,05) | 0,786 [0,774; 0,798] | 0,1328 | 22,9 % | 0,95 | 22,0 % |
| Logística, treino balanceado | 0,785 | 0,1825 | −5,9 % | 1,02 | 43,8 % |
| A mesma, com correção da prevalência | 0,785 | 0,1341 | 22,2 % | 1,02 | 22,3 % |
| Boosting sem regularização | 0,756 [0,743; 0,768] | 0,1724 | −0,1 % | 0,17 | 13,3 % |
| O mesmo, com isotônica por CV | 0,765 [0,752; 0,777] | 0,1387 | 19,5 % | 1,16 | 22,2 % |

- **Logística contra boosting:** diferença de AUC −0,0001 (IC de DeLong [−0,006; 0,006]). Os dois põem 52 % dos inadimplentes nos 20 % de maior risco.
- **Treino balanceado:** não muda a ordenação, mas dobra a probabilidade média prevista. Corrigir a chance pela razão das prevalências resolve.
- **Boosting sem regularização:** confiante demais. A isotônica conserta a calibração, mas a AUC continua 0,022 abaixo da logística (IC [−0,030; −0,013]).
- **Ganho sobre a taxa média:** 1 − Brier/(p̄(1 − p̄)).

**Auditoria por sexo** (atributo fora do modelo):

| Modelo | Grupo | Observada | Prevista | Intercepto (IC 95 %) |
|---|---|---|---|---|
| Sem sexo e estado civil | homens (3.535) | 24,6 % | 23,2 % | [0,01; 0,19] |
| Sem sexo e estado civil | mulheres (5.465) | 20,5 % | 21,5 % | [−0,15; −0,00] |
| Com sexo e estado civil | homens | 24,6 % | 23,8 % | [−0,03; 0,14] |
| Com sexo e estado civil | mulheres | 20,5 % | 21,1 % | [−0,12; 0,03] |

Sem o atributo, o modelo fica descalibrado por grupo; com ele, deixa de ficar. É o conflito entre não usar o atributo e ser calibrado por grupo. A escolha é regulatória. Por idade (até 29, 30 a 44, 45 ou mais), o modelo sem sexo fica calibrado nas três faixas.

## #032 — aprovação com custo

Regressão logística com padronização e regularização escolhida por CV interna pela log-verossimilhança (C mediano 0,03). Validação cruzada estratificada 20 × 5. AUC fora da amostra de 0,780 (desvio de 0,030 entre dobras). Calibração: inclinação 0,99 [0,83; 1,15].

| Regra | Custo por solicitante | Aprovação | Diferença para Bayes (IC 95 %, Nadeau–Bengio) |
|---|---|---|---|
| Aceitar se p < 0,5 | 0,975 | 81 % | +0,426 [0,324; 0,528] |
| Bayes: aceitar se p < 1/6 | 0,549 | 34 % | — |
| Limiar ajustado por CV interna | 0,558 | 37 % | +0,009 [−0,028; 0,046] |
| Aprovar todos | 1,500 | 100 % | +0,951 |
| Recusar todos | 0,700 | 0 % | +0,151 [0,088; 0,215] |

**Cenários de prevalência:** pesos π/0,3 para maus e (1 − π)/0,7 para bons. São hipóteses: a documentação não informa a taxa da carteira.

| Taxa de maus | Limiar corrigido | Custo com 1/6 | Custo corrigido | Aprovar todos |
|---|---|---|---|---|
| 5 % | 0,62 | 0,56 | 0,24 | 0,25 |
| 10 % | 0,44 | 0,55 | 0,38 | 0,50 |
| 20 % | 0,26 | 0,55 | 0,50 | 1,00 |

**Por idade, regra de Bayes:**

| Idade | Créditos | Aprovação | Taxa de maus | Maus entre os aprovados |
|---|---|---|---|---|
| Menos de 25 | 149 | 19 % | 41 % | 13 % |
| 25 ou mais | 851 | 37 % | 28 % | 9 % |

**Limites.** São só créditos concedidos, sem os pedidos recusados na época (inferência sobre rejeitados). A amostra é pequena, os dados são de 1973 a 1975 e a codificação documentada tem erros.
