# Auditoria técnica e plano de aprofundamento científico

Data: 24/11/2026. Escopo: os 111 projetos do repositório e as ferramentas do site.

## 1. Diagnóstico

| Medida | Valor | Como foi medido |
|---|---|---|
| Projetos | 111 | `projetos/*/*/` |
| Mediana de linhas no `main.py` | 13 | contagem de linhas; o `main.py` só chama um motor compartilhado |
| Linhas de Python dos motores #001–#100 | ≈ 3 300 | `analytics_batch1` a `advanced_batch`, 10 motores |
| Lógica própria por projeto (#001–#100) | ≈ 20 a 50 linhas | uma função ou um ramo `if project == n` por projeto |
| Dados | 100 % sintéticos em #001–#100 | geradores com fórmulas lineares e ruído gaussiano |
| Páginas de caso no site | só texto | nenhum gráfico, equação ou resultado numérico |
| Projetos com física de verdade | #102 (EKF), #109 (replay), parte de #110/#111 | leitura do código |

**Conclusão [Inferência, a partir do código]:** os projetos #001–#100 estão corretos como exercícios auditáveis. Eles validam o esquema, usam baseline e declaram os limites. O defeito científico está no gerador de dados. Quando o alvo é `y = a·x₁ + b·x₂ + ruído`, qualquer modelo "descobre" a fórmula que o próprio gerador escreveu, e o resultado não ensina nada sobre o fenômeno. O salto de nível é trocar esses geradores por **modelos generativos com base física ou estocástica**, como cinemática de rolamento, balanço térmico, filas e processos de falha. Os métodos de análise passam a ser os que a engenharia usa para esses fenômenos, com incerteza quantificada e validação contra solução analítica ou dado real.

## 2. Critérios de "nível máximo" aplicados a cada projeto

1. **Modelo gerador com base física ou estocástica**, com parâmetros nomeados, unidades SI e referência bibliográfica.
2. **Verificação contra solução analítica** em testes automatizados (caso-limite, conservação, propriedade conhecida).
3. **Validação contra dado real** quando existir dado público (OpenF1/FastF1, NASA, INMET, ONS, BCB).
4. **Incerteza quantificada**: intervalo de confiança, preditivo ou conformal, propagação de Monte Carlo, ou covariância de estimadores.
5. **Métrica adequada ao problema**: regras de pontuação próprias (CRPS, log-loss, Brier), calibração, nDCG, curvas de confiabilidade.
6. **Visualização técnica no site**: gráfico do resultado, equações em MathML e, quando o fenômeno for espacial, 3D.
7. **Limites declarados** sem exagero: o que é modelo, o que é medido, o que não foi validado.

## 3. Auditoria projeto a projeto

Legenda de prioridade: **A** = fenômeno físico com dado real disponível; **B** = fenômeno físico ou estocástico bem estabelecido, sem dado real público; **C** = problema de negócio em que o ganho vem de estatística e decisão, não de física.

### 01 · Análise de dados (#001–#010) — motor `analytics_batch1`

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 001 | Treinamento de operadores | ganho pareado com bootstrap | Modelo misto hierárquico (operador ⊂ turno), tamanho de efeito com IC e análise de poder | C |
| 002 | Reposição aftermarket | curva ABC | Demanda intermitente (Croston/SBA, TSB), nível de serviço e estoque de segurança | C |
| 003 | Catálogo técnico | completude de metadados | Sobrevivência do "tempo até revisão" (Kaplan–Meier) e grafo ativo↔documento | C |
| 004 | Espectro NVH | FFT simples | Sinal de máquina rotativa com frequências de defeito de rolamento (BPFO/BPFI/BSF/FTF), análise de envelope, kurtograma espectral, ordem × rotação (Campbell) | A |
| 005 | Trilhas de capacitação | engajamento médio | Curva de esquecimento de Ebbinghaus e cadeia de Markov de progressão | C |
| 006 | Portal B2B | KPIs de pedido | Funil como processo de Markov absorvente com IC por bootstrap | C |
| 007 | Compras OEM/Tier-1 | agregações | Processo de Poisson não homogêneo por cliente e detecção de mudança (CUSUM) | C |
| 008 | Utilidades por turno | consumo médio | Balanço de energia (ar comprimido, vapor), regressão por graus-dia (ASHRAE Guideline 14, CV-RMSE) | B |
| 009 | Valor de ativos | depreciação linear | Depreciação estocástica, vida útil por Weibull e VPL com Monte Carlo | C |
| 010 | Disrupções da cadeia | impacto agregado | Propagação em rede de fornecedores (grafo) e simulação de eventos discretos de tempo de recuperação | B |

### 02 · EDA (#011–#020) — motor `analytics_eda`

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 011 | Frota e eletrificação | distribuições | Curva logística/Bass de difusão de VE ajustada com IC | B |
| 012 | Segurança e ergonomia | dispersão | Regressão binomial negativa para quase-acidentes (sobredispersão testada) | C |
| 013 | Armazéns | ocupação por hub | Teoria de filas M/M/c para docas, lei de Little verificada nos dados | B |
| 014 | Tempos de volta | boxplot por composto | Degradação de pneu e efeito combustível separados por modelo misto, com dados reais FastF1 | A |
| 015 | Qualidade de lotes | taxa de defeito | Cartas p/u de Shewhart, capacidade Cp/Cpk com IC e modelo beta-binomial | B |
| 016 | SMED / pit stop | tempos de setup | Decomposição interno/externo, distribuição lognormal e caminho crítico (PERT) | B |
| 017 | Mercado de talentos | contagens | Rede de coocorrência de competências e centralidade | C |
| 018 | Ações aço/auto | volatilidade simples | GARCH(1,1), VaR/ES com backtest de Kupiec | B |
| 019 | Despacho de peças | lead time médio | Distribuição de lead time (lognormal vs gama por AIC) e quantis de SLA | C |
| 020 | Atrasos de frete | causas-raiz | Modelo de sobrevivência com riscos competitivos por causa | C |

### 03 · Regressão (#021–#030) — motor `regression_batch` (Ridge × XGBoost, conformal)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 021 | CAPEX de instalações | Ridge/XGB | Modelo de custo paramétrico por lei de potência (regra dos seis décimos) com intervalo preditivo | C |
| 022 | Valor residual de frota | Ridge/XGB | Depreciação exponencial com efeito de quilometragem e saúde de bateria por modelo de envelhecimento (Arrhenius + ciclos) | B |
| 023 | Custo de mão de obra | Ridge/XGB | Regressão quantílica e decomposição de Oaxaca–Blinder | C |
| 024 | Proficiência em certificação | Ridge/XGB | Teoria de resposta ao item (2PL) | C |
| 025 | Custo de saúde ocupacional | Ridge/XGB | Modelo de frequência × severidade (Poisson × gama), Tweedie | C |
| 026 | Prêmio de seguro | Ridge/XGB | GLM Tweedie com exposição, prêmio puro e carregamento | C |
| 027 | Vendas de forjados | lags | Modelo de espaço de estados e previsão probabilística | C |
| 028 | Custo de hardware edge | Ridge/XGB | Regressão hedônica com efeitos de geração (lei de Moore como prior) | C |
| 029 | Consumo de fornos e usinagem | Ridge/XGB | Balanço térmico do forno (condução, convecção e radiação nas paredes, perda por abertura de porta) e energia específica de corte (Kienzle) | A/B |
| 030 | ETA logístico | Ridge/XGB | Tempo de viagem com distribuição condicional (regressão quantílica) e calibração de cobertura | C |

### 04 · Classificação (#031–#040) — motor `classification_batch` (logística × HGB)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 031 | Churn B2B | logística/HGB | Sobrevivência (Cox, Weibull AFT), CLV condicionado ao risco | C |
| 032 | Crédito de fornecedor | logística/HGB | Scorecard WoE/IV, calibração, KS e Gini com IC | C |
| 033 | Risco de contraparte | logística/HGB | Modelo PD/LGD/EAD e perda esperada | C |
| 034 | Turnover | logística/HGB | Riscos competitivos (saída voluntária × involuntária) | C |
| 035 | Alertas de segurança TI/OT | logística/HGB | Entropia de Shannon de payload, detecção por Isolation Forest × autoencoder, custo assimétrico | C |
| 036 | Falha em bombas | logística/HGB | Física de falha: curva da bomba (H–Q), cavitação por NPSH disponível × requerido, vibração por ISO 10816 | A/B |
| 037 | Degradação de lubrificante | logística/HGB | Cinética de oxidação de Arrhenius, viscosidade por Walther (ASTM D341), contagem de partículas ISO 4406 | B |
| 038 | Fraude em compras | logística/HGB | Lei de Benford com teste χ² e MAD de Nigrini, e redes de fornecedor | C |
| 039 | Recompra de peças | logística/HGB | BG/NBD + gama-gama | C |
| 040 | Quebra de SLA | logística/HGB | Probabilidade calibrada e decisão por custo esperado | C |

### 05 · NLP (#041–#050) — motor `nlp_batch` (TF-IDF + logística)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 041–047, 049 | Classificadores de texto | TF-IDF + logística | Embeddings de sentença, comparação com baseline por teste de McNemar, calibração e IC por bootstrap; corpus maior e anotado com protocolo | C |
| 048 | Conformidade ética | regras | Regras com cobertura medida e matriz de confusão por regra | C |
| 050 | Sumarização de normas | extrativa | TextRank com ROUGE e BERTScore contra resumos de referência | C |

### 06 · Recomendação (#051–#060) — motor `recommendation_batch`

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 051, 053, 055, 057 | Conteúdo | TF-IDF + cosseno | Avaliação offline com nDCG@k, MAP e cobertura, e protocolo de divisão temporal | C |
| 052 | Assinaturas acústicas | espectral | Correspondência por MFCC e distância DTW; liga com #004 | B |
| 054, 058, 060 | Peças, fornecedores, kits | vizinhança | Fatoração de matrizes implícita (ALS) e otimização de kit como problema de mochila | C |
| 056 | Alocação de engenheiros | correspondência | Problema de atribuição (húngaro) com restrições | C |
| 059 | Rotas e modais | ranqueamento | Caminho mínimo multicritério e frete por modal com emissões | B |

### 07 · Séries temporais (#061–#070) — motor `timeseries_batch` (Holt-Winters)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 061 | Preço de aço | Holt-Winters | Dado real (índices públicos), SARIMAX e previsão probabilística com CRPS | A |
| 062 | S&OP | Holt-Winters | Hierarquia com reconciliação MinT | C |
| 063 | Clima na planta | Holt-Winters | Dado real INMET, graus-dia e modelo térmico RC do galpão | A |
| 064 | Demanda de energia na ponta | Holt-Winters | Dado real ONS, regressão harmônica dinâmica | A |
| 065 | Tráfego IIoT | Holt-Winters | Processo de Poisson modulado por Markov | B |
| 066 | Ferramentaria | Holt-Winters | Desgaste de ferramenta pela equação de Taylor (VTⁿ = C) e demanda derivada | B |
| 067 | Ocupação de centros | Holt-Winters | Filas G/G/c e previsão com intervalos | B |
| 068 | Câmbio | Holt-Winters | Dado real BCB/PTAX, GARCH e passeio aleatório como baseline honesto | A |
| 069 | Emissões ESG | Holt-Winters | Pluma gaussiana de dispersão (Pasquill–Gifford) e fatores de emissão | B |
| 070 | Insumos químicos | Holt-Winters | Cinética de consumo por banho (primeira ordem) e reposição (s, S) | B |

### 08 · Visão computacional (#071–#080) — motor `vision_batch` (OpenCV, CNN pequena)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 071 | EPI | CNN em cena artificial | Avaliação com IoU/mAP e análise de viés de iluminação | C |
| 072 | Gestos | matchShapes | Momentos de Hu com invariância testada | C |
| 073 | Contagem de peças | contornos | Transformada de distância + watershed e erro de contagem com IC | B |
| 074 | Fadiga | abertura do olho | Razão de aspecto do olho (EAR) e PERCLOS | B |
| 075 | OCR em punção | Tesseract | Fotometria de relevo (shape from shading) para gravação | B |
| 076 | Trincas e porosidade | limiar | Filtro de Frangi (Hessiana) para trincas e estatística de poros | B |
| 077 | Sinalização AGV | HSV + polígonos | Geometria projetiva (homografia) e distância estimada | B |
| 078 | Sucata | histograma de cor | Classificação espectral e matriz de confusão | C |
| 079 | Pátio | centroides | Filtro de Kalman + algoritmo húngaro (SORT) | B |
| 080 | Metalografia | CNN | Tamanho de grão ASTM E112 (intercepto), Hall–Petch para estimar resistência | A/B |

### 09 · BI e finanças (#081–#090) — motor `business_batch`

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 081 | LTV | RandomForest | BG/NBD + gama-gama com IC | C |
| 082 | OEE | agregação | Decomposição de perdas (6 grandes perdas) e carta de controle | C |
| 083 | ROI de campanha | grupos aleatorizados | Inferência causal: diferença em diferenças, poder estatístico | C |
| 084 | ABC/RFM | regras | Clusterização com validação (silhueta, estabilidade por bootstrap) | C |
| 085 | Auditoria SOX | regras | Benford, amostragem estatística de auditoria (MUS) | C |
| 086 | Matriz de risco | heatmap | Simulação de Monte Carlo de perda agregada (frequência × severidade) | C |
| 087 | Portfólio CAPEX | seleção por VPL | Programação inteira com incerteza (VPL estocástico, fronteira risco × retorno) | C |
| 088 | Conciliação | previsão | Reconciliação como problema de atribuição, previsão com intervalos | C |
| 089 | Spend analytics | Pareto | Índice HHI, curva de Lorenz/Gini e risco de concentração | C |
| 090 | Custos e tarifa | apuração | Otimização de despacho de carga na tarifa horossazonal (PL) | B |

### 10 · Sistemas avançados (#091–#100) — motor `advanced_batch`

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 091 | Risco de fornecedores | regras | Rede bayesiana de risco | C |
| 092 | Anomalias ERP | IsolationForest | Detecção sequencial (CUSUM, Page–Hinkley) com ARL medido | C |
| 093 | Competências | correspondência | Atribuição ótima e grafo de habilidades | C |
| 094 | Demanda e estoque | previsão + ponto de reposição | Política (s, S) otimizada por simulação, demanda intermitente | B |
| 095 | Retenção B2B | classificação | Sobrevivência + uplift | C |
| 096 | Setup MES | sugestão | Planejamento de experimentos (DOE) e superfície de resposta | B |
| 097 | RUL | regressão supervisionada | Degradação física: crescimento de trinca de Paris–Erdogan, processo gama, Weibull; RUL com IC; dados reais NASA C-MAPSS | A |
| 098 | Documentos | TF-IDF | Avaliação com IC e embeddings | C |
| 099 | Qualidade e segurança | fila de alarmes | Teoria de alarmes (ISA-18.2): taxa, inundação, prioridade | C |
| 100 | BI corporativo | SQL + API | Modelo dimensional e testes de qualidade de dados | C |

### 11 · Motorsport e MLOps (#101–#111)

| # | Projeto | Hoje | Salto científico proposto | Prior. |
|---|---|---|---|---|
| 101 | Estratégia e pit stop | simulador de janela | Programação dinâmica estocástica com degradação, combustível, tráfego e safety car (Poisson) | A |
| 102 | EKF de dinâmica veicular | EKF bicicleta | Modelo de bicicleta não linear com pneu Pacejka, UKF × EKF, consistência NEES/NIS | A |
| 103 | Visão onboard | fluxo óptico | Calibração de câmera e estimativa de movimento com incerteza | B |
| 104 | Vibração LSTM | LSTM × baseline | Sinal físico de rolamento (mesmo gerador de #004), envelope e dado real (CWRU) | A |
| 105 | Raio-X NDT | CNN + Grad-CAM | Atenuação de Beer–Lambert para gerar radiografia física de poros e trincas | B |
| 106 | MLOps | MLflow/FastAPI | Monitoramento de deriva (PSI, KS) com limiares estatísticos | C |
| 107 | RAG industrial | recuperação | Avaliação de recuperação (recall@k, MRR) com conjunto anotado | C |
| 108 | SHAP + SMOTE | SHAP | Calibração pós-SMOTE e comparação com pesos de classe | C |
| 109 | Replay F1 | replay | Interpolação por spline na distância percorrida e sincronização de tempo | A |
| **110** | **Engenharia de performance** | **fórmulas ilustrativas ("proxy QSS")** | **Pneu Pacejka MF, transferência de carga, envelope GGV, simulador QSS na geometria real do Bahrein, calibração e validação contra a telemetria de Verstappen (fase 1); modelo térmico do pneu na fase 2** | **A** |
| 111 | F1 PIP | Monte Carlo + ML | Pace bayesiano hierárquico (piloto, equipe, composto) e calibração das probabilidades | A |

## 4. Fases de execução (uma PR por fase)

| Fase | Tema | Projetos | Por que nessa ordem |
|---|---|---|---|
| **1 ✔** | **Dinâmica veicular e simulador de volta** | **#110, ferramenta de tempo de volta; base para #101, #102, #014** | **Nicho principal, dado real disponível e física mais pesada** |
| 2 ✔ | Estratégia sob incerteza, energia e temperatura do pneu, ritmo bayesiano | #101, #110 (feito); base de #014 e #111 | Reusa o modelo de pneu da fase 1 ([método](physics/STRATEGY.md)) |
| 3 ✔ | Estimação de estado e calibração de probabilidades | #102, #111, #014 (feito); #109 (sincronização de fluxos) adiado para a fase 11 | Reusa o modelo de bicicleta com Pacejka; #111 e #014 usam o modelo de ritmo da fase 2 ([método](physics/ESTIMATION.md)) |
| 4a ✔ | Rolamentos com vibração real | #004, #104, #052 (feito) | 40 registros reais do CWRU com integridade verificada ([método](physics/BEARINGS.md)) |
| 4b ✔ | Degradação e confiabilidade | #097, #036, #037 (feito) | RUL com NASA C-MAPSS; bomba e óleo com o banco hidráulico real da ZeMA ([método](physics/DEGRADATION.md)) |
| 5a ✔ | Energia e clima com dado público | #008, #064, #063 (feito) | Carga horária real do ONS e clima real do INMET: linha de base ASHRAE Guideline 14, previsão probabilística do pico e galpão térmico 1R1C ([método](physics/ENERGY.md)) |
| 5b ✔ | Balanços térmicos, tarifa e dispersão | #029, #070, #090, #069 (feito) | Forno, usinagem e banho com balanços de energia e massa; tarifa real da ANEEL com curva real de carga e PL; pluma gaussiana com tempo horário real do INMET; AERMOD/AERMET/AERMAP da EPA compilados e validados, com relevo SRTM, sondagens e nebulosidade ERA5 para #069 ([método](physics/THERMAL.md)) |
| 6a ✔ | Materiais e inspeção | #080, #076, #105 (feito) | 961 micrografias reais do UHCSDB com classificação sem vazamento entre amostras e diagnóstico de por que a segmentação não testa o coalescimento; 1.800 imagens reais do NEU com descritores de Hessiana/Frangi e teste de atalho; POD radiográfica por Beer–Lambert com coeficientes do NIST ([método](physics/MATERIALS.md)) |
| 6b ✔ | Percepção: rastreamento, distância, calibração e contagem | #079, #077, #103, #073 (feito) | SORT (Kalman + húngaro) contra centroide em sequências reais do KITTI, com ruídos estimados e teste de NIS; distância monocular por tamanho aparente e por homografia do chão contra o LiDAR; calibração real com bootstrap e consistência do movimento estéreo; watershed em fotos reais de moedas encostadas ([método](physics/PERCEPTION.md)) |
| 6c ✔ | Visão: fadiga, EPI e triagem espectral | #074, #071, #078 (feito) | EAR, piscadas e PERCLOS em 7.441 vídeos reais do CREMA-D, com o falso alarme vindo da expressão; capacete × cabeça em fotos reais com mAP, viés de iluminação e cromaticidade invariante à exposição; espectros reais da ECOSTRESS com quatro sensores simulados e deixa-uma-amostra-fora ([método](physics/VISION-SAFETY-SPECTRA.md)) |
| 6d ✔ | Visão: gestos e gravação | #072, #075 (feito) | Momentos de Hu com invariância medida em 1.988 silhuetas reais do HaGRID e o custo nos gestos invertidos; estéreo fotométrico (simulação lambertiana) contra sujeira e gravação rasa ([método](physics/VISION-GESTURE-RELIEF.md)) |
| 7a ✔ | Estoque e filas | #002, #094, #019, #013, #067 (feito) | Demanda real de 2.674 peças automotivas (expsmooth) e pedidos reais da Olist: Croston/SBA/TSB e níveis de reposição, (s, S) exata por renovação conferida por programação dinâmica, distribuições de lead time com censura, Erlang C e escala hora a hora, Allen–Cunneen contra simulação ([método](physics/OPERATIONS.md)) |
| 7b ✔ | Rede, kits e ferramenta | #010, #060, #066, #096 (feito) | 38 cadeias reais de Willems: tempo de sobrevivência conferido por simulação diária e estoque ótimo por LP; kit de peças por alocação marginal em demanda real; Taylor estendida e fatorial 2³ no desgaste real de fresamento da NASA ([método](physics/NETWORKS-PROCESS.md)) |
| 7c ✔ | Setup, atrasos e rotas | #016, #020, #059 (feito) | 22,8 mil paradas reais da F1 (F1DB) como SMED, com curva de aprendizado e PERT; 5,8 milhões de voos da BTS seguidos por matrícula até a causa-raiz e riscos competitivos por Aalen–Johansen; fronteira de Pareto de rotas por Martins, com a independência dos trechos testada em conexões reais ([método](physics/ROUTES-PROCESS.md)) |
| 8a ✔ | Risco e previsão com dado de mercado | #068, #018, #061 (feito) | Câmbio real (Fed H.10) e ações reais com GARCH, VaR/ES e testes de Kupiec, Christoffersen e Acerbi–Székely; PPI real de metais (FRED-MD) com previsão probabilística por CRPS ([método](physics/MARKETS.md)) |
| 8b ✔ | Demanda, hierarquia e tráfego | #027, #062, #065 (feito) | Produção industrial real (FRED-MD) com filtro de Kalman e VAR com encomendas; vendas reais de 118 SKUs (UCI) com reconciliação OLS, WLS e MinT; 16,8 milhões de requisições reais (Azure) com Poisson, binomial negativa e MMPP ([método](physics/PLANNING.md)) |
| 9a ✔ | Base de clientes | #039, #081, #084 (feito) | Transações reais de atacado (UCI, CC BY 4.0) com BG/NBD, MBG/NBD, gama-gama e segmentação RFM validada por silhueta, bootstrap e validade preditiva ([método](physics/CUSTOMERS.md)) |
| 9b ✔ | Controle estatístico de processo | #015, #092 (feito) | Sequência real de aprovações de uma linha de semicondutores (SECOM, UCI, CC BY 4.0) com carta p, beta-binomial, carta p′ de Laney, CUSUM e EWMA de Bernoulli com ARL medido por simulação e segmentação ótima ([método](physics/QUALITY.md)) |
| 9c ✔ | Seguros: frequência, severidade e Tweedie | #025, #026 (feito) | 678 mil apólices reais de automóveis (freMTPL2, CASdatasets) com GLM de Poisson com exposição, GLM gama, Tweedie com p por perfil de verossimilhança, curva de Lorenz e cargas de grandes sinistros e de segurança ([método](physics/ACTUARIAL.md)) |
| 9d ✔ | Difusão e auditoria | #011, #038, #085 (feito) | Participação real dos elétricos em 24 mercados (IEA, CC BY 4.0) com logística e Bass testados fora da amostra; testes de Benford, excesso de massa e MUS na população real de faturas (UCI, CC BY 4.0) ([método](physics/BUSINESS-9D.md)) |
| 9e ✔ | Valor residual de frota | #022 (feito) | Perda anual de valor de 14 modelos em 41 mil anúncios reais de usados (Cars.com, só coeficientes publicados), elétricos contra combustão por permutação e pares da mesma marca; perda de capacidade por ampère-hora em células reais da NASA (CC BY 4.0) a 47 °C e 24 °C, com leitura de Arrhenius ([método](physics/FLEET.md)) |
| 9f ✔ | Crédito: calibração e custo | #040, #032 (feito) | 30 mil clientes reais de cartão (UCI Taiwan, CC BY 4.0) com DeLong, decomposição de Murphy e reta de calibração, falhas de calibração por treino balanceado e por excesso de ajuste, auditoria por sexo; 1.000 créditos reais (Statlog, CC BY 4.0) com matriz de custos, limiar de Bayes, validação cruzada repetida com teste de Nadeau–Bengio e correção da prevalência ([método](physics/CREDIT.md)) |
| 9g ✔ | Prazo de entrega prometido | #030 (feito) | 95 mil pedidos reais da Olist com divisão no tempo: boosting quantílico, fronteira pontualidade × prazo contra a data da própria Olist com bootstrap por semana, limites conformes fixo, por região, em janela móvel e adaptativo com rótulos que chegam na entrega ([método](physics/ETA.md)) |
| 9h ✔ | Conciliação e provisão para estornos | #088 (feito) | Linhas reais de fatura e nota de crédito (Online Retail II): conciliação LIFO/FIFO com motivos de não conciliação e correções de lançamento, triângulo de estornos, provisão por taxa por defasagem e chain-ladder em 13 fechamentos com intervalo só a partir de fechamentos anteriores ([método](physics/REFUNDS.md)) |
| 9i ✔ | Churn de vendedores com sobrevivência | #031 (feito) | 3.053 vendedores reais da Olist: Kaplan–Meier com censura, marco de 90 dias sem informação futura, Cox com efeito da recência dividido no tempo (corte escolhido no treino), validação no tempo com concordância, AUC e Brier com pesos pela censura, recalibração da base ([método](physics/CHURN.md)) |
| 9j ✔ | Scorecard de fornecedores | #091 (feito) | Prazo real de envio dos vendedores da Olist: esperado sem o vendedor (padronização indireta), funil de Poisson com φ e τ², Bayes empírico Gama–Poisson, sinalização sem correção, por Benjamini–Hochberg e por posterior, validação 2017 → 2018 ([método](physics/SUPPLIERS.md)) |
| 9k ✔ | Retenção de contas B2B | #095 (feito) | Contas atacadistas reais do Online Retail II: ponte de receita ano contra ano (GRR/NRR com bootstrap de contas), curva de retorno após silêncio com bootstrap por conta, risco de parada treinado em jun/2010 e testado em jun/2011 contra o MBG/NBD reajustado sem rótulos ([método](physics/RETENTION.md)) |
| 9l ✔ | Análise de gastos | #089 (feito) | Contratos reais do Departamento do Interior dos EUA, 2016–2025 (USAspending): concentração de fornecedores e categorias, proposta única, amontoamento abaixo do limite de compra simplificada antes e depois da mudança de US$ 150 mil para US$ 250 mil, com placebos, e o fim do ano fiscal contra Liebman e Mahoney (2017) ([método](physics/SPEND.md)) |
| 9m ✔ | Segurança fabril | #012 (feito) | Relatos reais de lesão grave da OSHA, 2015–2025: o que fere na indústria (OIICS), máquina em operação contra manutenção, repetição por estabelecimento com Kaplan–Meier e Cox sobre a inspeção, e a estação do calor ([método](physics/INJURIES.md)) |
| 9n ✔ | Matriz de risco | #086 (feito) | Matriz 5 × 5 testada com perigos reais da OSHA (indústria, 2015–2023) contra o produto dos próprios eixos: τ de Kendall, inversões e lacunas (Cox, 2008), sensibilidade aos cortes, ruído de amostragem e estabilidade fora do tempo ([método](physics/RISKMATRIX.md)) |
| 9o ✔ | Estimativa de CAPEX | #021 (feito) | Previsão por classe de referência com 3.579 contratos reais de obras do Interior dos EUA (2016–2021): crescimento em 1, 2 e 4 anos, acréscimos P50/P80/P90 testados fora do tempo, acréscimo por porte e contingência de programa por simulação ([método](physics/CAPEX.md)) |
| 9p ✔ | Risco de contraparte | #033 (feito) | Rescisão por inadimplência em 3 anos de 443.040 contratos reais de cinco órgãos civis dos EUA (2018–2022): histórico do fornecedor sem vazamento, razões de chances, teste fora do tempo com AUC 0,86, captura no topo e calibração ([método](physics/COUNTERPARTY.md)) |
| 9q ✔ | Rotatividade no chão de fábrica | #034 (feito) | Pedidos de demissão de 19,4 milhões de pessoas-ano reais do serviço federal dos EUA (OPM EHRI, 2017–2026) em células: curva por tempo de casa, razões de taxa de Poisson com sobredispersão, efeito do programa de 2025 e previsão fora do tempo contra árvores ([método](physics/ATTRITION.md)) |
| 9r ✔ | Alarmes de ataque em controle industrial | #035 (feito) | 50 ataques reais do banco de testes HAI 21.03 (caldeira, turbina, água): limites do DCS contra erro PCA com orçamento de alarmes falsos, piso de alarmes falsos entre dias, crítica do F1 ajustado por ponto e classificador supervisionado contra ataques novos ([método](physics/OTSEC.md)) |
| 9s ✔ | Avaliação de treinamento | #001 (feito) | Experimento real NSW (Dehejia e Wahba, LaLonde) contra seis estimadores não experimentais com CPS e PSID: equilíbrio, sobreposição, bootstrap, placebo na renda de 1975 e a crítica de Smith e Todd sem a renda de 1974 ([método](physics/TRAINING.md)) |
| 9t ✔ | Auditoria de catálogo de telemetria | #003 (feito) | Dicionário real de 87 tags do HAI lido do relatório técnico e testado contra 368 h de telemetria: nomes, unidades, tipos, faixas, relações documentadas (válvulas, lei da raiz quadrada) e alvos de ataque; corrige a contagem de variáveis da fase 9r ([método](physics/TAGAUDIT.md)) |
| 9u ✔ | Base de conhecimento como central de chamados | #005 (feito) | 11.577 perguntas reais do Engineering Stack Exchange (despejo de 2021): funil por ano, tempo até a primeira resposta com censura, concentração da demanda de leitura, lacunas por tag, dependência de poucos especialistas e um modelo fora do tempo que quase não separa as perguntas ([método](physics/KBASE.md)) |
| 9v ✔ | Do pedido ao pagamento: processo de compras real | #006 (feito) | Log de eventos do BPI Challenge 2019 (251.734 itens de pedido, 1,6 milhão de eventos): prazos com censura, exceções à conferência de três vias, o que segura o pagamento com efeitos fixos de fornecedor, componentes de variância e previsão de atraso fora do tempo, em que o histórico do fornecedor basta ([método](physics/P2P.md)) |
| 9w ✔ | Compras de autopeças importadas por cidade | #007 (feito) | Comex Stat municipal de 2015 a 2025 (598 mil registros, 7 posições SH4): frequência, HHI de origens, avanço da China decomposto dentro e entre linhas, duração das relações e previsão fora do tempo de quais acabam ([método](physics/SOURCING.md)) |
| 9 | Estatística aplicada a negócio (restante) | #009, #017, #023, #024, #028, #082, #083, #087, #093, #098–#100 | GLM, sobrevivência, inferência causal e calibração |
| 10 | NLP, recomendação e MLOps | #041–#051, #053–#058, #106–#108 | Protocolos de avaliação com IC |
| 11 | Páginas de caso com resultado | todos | Gráfico SVG gerado no build, equações em MathML e números reproduzíveis em cada página |

A fase 11 avança junto com as outras: cada fase já publica as páginas dos projetos que tocou.

## 5. Riscos e limites

| Risco | Mitigação |
|---|---|
| Parecer validação sem dado real | Toda página separa "verificado contra solução analítica", "validado contra dado real" e "não validado" |
| Inflar o peso das páginas | Gráficos em SVG estático gerado no build; JavaScript e 3D só nas ferramentas interativas |
| Parâmetros de carro de equipe são secretos | Usar faixas publicadas na literatura e calibrar só o que a telemetria pública identifica; declarar o que não é identificável |
| Volume de trabalho | Uma fase por PR, cada uma com testes e capturas |
