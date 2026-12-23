# Auditoria de um catálogo de tags contra a telemetria: HAI 21.03

Fase 9t do [plano científico](../PLANO-CIENTIFICO.md): projeto #003.

**Página:** [/cases/003/](https://gabriel-automotive-industrial-lab.vercel.app/cases/003/).

**Dados:**
- **Dicionário:** a tabela "HAI data points" do relatório técnico do HAI (pp. 12–15), com 87 tags. Cada tag tem nome, faixa, unidade, descrição, versões e às vezes o nome antigo.
- **Telemetria:** os 8 arquivos do HAI 21.03, com 256 h normais e 112 h com 50 ataques.
- **Origem:** os dois vêm do repositório oficial `icsdataset/hai` @ `2a814ce` (CC BY-SA 4.0), pelo manifesto [`data/hai/manifest.json`](../../data/hai/manifest.json), que agora inclui o PDF.
- **Dicionário extraído:** fica versionado em [`data/hai/tags.json`](../../data/hai/tags.json).
- **Pontos-alvo dos ataques:** em [`data/hai/attacks.json`](../../data/hai/attacks.json).

**Código:**
- [`tagaudit/dictionary.py`](../../tagaudit/dictionary.py): leitura da tabela;
- [`tagaudit/catalog.py`](../../tagaudit/catalog.py): os testes.

**Como gerar os dados do site:** `scripts/build_tagaudit_9t.py`, que leva cerca de 10 s. Com `pdftotext` instalado, o script refaz também o `tags.json`.

**Testes:** `python -m unittest tests.test_tagaudit_9t`.

## Leitura do dicionário

- **Extração:** `pdftotext -layout`. Cada marca √ é atribuída à versão pela posição horizontal em relação ao cabeçalho da mesma página. As colunas são 20.07, 21.03 e 22.04/23.05, que compartilham uma coluna.
- **Nomes antigos:** os que aparecem entre parênteses ficam em `legacy_name`.
- **Correção à mão:** as linhas 56 e 57, que se cruzam no layout, conforme a página renderizada.
- **Conferência:** as contagens por versão (59, 78 e 86) batem com a linha de total do relatório.

## Achados

| Tema | Achado |
|---|---|
| Contagem | O README e o relatório dizem 78 pontos de dados na 21.03; os arquivos têm 79 colunas. A fase 9r foi corrigida nesta mesma PR. |
| Nomes | 67 de 78 tags iguais. 11 com outro nome: 1 por maiúsculas (`P2_AutoGo`/`P2_AutoGO`), 4 pelo nome antigo do próprio dicionário (`P2_VIBTR01`–`04` = `P2_VYT02`, `VXT02`, `VYT03`, `VXT03`), 2 sem número de instância (`P3_LH01`/`P3_LH`, `P3_LL01`/`P3_LL`) e 3 abreviações propostas. |
| Abreviações | `P2_SCO` = `P2_CO_rpm` confirmada: é a coluna que mais muda nos 7 ataques que o relatório diz atingir `P2_SCO` (posição mediana 1). `P2_AutoSD` = `P2_ASD` e `P2_ManualSD` = `P2_MSD` não são confirmáveis, porque as colunas nunca mudam. |
| Sem par | `P2_SCST` só no dicionário. `P2_HILout` e `P2_SIT02` só nos dados; `P2_SIT02` tem correlação 0,998 com `P2_SIT01`, provavelmente uma segunda sonda. |
| Descrições | `P1_FT01` e `P1_FT03` têm descrição idêntica. `P2_VTR04` diz ser o limite "do sensor P2_VIBTR03" (copiar e colar). |
| Unidade | `P3_LIT01` documentado em % de 0 a 90; grava 5.047 a 19.730, contagens brutas. As tags de contagem do circuito de água (0 a 27.648) chegam a valores negativos. |
| Tipo | `P1_PP01AD` e `P1_PP01AR`, declaradas booleanas, valem 540.833 o tempo todo. |
| Faixa | `P1_B400B` passa de 2.500 l/h em 51 % do tempo. `P1_FCV02Z` fica negativa em 62 % do tempo. `P2_VT01` sai de 11 a 12 rad/s em 19 % do tempo. Nos ataques, as vibrações do eixo caem a cerca de −126 µm por poucos segundos (falha de sensor). |
| Constantes | 22 das 79 colunas nunca mudam na operação normal: botões, limites de alarme e set points fixos. |
| Válvulas | 4 de 5 válvulas com comando variável seguem o comando com 3 a 10 s de atraso e 0,3 a 1 ponto de diferença. A FCV02 difere 8,8 pontos em média e 59 no percentil 95 (correlação 0,87). O comando da PCV02 nunca muda. |
| Vazão | As vazões "convertidas de P1_FTxx" seguem Q = k·√Δp com k = 63,2 a 63,6, a 1 % do implícito nas faixas do dicionário (3.190/√2.500 = 63,8). Em FT02, de faixa larga, R² de 0,996 na raiz contra 0,967 na reta. |
| Alvos de ataque | Quando o alvo é a saída de um controlador, a coluna muda em 38 de 38 casos (posição mediana 8 de 79). Quando o alvo é um set point, o valor gravado muda em só 6 de 37 casos, todos em `P1_B2016`: o set point alterado não aparece na telemetria. O relatório nomeia `P2_LCV01D`, que não existe, como alvo de 7 ataques ao circuito de água; a coluna que reage é `P3_LCV01D`. |
| Efeito não documentado | `P2_Emerg`, constante na operação normal, vai a 1 em 581 segundos dos testes, 462 deles durante ataques. |

## Leitura

Um dicionário de tags com aparência completa e versionada tem, na prática:
- nomes de outra versão;
- unidades e tipos errados em 3 tags;
- faixas que não contêm a operação normal em 10 tags;
- alvos de ataque inexistentes;
- 22 colunas sem informação.

Nenhum desses problemas impede a leitura de um gráfico, mas todos quebram um pipeline automático, como a padronização pelo catálogo, alarmes por faixa ou o mapeamento de alvos. A recomendação é tratar o catálogo como dado e testá-lo contra a telemetria no CI, com as checagens deste módulo.

## Limites

- **Um único banco de testes.** O dicionário é o da versão 22.04 aplicado a dados de 2021, então parte das divergências de nome é defasagem de versão, não erro.
- **Extração frágil.** A leitura do PDF depende do layout; cada linha foi conferida contra a página.
- **"Mudou" é um critério simples:** mais de 0,5 desvio-padrão da operação normal em relação aos 5 minutos anteriores ao ataque.

## Referências

- Shin, H.-K. et al. (2021). Two ICS security datasets and anomaly detection contest on the HIL-based augmented ICS testbed. *CSET '21*.
- ISA-5.1-2022, *Instrumentation Symbols and Identification* (convenções de nomes de tags).
- ISO 5167-1:2022, *Measurement of fluid flow by means of pressure differential devices*: a vazão é proporcional à raiz quadrada da pressão diferencial.
