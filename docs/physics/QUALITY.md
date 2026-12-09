# Controle estatístico com uma sequência real de produção

Fase 9b do [plano científico](../PLANO-CIENTIFICO.md): projetos #015 e #092. Os dois usam o resultado de teste (passa ou falha) e o horário de 1.567 entidades de uma linha de semicondutores: SECOM, UCI nº 179, CC BY 4.0, de 19/07 a 17/10/2008.

| Projeto | Pergunta | Página |
|---|---|---|
| #015 Qualidade de lotes | A carta p binomial descreve a variação real, ou as falhas vêm agrupadas? | [/cases/015/](https://gabriel-automotive-industrial-lab.vercel.app/cases/015/) |
| #092 Detecção sequencial | Quantas peças até um alarme falso e até detectar uma mudança real, e quando a taxa da linha mudou? | [/cases/advanced/092/](https://gabriel-automotive-industrial-lab.vercel.app/cases/advanced/092/) |

**Código:** [`quality/spc.py`](../../quality/spc.py) tem as cartas p e p′, a beta-binomial, o teste de sequências, os CUSUM e o EWMA de Bernoulli, a calibração por simulação e a segmentação ótima.

**Como gerar os dados do site:**

1. `python scripts/fetch_secom.py --verify`
2. `python scripts/build_quality_9b.py` (alguns segundos)

O resultado vai para `site/data/quality-9b.json`. **Testes:** `python -m unittest tests.test_quality_9b`.

## Procedência

- **Fonte:** McCann e Johnston (2008), DOI 10.24432/C54305, CC BY 4.0.
- **Espelho:** `markditsworth/Semiconductor-Fault-Detection` @ `3fa34dc`. O arquivo de rótulos tem o blob git `f0e8ffb…`, idêntico no espelho independente `makinarocks/awesome-industrial-machine-datasets` @ `09983d5`.
- **Versionado:** só o arquivo de rótulos (40 kB). As 590 variáveis de sensores não são usadas.
- **Contagens:** 1.567 entidades e 104 falhas, iguais às da ficha da UCI. Os horários estão em ordem.

A base de condição de sistemas hidráulicos (UCI nº 447) também foi avaliada para o #092. Lá, a mudança de condição do componente desloca a média em dezenas de desvios, e qualquer detector a acharia no primeiro ciclo, o que não serve para comparar detectores. Ela tem também um único espelho dos arquivos de sensores.

## #015 — dispersão e cartas

| | Período inteiro | A partir de 21/08/2008 |
|---|---|---|
| Taxa de falha | 6,6 % | 4,4 % |
| ρ da beta-binomial (correlação no dia) | 0,058; p = 2×10⁻⁶ | 0,024; p = 0,007 |
| σ dos escores z (Laney) | 1,19 | 1,07 |
| Dias acima do limite: carta p / p′ | 5 / 4 | 1 / 1 |

- **As falhas vêm agrupadas:** 173 sequências de aprovação e reprovação, contra 195 esperadas (z = −4,5).
- **A cauda dobra.** Num dia de 15 entidades, a chance de 3 ou mais falhas é de 7,3 % pela binomial e 13,8 % pela beta-binomial.
- **Taxa por mês:** 22 % em julho, 9 % em agosto, 3 % em setembro e 6 % em outubro.
- **Capacidade (Cp e Cpk) não é calculada:** a base não traz limites de especificação.

## #092 — run lengths e mudança de patamar

Run lengths em entidades, média de 2.000 simulações, com taxa de referência p₀ = 6,64 % e ARL₀ calibrado para 500. Os intervalos são de ±1,96 erro padrão.

| Detector | p₀ | 1,5 p₀ | 2 p₀ | 3 p₀ | ARL₀ com ρ = 0,058 |
|---|---|---|---|---|---|
| CUSUM de Bernoulli (h = 2,43) | 505 ± 21 | 136 ± 5 | 65 ± 2 | 30 ± 1 | 237 |
| EWMA de Bernoulli (λ = 0,05) | 507 ± 22 | 134 ± 5 | 62 ± 2 | 27 ± 1 | 243 |
| Carta p diária, 3σ | 1.753 ± 76 | 478 ± 21 | 181 ± 7 | 59 ± 2 | 393 |
| Carta p diária, 2,18σ (calibrada) | 513 ± 22 | 175 ± 7 | 86 ± 3 | 39 ± 1 | 216 |

**Segmentação ótima (penalidade BIC).** Uma única mudança, em 21/08/2008 às 18h39 (entidade 374): de 14,2 % para 4,3 %. Num teste simulado com mudança parecida, o erro de localização ficou em dezenas de entidades.

**Monitoramento prospectivo.**

- **Fase I:** referência de 14,7 % nas 300 primeiras entidades, até 19/08.
- **Queda detectada:** o CUSUM para queda alarma em 22/08 às 15h39, 48 entidades depois da mudança estimada.
- **Nova referência:** 4,0 %, estimada nas 300 entidades seguintes.
- **Alta detectada:** o CUSUM para alta alarma em 19/09, 02/10, 05/10 e duas vezes em 06/10, quando a taxa de outubro sobe.

## Limites

- É uma só linha, por três meses, sem informação de lote, máquina ou produto: a correlação diária pode refletir qualquer um desses fatores.
- Os run lengths supõem taxa constante dentro de cada cenário. A simulação com dispersão usa dias de cerca de 18 entidades.
