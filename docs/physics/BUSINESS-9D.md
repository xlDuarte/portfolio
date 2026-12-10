# Difusão de elétricos, testes de dígitos e amostragem de auditoria com dados reais

Fase 9d do [plano científico](../PLANO-CIENTIFICO.md): projetos #011, #038 e #085.

| Projeto | Dados | Página |
|---|---|---|
| #011 Frota e eletrificação | Participação dos elétricos nas vendas de carros novos, 2010–2023, IEA (CC BY 4.0), versionada em `data/iea-ev/` | [/cases/011/](https://gabriel-automotive-industrial-lab.vercel.app/cases/011/) |
| #038 Fraude em compras | 36.594 faturas reais da Online Retail II (UCI, CC BY 4.0), já versionadas em `data/online-retail/` | [/cases/classification/038/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/038/) |
| #085 Auditoria SOX | A mesma população de faturas, com erros simulados | [/cases/business/085/](https://gabriel-automotive-industrial-lab.vercel.app/cases/business/085/) |

**Código:**

- [`adoption/diffusion.py`](../../adoption/diffusion.py): logística, Bass, deriva no logit, bootstrap.
- [`adoption/audit.py`](../../adoption/audit.py): testes de Benford e de dois últimos dígitos, excesso de massa (Kleven), MUS com limite de Stringer, sorteio simples.

**Como gerar os dados do site:**

1. `python scripts/fetch_iea_ev.py --verify`
2. `python scripts/build_business_9d.py` (cerca de 3,5 min)

O resultado vai para `site/data/business-9d.json`. **Testes:** `python -m unittest tests.test_business_9d`.

## Procedência

**IEA.** Global EV Data Explorer, edição 2024, arquivo "IEA-EV-dataEV salesHistoricalCars.csv". O site da IEA não é alcançável deste ambiente.

- **Espelho:** `poncest/MakeoverMonday` @ `16f29e5`, com blob git `47b54e7…`. O mesmo blob está em outro repositório do mesmo dono, o que confere integridade, mas não independência.
- **Conferência com a edição 2023:** a comparação usa outra fonte, `Kyouma45/Eletronic-Vehicle-Market-Segmentation` @ `3c3d5b4`. Dos 431 valores de participação em comum, 37 % são idênticos e 93 % diferem menos de 15 %, o tamanho das revisões da IEA, com valores arredondados a 2 algarismos.

**Faturas.** Mesmas da fase 9a: faturas de clientes identificados, sem cancelamentos, frete e taxas.

## #011 — difusão

Desenho: 24 mercados com participação de pelo menos 10 % em algum ano e pelo menos 10 anos de dados; origens de 2016 a 2020; 354 previsões por modelo e horizonte. Erro absoluto médio em pontos percentuais da participação:

| Modelo | 1 ano | 2 anos | 3 anos |
|---|---|---|---|
| Logística, teto de 100 % | 4,4 | 6,7 | 9,8 |
| Logística, teto livre | 4,0 | 7,8 | 12,5 |
| Bass, teto livre | 3,9 | 7,5 | 12,0 |
| Último valor | 4,0 | 8,6 | 14,0 |
| Deriva no logit | 2,3 | 6,1 | 10,4 |

- **Diferença contra a logística de teto 100 % a 3 anos** (IC 95 % por bootstrap de mercados):

  | Comparação | Diferença | IC 95 % |
  |---|---|---|
  | Último valor | +4,2 | [0,7; 7,7] |
  | Deriva no logit | +0,6 | [−2,4; 3,1] |
  | Logística de teto livre | +2,7 | [−0,3; 5,7] |
  | Bass | +2,3 | [−0,7; 5,0] |

- **O teto não é identificável antes da inflexão.** Na Noruega, o teto livre estimado com dados até cada ano acompanha o último valor observado: 31 % com dados até 2016, 56 % até 2019, 93 % até 2023. O intervalo de 80 % só alcança 93 % a partir de 2020. Nos 24 mercados, o teto livre ajustado até 2023 fica, na mediana, 1,57 vez a última participação.
- **A curva ignora freadas recentes.** A Europa ficou perto de 20 % de 2021 a 2023, mas a logística ajustada passa por 30 % em 2023.
- **Projeção para 2030** (logística de teto 100 %, faixa de 80 % por bootstrap dos resíduos):

  | Mercado | Projeção | Faixa de 80 % |
  |---|---|---|
  | Mundo | 90 % | 68 % a 100 % |
  | EUA | 63 % | 35 % a 100 % |
  | Brasil (3,0 % em 2023) | 73 % | 38 % a 100 % |

## #038 — dígitos e excesso de massa

- **O livro não segue Benford.** O MAD do primeiro dígito é 0,0215, não conformidade. Faturas que começam com 3 são 21,3 %, contra 12,5 % esperados. Os pares 30, 31 e 32 são os maiores desvios (z = 48, 29 e 15). O total termina em 00 em 1,43 % dos casos, contra 1 % esperado.
- **A causa é um degrau em £ 300.** Entre £ 290 e £ 340, há 1.944 faturas de clientes do Reino Unido a mais que o contrafactual, 81 % acima dele. Nos outros países, o excesso é zero (−13). Nos 27 limiares de placebo, de £ 150 a £ 1.500, o excesso fica abaixo de 12 %. Sem a janela, o MAD cai para 0,012 (conformidade marginal). O padrão é o de um benefício a partir de £ 300 só para o Reino Unido, como frete grátis; é uma hipótese, porque a política comercial não está na base.
- **Poder de detecção** de faturas falsas de £ 950 a £ 999 somadas ao livro real:
  - O teste de excesso abaixo do limite detecta 100 faturas (0,27 %) em 100 % das repetições, com critério no percentil 95 dos placebos.
  - Benford nos pares 95 a 99 precisa de 400 (1,1 %).

## #085 — MUS

- **População:** 36.594 faturas, £ 17,1 mi. O 1 % maior das faturas soma 17 % do valor.
- **Desenho com tolerável de 2 % e 95 % de confiança:** n = 150, sem erro esperado. Com erro esperado de 0,5 %, n = 250.
- **Rejeição do saldo em 500 auditorias simuladas** (MUS / sorteio simples, n = 150):

| Erro real | Concentrado (faturas > £ 2.000 fictícias) | Espalhado (20 % de superfaturamento) |
|---|---|---|
| 0,5 % | 58 % / 7 % | 98 % / 9 % |
| 1 % | 82 % / 15 % | 100 % / 26 % |
| 2 % | 97 % / 27 % | 100 % / 73 % |
| 3 % | 99,4 % / 35 % | 100 % / 98 % |

- **Aceitação indevida com 3 % concentrado:** 0,6 % no MUS e 65 % no sorteio simples.
- **Com erro esperado de 0,5 % (n = 250):** a rejeição indevida com 0,5 % espalhado cai de 98 % para 41 %, e a aceitação indevida com 3 % concentrado fica em 0,2 %.

## Limites

- **#011:** é participação nas vendas, não frota, e o modelo não tem preço nem política.
- **#038:** um só livro de vendas, sem fornecedores; as faturas falsas são simuladas.
- **#085:** só superestimação, sem estratificação; os erros são simulados.
