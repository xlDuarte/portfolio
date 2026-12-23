# Datasets externos: Hugging Face Hub

Como o portfólio traz dados reais do Hugging Face Hub sem perder a rastreabilidade das fases anteriores (ONS, INMET, CWRU, C-MAPSS, ZeMA).

## Como funciona

| Etapa | Onde roda | O que garante |
|---|---|---|
| Descoberta | Conector do Hugging Face no Claude (busca, cartão, licença, estrutura) | Licença e origem lidas no cartão antes de qualquer download |
| Manifesto | `data/hf/<nome>.json` | Repositório, licença, se pode ser redistribuído, citação da fonte original, projetos que usam e os arquivos (padrões glob) |
| Fixação | `python scripts/fetch_hf.py pin <nome>` no GitHub Actions | Commit do Hub (SHA de 40 caracteres) e um SHA-256 da lista de arquivos nesse commit |
| Download | `python scripts/fetch_hf.py fetch <nome>` | Cada arquivo conferido pelo SHA-256 (LFS/Xet) ou pelo id de blob git; o que falha é descartado |
| Uso | `data/external/hf/<nome>/` (ignorado pelo git) | Dados com `redistribute: false` nunca entram no repositório; o site publica só resultados derivados, com citação |

O ambiente onde o Claude trabalha não alcança `huggingface.co`; os runners do GitHub alcançam. Por isso a fixação e o download rodam no workflow [`datasets-hf.yml`](../.github/workflows/datasets-hf.yml):

- em PR ou push que mexe num manifesto: testes offline, fixação dos manifestos novos, confronto dos já fixados com o Hub e download de três arquivos de cada; os manifestos atualizados ficam num artefato para o commit da fixação;
- manualmente (aba Actions → "Hugging Face datasets" → Run workflow → nome do manifesto): download completo e verificado, como artefato que expira em um dia, para desenvolvimento.

Os commits fixados também são impressos no log do workflow, porque o armazenamento de artefatos do GitHub (Azure Blob) não é acessível a partir do ambiente do Claude. Para o Claude trabalhar com os arquivos em si, é preciso liberar os domínios do Hub nas configurações de rede do Claude (claude.ai → Settings → Capabilities): `huggingface.co`, `cdn-lfs.huggingface.co`, `cas-bridge.xethub.hf.co` e, para artefatos do GitHub, o domínio `*.blob.core.windows.net` indicado no erro. Sem isso, a análise pesada roda no próprio GitHub Actions e só os resultados derivados voltam ao repositório.

Datasets públicos não precisam de token. Para datasets com acesso restrito, cadastre um token de leitura como segredo do repositório `HF_TOKEN`; o script lê só a variável de ambiente, envia o token apenas a `huggingface.co` (nunca ao redirecionamento de armazenamento) e nunca o imprime. O segredo não é usado em pull requests.

## Catálogo inicial (fase 6, materiais e visão)

| Manifesto | Repositório no Hub | Projetos | Licença | Situação |
|---|---|---|---|---|
| `gc10-det` | [imaadd05/gc10-det](https://huggingface.co/datasets/imaadd05/gc10-det) | #076, #073 | CC BY 4.0 pela Roboflow; original sem licença declarada | Baixar no build, não versionar |
| `mvtec-ad` | [foersben/mvtec-ad](https://huggingface.co/datasets/foersben/mvtec-ad) (metal_nut e screw) | #076, #104 | CC BY-NC-SA 4.0 | Uso não comercial; não versionar |
| `gtsrb` | [tanganke/gtsrb](https://huggingface.co/datasets/tanganke/gtsrb) | #077 | Não declarada no cartão | Conferir os termos do INI antes de publicar imagens; só métricas agregadas até lá |
| `srtm-vale` | [allenai/srtm-global-void-filled](https://huggingface.co/datasets/allenai/srtm-global-void-filled) (tiles S23W046 e S24W046) | #069 | Domínio público (USGS) | Baixar no build; elevações conferidas contra a estação A728 (581 m no DEM, 582,26 m no cabeçalho do INMET) |

O cartão do `tanganke/gtsrb` declara 26.640 imagens de treino, menos que as 39.209 do treino oficial do GTSRB; a divisão precisa ser conferida antes de comparar com resultados publicados.

## Fase 7a, estoque e filas

| Manifesto | Repositório no Hub | Projetos | Licença | Situação |
|---|---|---|---|---|
| `olist` | [bulutttt/olist-raw-data](https://huggingface.co/datasets/bulutttt/olist-raw-data) (pedidos, clientes, vendedores, itens, produtos, avaliações) | #019, #013, #067, #030, #031, #091 | CC BY-NC-SA 4.0 (original: Olist no Kaggle) | Não versionar; o site publica só agregados. Mesmo SHA-256 dos seis arquivos em `aviahYadler/Olist_Ecommerce_Dataset`, outra cópia do original |

Na fase 7a, o ambiente do Claude alcançou o Hub diretamente: a fixação e o download rodaram ali, e o workflow continua valendo para o CI. As vendas de peças da mesma fase (`carparts`, pacote R expsmooth) não vêm do Hub: ficam versionadas em `data/carparts/`, com manifesto próprio ([método](physics/OPERATIONS.md)).

## Fase 7b, rede, kits e ferramenta

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/willems/manifest.json` | GitHub `scmopt/scmopt_data` @ `9530235` (38 XML de Willems, 2008) | #010 | Uso com citação; redistribuição não tratada | Não versionar; `scripts/fetch_willems.py` baixa e confere o SHA-256 de cada arquivo |
| `data/milling/manifest.json` | Hugging Face `Weich24/nasa_milling_dataset` @ `aaf7146` (`mill.csv`) | #066, #096 | Obra do governo dos EUA | Versionado (19 kB, só metadados por passe); igual ao espelho `jonasmaltebecker/nasa_milling` |

As cadeias de Willems e o ensaio de fresamento não têm segunda fonte original alcançável deste ambiente; as conferências são de integridade e de contagem ([método](physics/NETWORKS-PROCESS.md)).

## Fase 7c, setup, atrasos e rotas

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `flights2015` | [hsanchezp/us-dot-flight-delays-2015](https://huggingface.co/datasets/hsanchezp/us-dot-flight-delays-2015) (voos, companhias, aeroportos, códigos de cancelamento) | #020, #059 | Domínio público (BTS, governo dos EUA) | Não versionado pelo tamanho (144 MB); mesmo SHA-256 em `binayak777/us-dot-flight-delays-2015`, cópia com o mesmo cartão |
| `data/f1db/manifest.json` | GitHub `f1db/f1db` @ `39e0fde` (paradas de box) | #016 | CC BY 4.0 | Versionado (198 kB), gerado por `scripts/build_f1db_pitstops.py` |

## Fase 6a, materiais e inspeção

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/uhcs/manifest.json` | GitHub `rydia001/UHCS_micrographs_mirror` @ `e2be912` (UHCSDB, 961 micrografias) | #080 | CC BY 3.0 US | Não versionado pelo tamanho (317 MB); `scripts/fetch_git_dataset.py uhcs` baixa e confere cada arquivo pelo manifesto do espelho. Duas micrografias recortadas e anotadas são publicadas na página com atribuição |
| `data/neu/manifest.json` | GitHub `aviralchharia/Surface-Defect-Detection-in-Hot-Rolled-Steel-Strips` @ `2a1e01d` (NEU, 1.800 imagens) | #076 | Uso em pesquisa; redistribuição não declarada | Não versionar nem exibir; `scripts/fetch_git_dataset.py neu` baixa e confere o SHA-256 da lista de arquivos |

## Fase 6b, percepção

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/kitti/manifest.json` | GitHub `xinshuoweng/AB3DMOT` @ `61f3bd7` (rótulos e calibração das 21 sequências de treino do KITTI Tracking, detecções PointRCNN) | #079, #077 | KITTI: CC BY-NC-SA 3.0; AB3DMOT: acadêmica não comercial | Não versionar; `scripts/fetch_git_dataset.py kitti` baixa e confere o SHA-256 da lista de arquivos; a página publica só métricas agregadas |
| `data/opencv-stereo/manifest.json` | GitHub `opencv/opencv` @ `4cd9152`, `samples/data` (13 pares estéreo de tabuleiro e calibração de referência) | #103 | Apache 2.0 | Versionado (752 kB), SHA-256 de cada arquivo no manifesto |
| `data/hf/rf100-coins.json` | [Francesco/coins-1apki](https://huggingface.co/datasets/Francesco/coins-1apki) @ `ec1591c`, divisão de teste | #073 | CC BY 4.0 | Baixar no build (59 MB), não versionar; duas fotos anotadas publicadas com atribuição |

`Francesco/marbles` (renderizado, não foto) e `trifork/plastic-pellets` (sem licença) foram avaliados para #073 e descartados.

## Fase 6c, fadiga, EPI e espectros

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/crema-ear/manifest.json` | EAR por quadro calculada de [PSewmuthu/Optimized_Video_Facial_Landmarks](https://huggingface.co/datasets/PSewmuthu/Optimized_Video_Facial_Landmarks) @ `a1a6bbe` (MediaPipe sobre os 7.441 vídeos do CREMA-D) | #074 | Landmarks: Apache 2.0; CREMA-D: ODbL 1.0 + DbCL 1.0 | Versionado o dado derivado (4 MB, SHA-256 no manifesto); `scripts/build_crema_ear.py` refaz a partir do parquet de 4,6 GB conferindo o SHA-256 |
| `data/hf/hard-hat.json` | [Voxel51/hard-hat-detection](https://huggingface.co/datasets/Voxel51/hard-hat-detection) @ `d11e7d6`, subconjunto de 1.111 fotos | #071 | CC0 1.0 | Baixar no build (300 MB), não versionar |
| `data/hf/ecostress.json` | [null-jones/ecostresslib](https://huggingface.co/datasets/null-jones/ecostresslib) @ `d0bd412` (biblioteca ECOSTRESS 1.0) | #078 | Pública com citação pedida (NASA/JPL); o espelho não declara licença | Baixar no build (46 MB), não versionar nem exibir os espectros brutos |

`MichalMlodawski/closed-open-eyes` (imagens geradas por IA) e `Bekhouche/Epan-EyeBlink2` (sem licença) foram avaliados para #074 e descartados.

## Fase 6d, gestos

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/hf/hagrid-sample.json` | [cj-mills/hagrid-sample-30k-384p](https://huggingface.co/datasets/cj-mills/hagrid-sample-30k-384p) @ `40b00da` (amostra do HaGRID) | #072 | CC BY-SA 4.0 | Baixar no build (1 GB), não versionar |

#075 não tem base real: a busca não achou fotos abertas de gravações com iluminação controlada, e a página é uma simulação física rotulada.

## Fase 8a, mercados

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/fx/manifest.json` | GitHub `datasets/exchange-rates` @ `187f942` (Federal Reserve H.10, série DEXBZUS) | #068 | ODC-PDDL 1.0; Federal Reserve, domínio público | Versionado o subconjunto do real (39 kB), SHA-256 do arquivo de origem e do subconjunto |
| `data/hf/fred-md.json` | [autogluon/fev_datasets](https://huggingface.co/datasets/autogluon/fev_datasets) @ `d3e7e72`, `fred_md_2025` | #061 (e #027 na 8b) | Termos da fonte (FRED-MD, St. Louis Fed); PPI do BLS em domínio público | Baixar no build (0,5 MB), não versionar |
| `data/hf/sp500-daily.json` | [jwigginton/timeseries-daily-sp500](https://huggingface.co/datasets/jwigginton/timeseries-daily-sp500) @ `9a3bb40` | #018 | Não declarada (preços de mercado do Yahoo Finance) | Baixar no build (153 MB), não versionar; só estatísticas derivadas na página |

`datasets/commodity-prices` (FMI) foi descartado: termos do FMI proíbem redistribuição e o arquivo `_v2` tem colunas desalinhadas. O portal do BCB (PTAX) e o FRED não são alcançáveis deste ambiente.

## Fase 8b, demanda e tráfego

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/hf/fred-md.json` | o mesmo da fase 8a (IPDMAT e AMDMNOx) | #027 | Termos da fonte | Baixar no build, não versionar |
| `data/hier-sales/manifest.json` | UCI nº 611 (Mancuso, Piccialli e Sudoso, 2021), pelo espelho `autogluon/fev_datasets` @ `d3e7e72`, `hierarchical_sales/1D` | #062 | CC BY 4.0 | Versionado em CSV gzip (126 kB); SHA-256 do parquet igual ao objeto LFS |
| `data/azure-llm/manifest.json` | Azure Public Dataset, LLM inference trace 2024, serviço de código (release `dataset-llm-2024`) | #065 | CC BY 4.0 | Original de 692 MB só baixado (SHA-256 no manifesto); contagens por segundo versionadas (4,8 MB) |

Avaliados e não adotados: Azure Functions 2021 (RAR, sem descompactador aqui) e Azure LLM 2023 (uma hora só).

## Fase 9a, base de clientes

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/online-retail/manifest.json` | UCI nº 502 (Chen, 2019), pelo espelho [michaelmallari/online-retail-ii](https://huggingface.co/datasets/michaelmallari/online-retail-ii) @ `433602b`; contagem conferida com `attik/Online-Retail-II-UCI` @ `0b3df9f` | #039, #081, #084, #088, #095 | CC BY 4.0 | Pasta de trabalho de 46 MB em cache local; tabela de faturas limpa versionada (565 kB) com cada etapa de limpeza contada |

## Fase 9b, controle estatístico

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/secom/manifest.json` | UCI nº 179 (McCann e Johnston, 2008), pelo espelho `markditsworth/Semiconductor-Fault-Detection` @ `3fa34dc`; blob git idêntico em `makinarocks/awesome-industrial-machine-datasets` @ `09983d5` | #015, #092 | CC BY 4.0 | Versionado só o arquivo de rótulos e horários (40 kB); as 590 variáveis de sensores não são usadas |

Avaliado e não adotado: Condition monitoring of hydraulic systems (UCI nº 447, CC BY 4.0). As mudanças de condição deslocam a média em dezenas de desvios, o que torna trivial a comparação de detectores, e os arquivos de sensores têm um único espelho alcançável.

## Fase 9c, seguros

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/hf/fremtpl2.json` | [mabilton/fremtpl2](https://huggingface.co/datasets/mabilton/fremtpl2) @ `b645a3d` (freMTPL2freq e freMTPL2sev do CASdatasets) | #025, #026 | GPL-2 | Baixar no build (38 MB), não versionar; só estatísticas e coeficientes no site |

Avaliados e não adotados: Telco Customer Churn da IBM (empresa fictícia, não é dado real) e a recompra do Online Retail II como sobrevivência (62 % dos clientes compram uma vez só, o que concentra os tempos em zero; o #031 fica para quando houver uma base contratual real).

## Fase 9d, difusão e auditoria

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/iea-ev/manifest.json` | IEA Global EV Data Explorer (edição 2024), pelo espelho `poncest/MakeoverMonday` @ `16f29e5`; comparado com a edição 2023 de `Kyouma45/Eletronic-Vehicle-Market-Segmentation` @ `3c3d5b4` | #011 | CC BY 4.0 | Versionado (230 kB) |
| `data/online-retail/manifest.json` | o mesmo da fase 9a | #038, #085 | CC BY 4.0 | Versionado |

**Avaliados e não adotados**

| Repositório | Motivo |
|---|---|
| `Voxel51/severstal_steel_defects` | Dados de competição do Kaggle (Severstal); o cartão não declara licença e os termos da competição restringem redistribuição |
| `Zhaosxian/SteelDefectX` e cópias | Sem cartão (README de 30 bytes) e sem origem declarada, apesar da etiqueta CC BY 4.0 |
| `ybli/yolo-neu-det-*` | O repositório só aponta para um site externo de download |
| Microestrutura metalográfica (#080) | Nenhum conjunto com origem e licença claras no Hub; o UHCS (NIST/CMU) segue como alvo, por outra via |

## Fase 9e, valor residual de frota

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/hf/usa-used-cars.json` | Anúncios do Cars.com coletados em 17/10/2026, `KTHESAT/usa-used-car-market-cars-com` @ `fc92bc4` | #022 | CC BY 4.0 declarada; coleta de anúncios de terceiros | Só baixado (139 MB); o site publica coeficientes e médias |
| `data/nasa-rw/manifest.json` | NASA Randomized Battery Usage (Zenodo 10.5281/zenodo.15277374), pelo espelho `bsebench-org/nasa-randomized-battery-usage-2014-raw` @ `54aeec8`; SHA-256 do Hub e MD5 do Zenodo conferidos | #022 | CC BY 4.0 | ZIPs só baixados (150 MB); tabela derivada versionada (11 kB) |

## Fase 9f, crédito

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/credit-taiwan/manifest.json` | UCI Default of Credit Card Clients (doi:10.24432/C55S3H), .xls original em `Heizsenberg/Default-of-Credit-Card-Clients-raw` @ `51b1cdf`; conferido com `xaitalk/credit-default-taiwan` @ `5b45fc5` (mesmo SHA-256 declarado, mesmos valores) | #040 | CC BY 4.0 | Versionado (960 kB, CSV comprimido) |
| `data/credit-german/manifest.json` | UCI Statlog German Credit (doi:10.24432/C5NC77): `german.data` em `WinVector/zmPDSwR` e `awslabs/sagemaker-explaining-credit-decisions`; `german.doc` em `IBM/probzelus` e `bayesnet/bnt`, mesmos blobs git | #032 | CC BY 4.0 | Versionado (84 kB) |

**Avaliados e não adotados**

| Repositório | Motivo |
|---|---|
| `AiresPucrs/german-credit-data` | Versão reduzida, com 9 atributos e rótulo em texto, sem a documentação nem a matriz de custos |

## Fase 9g, prazo de entrega

Nenhum dado novo: o #030 usa os pedidos da Olist do manifesto `data/hf/olist.json` (só baixado; o site publica agregados).

## Fase 9h, estornos

Nenhum dado novo: o #088 usa as linhas da planilha Online Retail II já conferida em `data/online-retail/manifest.json` (cache local de 46 MB; o site publica agregados).

## Fase 9i, churn de vendedores

O #031 usa o manifesto `data/hf/olist.json`, que passou a incluir `olist_order_reviews_dataset.csv`. Esse arquivo tem o mesmo SHA-256 (`012b61c7…`) no espelho independente `aviahYadler/Olist_Ecommerce_Dataset`. O manifesto foi refixado com 6 arquivos e continua só baixado.

## Fase 9j, fornecedores

Nenhum dado novo: o #091 usa o manifesto `data/hf/olist.json` (só baixado; o site publica agregados e nenhum identificador de vendedor).

## Fase 9k, retenção de contas B2B

Nenhum dado novo: o #095 usa a tabela de faturas limpa e versionada do Online Retail II (`data/online-retail/manifest.json`, CC BY 4.0), a mesma das fases 9a e 9h.

## Fase 9l, análise de gastos

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/hf/usaspending-interior.json` | USAspending.gov Award Data Archive, contratos primários da agência 014 (Interior), anos fiscais 2016–2025, pelo espelho `abigailhaddad/usaspending-bulk-awards` @ `9746821`; 1.000 transações de 2024 conferidas campo a campo contra `zzsi/usaspending_2024_all_contracts`, com chave, valor, data, fornecedor e código de produto iguais em todas | #089, #021, #033 | Domínio público (obra do governo dos EUA) | 119 MB em 11 parquets só baixados, cada um conferido pelo SHA-256 do objeto LFS; o site publica agregados e os nomes dos dez maiores fornecedores, públicos na fonte |
| `data/hf/usaspending-civilian.json` | USAspending.gov Award Data Archive, contratos primários dos órgãos 012 (Agricultura), 036 (Veteranos), 070 (Segurança Interna) e 075 (Saúde), anos fiscais 2016–2025, pelo mesmo espelho @ `9746821`; 115 transações de 2024 conferidas contra `zzsi/usaspending_2024_all_contracts`, com chave, data, fornecedor, código de produto, tipo de ação, propostas e tipo de preço iguais em todas e valor diferente em 3 modificações | #033 | Domínio público (obra do governo dos EUA) | 711 MB em 40 parquets só baixados, cada um conferido pelo SHA-256 do objeto LFS; o site publica só agregados |
| `data/hf/opm-ehri.json` | OPM EHRI, liberação pública: retratos do quadro de 30 de setembro de 2016–2025 e ações de desligamento mensais de out/2016 a set/2026, última revisão de cada mês, pelo espelho `impactproject/opm-ehri-data` @ `ac63166`; retrato de fev/2026 conferido contra `drb348/opm-fedscope-employment-202602`, com as 2.028.138 linhas iguais em dez campos, salvo 1.248 planos de salário "NA" lidos como ausentes | #034 | Domínio público (obra do governo dos EUA) | 808 MB em 130 parquets só baixados, cada um conferido pelo SHA-256 do objeto LFS; sem nome nem identificador; o site publica só agregados de grupos com pelo menos 10 pessoas |
| `data/hai/manifest.json` | HAI 21.03 (ETRI/NSR): 79 variáveis a 1 Hz (o relatório diz 78) de caldeira, turbina, água e simulador de usina, 256 h normais e 112 h com 50 ataques, do repositório oficial `icsdataset/hai` @ `2a814ce`; contagem, início e duração dos ataques conferidos contra o relatório técnico (A209 e A512 divergem), tabela de ataques em `data/hai/attacks.json` | #035, #003 | CC BY-SA 4.0 (README; o schema.org do README diz CC BY 4.0) | 187 MB em 8 CSV comprimidos e o relatório técnico em PDF (2,9 MB), só baixados e conferidos pela lista de SHA-256; o dicionário de tags extraído do PDF fica versionado em `data/hai/tags.json`; o site publica só agregados |
| `data/lalonde/manifest.json` | Experimento NSW (subamostra de Dehejia e Wahba e amostra original de LaLonde) e amostras de comparação CPS-1 e PSID-1, do site de R. Dehejia via `jjchern/lalonde` @ `85e9e47`; NSW-DW e CPS-1 conferidos linha a linha contra `NickCH-K/causaldata` @ `94e0c05`; efeitos experimentais de US$ 1.794 e US$ 886 batem com a literatura | #001 | CC0 (pacote de origem; a cópia de conferência é MIT) | 300 kB em 4 CSV gzip versionados, testados pelo SHA-256 do CSV |
| `data/hf/se-engineering.json` | Stack Exchange Data Dump de 2021-06-07 (Internet Archive), site Engineering, pelo espelho [flax-sentence-embeddings/stackexchange_xml](https://huggingface.co/datasets/flax-sentence-embeddings/stackexchange_xml) @ `0bea7f6`; 4.226 perguntas conferidas contra `bshada/engineering.stackexchange.com` (despejo posterior), mesmo horário de criação em todas | #005 | CC BY-SA 4.0 (conteúdo dos usuários do Stack Exchange) | 29 MB em 7z só baixado e conferido pelo SHA-256 do objeto LFS; o site publica só agregados, sem texto nem nomes de usuários |
| `data/bpi2019/manifest.json` | van Dongen (2019), [BPI Challenge 2019](https://doi.org/10.4121/uuid:d06aff4b-79f0-45e6-8ec8-e19730c248f1), 4TU.ResearchData; MD5 igual ao publicado e contagens de itens, documentos, eventos e atividades iguais às da descrição | #006 | CC BY 4.0 | XES de 729 MB só baixado e conferido (`scripts/fetch_bpi2019.py`); o site publica só agregados |
| `data/comexstat/manifest.json` | MDIC/Secex, [Comex Stat](https://comexstat.mdic.gov.br), base municipal pela API oficial: importações de autopeças (SH4 4011, 8407, 8408, 8409, 8511, 8512, 8708) por município, origem e mês, 2015–2025; soma dos municípios igual ao total nacional nos 77 pares de posição e ano | #007 | Dados públicos do governo federal; confira os termos no site da fonte | Tabela de 6 MB versionada (`data/comexstat/autoparts-municipal.csv.gz`), porque a Secex revisa meses passados; `scripts/fetch_comexstat.py --refresh` baixa de novo |

O espelho guarda uma cópia por fatia e não mantém histórico de versões dos anos antigos. Se o commit fixado deixar de existir, o `fetch` falha em vez de baixar outra versão.

## Fase 9m, segurança fabril

| Manifesto | Origem | Projetos | Licença | Situação |
|---|---|---|---|---|
| `data/osha/manifest.json` | OSHA Severe Injury Reports, jan/2015 a nov/2025 (Departamento do Trabalho dos EUA), cópia pública do download oficial em `elliotherrera/osha-severe-injury-reports` @ `066a466`; conferida contra a cópia independente em `william-katelan/osha-severe-injury-sql-analysis` @ `1bf2c7e` (mesmos 105.996 relatos e campos codificados; só as quebras de linha das narrativas diferem) | #012, #086 | Domínio público (obra do governo dos EUA) | 57 MB só baixados por `scripts/fetch_osha.py`, conferidos por SHA-256; não versionado porque traz nomes, endereços e narrativas; o site publica só agregados |

O site da OSHA não é acessível deste ambiente. Se o commit fixado sumir, `fetch_osha.py` falha em vez de baixar outra versão.

## Adicionar um dataset

1. Ler o cartão no Hub: licença, origem, citação, divisão treino/teste e contagens.
2. Criar `data/hf/<nome>.json` com `repo_id`, `title`, `projects`, `license`, `license_note`, `redistribute`, `source.citation` e `include`.
3. Abrir PR: o workflow fixa o commit e confere o download. Baixar o artefato `hf-manifests` e commitar o manifesto fixado.
4. No código do projeto, ler de `data/external/hf/<nome>/`, conferir as contagens do cartão e citar a fonte na página.
