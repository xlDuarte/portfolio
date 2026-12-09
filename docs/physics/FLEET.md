# Valor residual de frota: depreciação de elétricos e perda de bateria com dados reais

Fase 9e do [plano científico](../PLANO-CIENTIFICO.md): projeto #022.

| Parte | Dados | Página |
|---|---|---|
| Depreciação | 1.614.161 anúncios do Cars.com coletados em 17/10/2026 (Hugging Face, `KTHESAT/usa-used-car-market-cars-com`), só baixados, não redistribuídos | [/cases/022/](https://gabriel-automotive-industrial-lab.vercel.app/cases/022/) |
| Bateria | NASA Randomized Battery Usage, 8 células (CC BY 4.0); tabela derivada versionada em `data/nasa-rw/` | mesma página |

**Código:**

- [`fleet/depreciation.py`](../../fleet/depreciation.py): filtros, regressão log-linear por modelo com efeito de versão e erros HC1, perfil ajustado por idade, comparação entre grupos por Welch e permutação exata.
- [`fleet/battery.py`](../../fleet/battery.py): normalização por célula, taxa de perda na janela comum, carga até 80 %, permutação exata e leitura de Arrhenius com bootstrap de células.

**Como gerar os dados do site:**

1. `python scripts/fetch_hf.py fetch usa-used-cars` (139 MB, cache em `data/external/`)
2. `python scripts/fetch_nasa_rw.py --verify` (sem `--verify`, baixa os ZIPs de 150 MB e refaz a tabela)
3. `python scripts/build_fleet_9e.py` (alguns segundos)

O resultado vai para `site/data/fleet-9e.json`. **Testes:** `python -m unittest tests.test_fleet_9e`.

## Procedência

**Anúncios.** Publicados pela AutoMarketAPI (KTHESAT STUDIO), espelho fixado em `fc92bc41…`; o arquivo parquet confere com o objeto LFS do Hub. A licença declarada é CC BY 4.0, mas o conteúdo é uma coleta de anúncios de terceiros, então o arquivo não é redistribuído: o manifesto `data/hf/usa-used-cars.json` marca `redistribute: false` e o site publica só coeficientes, médias e contagens. Não há segunda fonte independente para conferir os preços; a contagem (1.614.161 linhas) é coerente com o nome do arquivo (`…_1_6m.parquet`).

**Bateria.** Bole, Kulkarni e Daigle (PHM Society, 2014), registro do Zenodo 10.5281/zenodo.15277374, CC BY 4.0. Espelho `bsebench-org/nasa-randomized-battery-usage-2014-raw` @ `54aeec85…`. Os dois ZIPs usados (conjuntos 4 e 5, "RW Skewed High") conferem com o SHA-256 do objeto LFS do Hub e com o MD5 do Zenodo citado no manifesto do espelho. O espelho é cópia do Zenodo, então a conferência é de integridade, não de origem.

## Qualidade dos dados

| Etapa | Linhas |
|---|---|
| Anúncios | 1.614.161 |
| Usados | 854.248 |
| Dos 14 modelos, com o combustível do segmento | 64.181 |
| Um por chassi (VIN) | 63.698 |
| Fora de US$ 2 mil a US$ 150 mil | −384 |
| Fora de 100 a 250 mil milhas | −536 |
| Ano de modelo antes de 2016 ou depois de 2026 | −10.022 |
| Mantidos | 52.756 (41.012 com até 5 anos) |

- A Hyundai aparece em maiúsculas (`TUCSON`, `IONIQ 5`); a comparação de nomes ignora maiúsculas.
- O Chevrolet Bolt tem só 22 usados e ficou de fora.
- Só 7 % dos usados trazem o preço de tabela, e alguns valores são impossíveis (US$ 2,5 milhões num carro de US$ 18 mil). Por isso não há medida de perda desde o zero quilômetro.
- Bateria: 164 descargas de referência, 3 abortadas (capacidade abaixo de 0,5 Ah, poucos segundos) e marcadas como faltantes. Algumas leituras de temperatura são falhas do sensor (−284 °C) e são descartadas fora de −40 °C a 100 °C.

## Parte A — depreciação

Modelo por carro: log(preço) com efeito de versão (versões com pelo menos 30 anúncios), idade e milhas/10 mil, por mínimos quadrados com erros HC1. O número principal é a perda anual com 12 mil milhas por ano, a combinação dos dois coeficientes, porque idade e quilometragem têm correlação de 0,5 a 0,8.

**Janela principal: até 5 anos** (86 % dos anúncios de elétricos):

| Modelo | Tipo | Anúncios | Perda anual (IC 95 %) |
|---|---|---|---|
| Volkswagen ID.4 | elétrico | 1.279 | 12,9 % [12,3; 13,4] |
| Tesla Model 3 | elétrico | 2.560 | 11,4 % [11,1; 11,7] |
| Volkswagen Tiguan | combustão | 4.923 | 11,3 % [11,1; 11,4] |
| Tesla Model Y | elétrico | 3.206 | 11,0 % [10,7; 11,2] |
| Ford Mustang Mach-E | elétrico | 810 | 10,8 % [10,4; 11,3] |
| Hyundai Tucson | combustão | 4.542 | 8,8 % [8,5; 9,0] |
| Hyundai IONIQ 5 | elétrico | 1.260 | 8,3 % [7,4; 9,2] |
| Toyota Camry | combustão | 3.281 | 7,5 % [7,2; 7,7] |
| Toyota RAV4 | combustão | 3.520 | 7,3 % [7,2; 7,5] |
| Toyota Corolla | combustão | 3.310 | 6,6 % [6,4; 6,9] |
| Ford Escape | combustão | 2.424 | 6,4 % [5,8; 6,9] |
| Honda CR-V | combustão | 4.379 | 5,9 % [5,7; 6,1] |
| Honda Accord | combustão | 2.143 | 5,4 % [5,0; 5,8] |
| Honda Civic | combustão | 3.375 | 4,7 % [4,4; 5,0] |

Os intervalos por modelo são estreitos porque só refletem a variação entre anúncios. Não incluem a correlação entre anúncios da mesma loja nem a incerteza da forma do modelo. Por isso a comparação entre grupos trata cada modelo como uma observação.

- **Elétricos contra combustão (média por modelo):** 10,9 % contra 7,1 % ao ano, diferença de +3,8 p.p. (IC 95 % de Welch [1,5; 6,0]; permutação exata sobre as 2.002 divisões, p = 0,006).
- **Só SUVs compactos:** +2,8 p.p. [−0,4; 6,0], p = 0,10.
- **Mesma marca:**

  | Par | Diferença | IC 95 % |
  |---|---|---|
  | IONIQ 5 − Tucson | −0,5 | [−1,4; 0,4] |
  | ID.4 − Tiguan | +1,6 | [1,0; 2,2] |
  | Mach-E − Escape | +4,5 | [3,8; 5,1] |
  | Média | +1,9 | |

- **Composição de marca:** os cinco Toyota e Honda perdem 6,2 % ao ano; as outras marcas a combustão, 8,8 %. A penalidade dos elétricos medida contra a média do grupo a combustão está inflada por essa composição.

**Sensibilidade, todos os anos desde 2016:** elétricos 10,5 %, combustão 9,1 %, diferença +1,4 [−0,7; 3,5], p = 0,17; média dos pares −0,6. Os elétricos quase não mudam (há poucos antigos); a perda anual da combustão sobe quando entram carros de 6 a 10 anos. A resposta depende do horizonte. Para uma frota que troca em 3 a 5 anos, vale a janela principal.

**Limites.** Um dia de anúncios mostra a escada de preços entre anos de modelo, não a trajetória de um carro: mistura depreciação com mudanças de preço do carro novo (como os cortes dos elétricos em 2023) e com trocas de geração. São preços pedidos por concessionárias, não preços de venda nem de leilão.

## Parte B — bateria

Capacidade normalizada pela primeira medida de cada célula; taxa de perda = inclinação de 1 − C/C0 contra a carga acumulada, pela origem, de 0 a 400 Ah (todas as células chegam a 395 Ah).

| Grupo | Temperatura da célula nas descargas (mediana) | Perda por 100 Ah | Ah por dia | Perda em 30 dias |
|---|---|---|---|---|
| Estufa a 40 °C (RW25–RW28) | 47,4 °C | 4,23 p.p. | 5,2 | 8,4 % |
| Ambiente (RW17–RW20) | 23,6 °C | 4,14 p.p. | 3,8 | 9,1 % |

- **Diferença por 100 Ah:** +0,09 p.p.; permutação exata sobre as 70 divisões, p = 0,74.
- **Razão de taxas:** 1,02, IC 95 % por bootstrap de células [0,91; 1,15]. Energia de ativação aparente: 0,7 kJ/mol [−3,0; 4,8].
- **Regra de dobrar a cada 10 °C:** preveria 5,2 vezes mais perda; nenhuma das 20 mil reamostragens chega a isso.
- **Fim de vida:** as células de temperatura ambiente chegaram a 80 % depois de 442 a 511 Ah, cerca de 220 ciclos completos equivalentes. Perto de 80 % a perda acelera. Só uma célula quente passou de 80 % (RW25, 460 Ah); as outras não foram cicladas além de 570 Ah, então não se sabe se a aceleração chega antes nelas.
- **Viés de medida:** as células quentes são medidas a cerca de 41 °C e as frias a cerca de 23 °C. A medida mais fria tende a penalizar mais a célula desgastada, o que puxa a perda das frias para cima e pode esconder uma aceleração pequena nas quentes. Não explica uma diferença de 5 vezes.
- **Leitura (hipótese, não testada aqui):** a regra de 10 °C vem do envelhecimento parado; em descargas pesadas e completas, o desgaste ligado à carga que passa pela célula pode dominar.

**Limites.** Duas temperaturas e quatro células por grupo. Ciclo completo de 4,2 V a 3,2 V com correntes altas: muito mais agressivo que o uso de uma bateria de veículo, que trabalha em faixa parcial, com gerenciamento térmico, e também envelhece parada. Não há dado de saúde da bateria por veículo que ligue a Parte B aos preços da Parte A.
