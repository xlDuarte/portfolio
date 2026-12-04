# Rede de suprimento, kits e vida de ferramenta com dados reais

Fase 7b do [plano científico](../PLANO-CIENTIFICO.md). Projetos #010, #060, #066 e #096. A fase 7c (#016, #020, #059: PERT de setup, riscos competitivos e rotas multicritério) fica para um PR próprio.

| Projeto | Dados | Página |
|---|---|---|
| #010 Disrupções na cadeia | 38 cadeias reais de Willems (2008), não versionadas | [/cases/supply/](https://gabriel-automotive-industrial-lab.vercel.app/cases/supply/) |
| #060 Kits de manutenção | Vendas mensais reais de 2.404 peças automotivas (expsmooth, versionadas) | [/cases/recommendation/060/](https://gabriel-automotive-industrial-lab.vercel.app/cases/recommendation/060/) |
| #066 Consumo de ferramentaria | Desgaste real de 16 ensaios de fresamento (NASA/UC Berkeley, versionado) | [/cases/timeseries/066/](https://gabriel-automotive-industrial-lab.vercel.app/cases/timeseries/066/) |
| #096 Parâmetros de setup | O mesmo ensaio, analisado como fatorial 2³ | [/cases/advanced/096/](https://gabriel-automotive-industrial-lab.vercel.app/cases/advanced/096/) |

Código: [`operations/networks.py`](../../operations/networks.py), [`kits.py`](../../operations/kits.py), [`machining.py`](../../operations/machining.py). Dados do site: `python scripts/fetch_willems.py` (uma vez) e `python scripts/build_operations_7b.py` (≈ 6 min, sementes fixas, LP no HiGHS) → `site/data/operations-7b.json`. Navegador: [`frontend/science/operations7b.js`](../../frontend/science/operations7b.js). Testes: `python -m unittest tests.test_operations_7b` (os de Willems pulam sem os arquivos).

---

## 1. Procedência

**Willems (2008).** *Real-World Multiechelon Supply Chains Used for Inventory Optimization*, MSOM 10(1):19–23, doi:10.1287/msom.1070.0176. O cabeçalho de cada arquivo permite o uso por pesquisadores com citação e não trata de redistribuição; por isso os 38 XML não são versionados. `scripts/fetch_willems.py` baixa do espelho `scmopt/scmopt_data` no commit `9530235` e confere o SHA-256 de cada arquivo contra `data/willems/manifest.json`. Não há segunda fonte alcançável deste ambiente (o portal da INFORMS não responde); o teste confere as contagens: 38 cadeias, 15.872 estágios, 43.589 ligações. Qualidade: 43 estágios vêm classificados como "Parts" em vez de "Part" e são normalizados na leitura; nenhuma cadeia tem ciclo.

**Fresamento.** Agogino e Goebel (2007), *Milling Data Set*, BEST Lab/UC Berkeley, repositório de prognóstico da NASA; obra do governo dos EUA. Só os metadados por passe (167 linhas) ficam em `data/milling/mill.csv`, do espelho `Weich24/nasa_milling_dataset` no Hugging Face (commit `aaf7146`), iguais passe a passe ao espelho independente `jonasmaltebecker/nasa_milling` (commit `386c476`). 16 casos, 146 leituras de desgaste; o caso 6 tem um passe só, sem leitura. Os materiais vêm como códigos 1 e 2; o tempo é tratado em minutos, como na literatura do conjunto, porque a documentação não traz a unidade.

**Peças automotivas.** As mesmas da fase 7a ([procedência](OPERATIONS.md#1-procedência)).

---

## 2. #010 — tempo de sobrevivência em cadeias reais

**Modelo.** Cada estágio precisa de uma unidade de cada entrada (como no modelo de serviço garantido de onde vêm os dados) e guarda C dias do próprio fluxo como estoque pronto. O estágio i para no dia 0, perde o estoque pronto, mantém o que está em processo e volta depois de R dias; seus fornecedores seguem entregando. Venda não atendida é perdida.

**Resultado analítico.** O cliente do estágio de demanda j fica sem produto por max(0, R − TTS<sub>ij</sub>) dias, com TTS<sub>ij</sub> = menor soma de C num caminho de i até j (estágios depois de i, j incluído). Os tempos de processo se cancelam: na queda, um estágio segue entregando L + C dias depois que sua entrada seca; na volta, precisa de L dias para a saída voltar. Uma entrada que ainda tinha estoque quando a montagem parou guarda esse estoque como reserva, por isso o caminho mais lento não atrasa a retomada.

**Verificação.** Simulação diária de puxada (pedido pela posição de estoque, início limitado pela entrada mais escassa, entrega do ritmo normal antes do atraso): 490 de 490 pares estágio parado × estágio de demanda iguais à fórmula, em sete cadeias de 8 a 468 estágios, com estoques sorteados de 2 a 8 dias e paradas de 5 e 20 dias. Sem parada, nenhum dia de falta. Uma primeira versão da fórmula, com o caminho mais lento atrasando a retomada, errava até 36 dias na cadeia 20, onde 97 % dos pares têm caminhos de comprimentos diferentes; a simulação mostrou o erro.

**Perda esperada.** Com R lognormal (mediana 14 dias, desvio 0,8 no log; hipótese), E[(R − k)⁺] tem fórmula fechada. Perda de uma parada em i = Σ<sub>j</sub> demanda em valor de j × E[(R − TTS<sub>ij</sub>)⁺], em dias de demanda da cadeia.

**Onde pôr o estoque.** Orçamento = valor de 5 dias do fluxo de cada estágio. A perda é convexa nos dias de estoque (E[(R − k)⁺] é convexa e decrescente; TTS é mínimo de somas, côncavo), e um LP com potenciais por estágio de demanda e 25 tangentes acha o ótimo; o LP dá o limite inferior e a perda exata da solução o superior, a menos de 2,7 % um do outro. Nas 30 cadeias de até 700 estágios:

| Comparação | Mediana | Faixa |
|---|---|---|
| Só nos estágios de demanda × uniforme | −30 % | |
| Ótimo × uniforme | −35 % | −21 % a −59 % |
| Ótimo × só nos estágios de demanda | −3,8 % | −0,2 % a −26 % |

Com mediana de recuperação de 7 dias, o ótimo corta 52 % sobre o uniforme; com 30 dias, 20 % (22 cadeias de até 260 estágios). Em 27 das 30 cadeias o ótimo põe a maior parte do valor nos estágios de demanda; nas cadeias 17, 26 e 28, a maior parte vai para estágios de pouco valor e muita exposição (fabricações intermediárias e transportes).

**Gasto × exposição.** Exposição = fração da demanda em valor que depende do estágio. Correlação de Spearman com o gasto anual (custo agregado × fluxo), por cadeia: mediana 0,64, negativa em 2 das 38. Dos 1.546 estágios no decil mais exposto de suas cadeias (empates incluídos), 250 estão na metade de menor gasto. 1.271 dos 11.414 estágios de suprimento sustentam sozinhos metade ou mais da demanda de sua cadeia.

---

## 3. #060 — kit com capacidade

Com s unidades e demanda D, a k-ésima unidade rende P(D ≥ k), não crescente: mochila côncava separável com pesos iguais, resolvida de forma ótima pela alocação marginal (Fox, 1966). Conferida contra programação dinâmica em 60 instâncias (diferença máxima 1e-14).

Distribuição por peça: binomial negativa pelos momentos. Treino 39 meses, teste 12, kit reposto ao mês.

| Capacidade | Marginal, 12 meses | Marginal, 39 meses | Mais vendidas (12 meses) |
|---|---|---|---|
| 500 | 20,2 % | 16,4 % | 14,9 % |
| 1.000 | 35,2 % | 27,8 % | 32,1 % |
| 2.000 | 55,8 % | 46,2 % | 53,9 % |
| 3.000 | 68,1 % | 59,2 % | 59,3 % |

Com 1.000 unidades, a regra marginal com 12 meses ganha 3,0 p.p. [1,6; 4,5] da regra simples (bootstrap pareado sobre as peças). Com os 39 meses, perde para a regra simples a partir de 750 unidades: a demanda média caiu de 1.335 (treino inteiro) para 1.181 (últimos 12 meses do treino) e 1.014 unidades por mês (teste). O previsto pelo modelo fica acima do realizado pela queda que continuou no teste.

---

## 4. #066 e #096 — vida de ferramenta

Vida até o critério de desgaste: VB tornado não decrescente por regressão isotônica e interpolado. Dois critérios, 0,30 e 0,45 mm, escolhidos como hipótese.

**Fatorial 2³ no log da vida** (modelo completo, 15 vidas, 7 graus de liberdade de erro puro), efeito do nível baixo ao alto:

| Termo | VB 0,30: vida × [IC 95 %], p | VB 0,45: vida ×, p |
|---|---|---|
| Profundidade 0,75 → 1,5 mm | 0,51 [0,40; 0,66], < 0,001 | 0,59, < 0,001 |
| Avanço 0,25 → 0,5 | 0,77 [0,60; 1,00], 0,049 | 0,74, 0,011 |
| Material 1 → 2 | 0,23 [0,18; 0,30], < 0,001 | 0,25, < 0,001 |
| Interações | nenhuma com p < 0,05 | nenhuma com p < 0,05 |

**Taylor estendida** T = K f<sup>−a</sup> d<sup>−b</sup>, K por material, expoentes comuns (VB 0,30): b = 0,98 [0,58; 1,37], a = 0,36 [−0,03; 0,75], vida no material 2 = 0,23 × a do material 1; desvio residual 0,24 no log (11 gl). Com VB 0,45: b = 0,77 [0,47; 1,08], a = 0,42 [0,11; 0,72].

**Recomendação (#096).** Volume por aresta ∝ profundidade × avanço × vida (velocidade e largura fixas no ensaio). O canto profundidade 1,5 mm × avanço 0,5 é o melhor com chance de 84 % no material 1 e 78 % no material 2 (20.000 sorteios t multivariados dos efeitos, VB 0,30). O IC de b inclui 1, valor a partir do qual aprofundar reduziria o volume por aresta. Estreitá-lo para ± 0,25 pede ≈ 31 ensaios até o fim de vida; para ± 0,1, ≈ 193 (fatorial balanceado com o σ do erro puro). Sem variar a velocidade, o ótimo econômico de Gilbert não pode ser calculado.

**Consumo (#066).** Processo de renovação com vidas lognormais, prazo de reposição de 2 semanas, 4.000 simulações por linha.

| Incerteza | Alto giro (aço, 1,5 × 0,5, 600 min/semana): média / desvio / quantil 95 % | Baixo giro (ferro fundido, 0,75 × 0,25, 90 min/semana) |
|---|---|---|
| Dispersão da vida | 234,9 / 3,7 / 241 | 3,2 / 0,6 / 4 |
| + erro da equação de Taylor | 237,1 / 29,6 / 288 | 3,2 / 0,7 / 4 |
| + carga semanal com CV 20 % | 235,2 / 44,1 / 316 | 3,3 / 0,8 / 5 |
| Poisson na mesma média | 234,9 / 15,3 / 260 | 3,2 / 1,8 / 6 |

Somar dezenas de vidas cancela a dispersão individual: o consumo é muito menos variável que um Poisson. O erro da equação (12 % na vida prevista do caso de alto giro) é comum a todas as semanas e não se dilui com volume; multiplica o desvio por oito.

---

## 5. Limites

- #010: tempo de recuperação, probabilidade igual de parada por estágio e orçamento de estoque são hipóteses; a recuperação é instantânea depois de R dias (sem rampa de capacidade); não há variação de demanda nem paradas simultâneas. As 8 cadeias com mais de 700 estágios ficam fora do LP.
- #060: todas as peças ocupam o mesmo espaço e têm o mesmo valor de atendimento; uma única divisão temporal.
- #066/#096: 15 vidas, um único ensaio, velocidade fixa; os expoentes valem só na faixa testada. A identificação dos materiais como ferro fundido e aço vem da descrição do ensaio, não dos arquivos. A carga semanal e seu CV são hipóteses.
