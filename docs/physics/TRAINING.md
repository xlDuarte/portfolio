# O treinamento funciona? O experimento NSW contra os métodos sem experimento

Fase 9s do [plano científico](../PLANO-CIENTIFICO.md): projeto #001.

**Página:** [/cases/001/](https://gabriel-automotive-industrial-lab.vercel.app/cases/001/).

**Dados:** National Supported Work Demonstration (MDRC, 1975–1979). O programa sorteou quem receberia um ano de trabalho apoiado com treinamento no emprego. Os arquivos ficam em [`data/lalonde/`](../../data/lalonde/manifest.json), versionados com SHA-256 (300 kB):

| Arquivo | Pessoas | Conteúdo |
|---|---|---|
| `nsw_dw` | 185 treinados, 260 controles sorteados | Subamostra de Dehejia e Wahba, com renda de 1974 |
| `nsw` | 297 treinados, 425 controles sorteados | Amostra original de LaLonde, sem renda de 1974 |
| `cps_controls` | 15.992 | CPS-1, comparação não experimental de LaLonde |
| `psid_controls` | 2.490 | PSID-1, comparação não experimental de LaLonde |

**Código:** [`training_effect/estimators.py`](../../training_effect/estimators.py).

**Como gerar os dados do site:** `scripts/build_training_9s.py`, que leva cerca de 2 min (os bootstraps).

**Testes:** `python -m unittest tests.test_training_9s`.

## Procedência e conferência

- **Origem:** os arquivos `.dta` do site de R. Dehejia (NBER), lidos pelo pacote `jjchern/lalonde` (CC0), fixado no commit `85e9e47`.
- **Conversão:** cada `.rda` foi lido com pyreadr, sem a coluna `data_id`, e gravado como CSV em gzip.
- **Conferência com outra cópia:** `NickCH-K/causaldata` @ `94e0c05` (MIT), que também vem dos arquivos do NBER. As 445 linhas do NSW-DW e as 15.992 da CPS-1 coincidem uma a uma depois de ordenadas, nas 10 colunas. Não há segunda cópia da PSID-1 nem da amostra de LaLonde.
- **Contagens e médias contra a literatura:**
  - 185/260, 297/425, 15.992 e 2.490 pessoas, como em Dehejia e Wahba (1999);
  - efeito experimental de US$ 1.794 na subamostra DW e de US$ 886 na amostra de LaLonde, os valores publicados.

## Estimadores

Todos medem o efeito sobre os treinados (ATT), na renda de 1978:

| Estimador | Definição |
|---|---|
| Diferença de médias | Treinados menos comparação |
| Regressão linear | Mínimos quadrados com o indicador de treinamento e os termos abaixo |
| Estratificação | 10 estratos pelos decis do escore dos treinados, média ponderada pelos treinados |
| Ponderação (IPW) | Comparação ponderada por e/(1−e), pesos normalizados |
| Pareamento | 1:1 pelo vizinho mais próximo no logit do escore, com reposição |
| Duplamente robusto (AIPW) | Regressão de renda nos controles mais a correção ponderada dos resíduos |

- **Escore:** logística com idade, idade², estudo, estudo², negro, hispânico, casado, sem diploma, renda de 1974 e de 1975, indicadores de renda zero e estudo × renda de 1974, como em Dehejia e Wahba.
- **Recorte:** mantém os controles com escore dentro da faixa dos treinados, e o modelo é reajustado.
- **Intervalos:** percentis de bootstrap com reamostragem separada de treinados e controles: 1.000 no experimento, 300 nos grupos de comparação, 200 nos testes.
- **Pareamento sem intervalo:** o bootstrap não é válido para o pareamento com reposição (Abadie e Imbens, 2008).

## Resultados

**Efeito de referência (sorteio):** US$ 1.794 [547; 3.137], com erro-padrão de Neyman de US$ 671.

**Equilíbrio:**
- **Contra a CPS:** a renda de 1975 dos treinados está 1,75 desvio-padrão abaixo. 73 % da CPS tem escore menor que o menor escore dos treinados.
- **Depois da ponderação:** o tamanho efetivo da comparação é de 95 pessoas na CPS e de 10 na PSID. Na PSID ponderada restam diferenças acima de 0,2 (casado, renda zero).

**Efeito estimado, em dólares:**

| Estimador | Experimento | CPS | CPS recortada | PSID | PSID recortada |
|---|---|---|---|---|---|
| Diferença de médias | 1.794 | −8.498 | −2.224 | −15.205 | −6.373 |
| Regressão linear | 1.546 | 1.397 | 1.330 | 179 | 897 |
| Estratificação | 1.766 | 1.136 | 1.712 | −1.370 | 1.134 |
| Ponderação | 1.790 | 1.613 | 1.626 | 2.818 | 2.410 |
| Pareamento | 2.220 | 1.580 | 1.762 | 2.508 | 909 |
| Duplamente robusto | 1.809 | 1.482 | 1.450 | 2.734 | 2.481 |

A CPS recortada fica com 4.307 controles e a PSID recortada com 1.092.

**Placebo** (renda de 1975 como resultado, só a de 1974 como histórico): o "efeito" verdadeiro é zero, salvo para quem já estava no programa em 1975.

| | Experimento | CPS recortada | PSID recortada |
|---|---|---|---|
| Ponderação | 289 [−167; 629] | −1.504 [−2.529; −500] | −1.502 [−4.112; −143] |
| Duplamente robusto | 219 [−282; 585] | −1.614 [−2.611; −550] | −1.879 [−4.208; −485] |

**Amostra de LaLonde, sem a renda de 1974:**

| | Experimento | CPS recortada | PSID recortada |
|---|---|---|---|
| Diferença de médias | 886 [−8; 1.953] | −6.515 | −7.036 |
| Ponderação | 834 | −626 [−1.806; 383] | −772 |
| Duplamente robusto | 853 | −613 [−1.758; 416] | −691 |

## Leitura

1. **A comparação ingênua não mede o treinamento.** Quem foi treinado era muito mais pobre que a população, e a diferença de médias erra o sinal por US$ 10 mil a US$ 17 mil.
2. **Ajustar pelo escore com dois anos de renda anterior chega perto do sorteio na CPS:** de US$ 1.450 a US$ 1.762. É o resultado de Dehejia e Wahba. Mesmo assim, os intervalos são largos, e na PSID os estimadores discordam entre si em até US$ 1.583.
3. **O mesmo desenho falha no placebo**, com cerca de −US$ 1.500 na renda de 1975. Há uma diferença entre os grupos que a renda passada não captura. Isso sugere que o acerto na renda de 1978 teve parte de sorte (Imbens, 2015).
4. **Sem a renda de 1974** (amostra de LaLonde), os mesmos estimadores dão o sinal errado, com intervalos que não alcançam o efeito do sorteio. É a crítica de Smith e Todd (2005).
5. **Para avaliar treinamento numa fábrica:** sortear a ordem de quem treina quando a capacidade é limitada. Sem sorteio, exigir histórico de desempenho anterior, sobreposição e um placebo antes de acreditar no efeito.

## Limites

- **Amostra pequena** (185 treinados) e intervalos largos.
- **Público e época específicos:** trabalhadores com histórico de desemprego nos EUA dos anos 1970. O efeito não se transfere; o método sim.
- **Renda em dólares da época,** conforme os arquivos originais.
- **Placebo com contaminação:** parte dos treinados entrou no programa em 1975, o que pode explicar os ~US$ 250 do placebo no próprio experimento.

## Referências

- LaLonde, R. (1986). Evaluating the econometric evaluations of training programs with experimental data. *American Economic Review* 76(4).
- Dehejia, R., Wahba, S. (1999). Causal effects in nonexperimental studies: reevaluating the evaluation of training programs. *JASA* 94(448).
- Smith, J., Todd, P. (2005). Does matching overcome LaLonde's critique of nonexperimental estimators? *Journal of Econometrics* 125.
- Abadie, A., Imbens, G. (2008). On the failure of the bootstrap for matching estimators. *Econometrica* 76(6).
- Imbens, G. (2015). Matching methods in practice: three examples. *Journal of Human Resources* 50(2).
