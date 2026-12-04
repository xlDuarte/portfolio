# Setup, causa-raiz de atrasos e rotas com dados reais

Fase 7c do [plano científico](../PLANO-CIENTIFICO.md). Projetos #016, #020 e #059; fecha a fase 7.

| Projeto | Dados | Página |
|---|---|---|
| #016 SMED / pit stop | 22.829 paradas cronometradas da F1, 1994–2026 (F1DB, CC BY 4.0, versionadas) | [/cases/016/](https://gabriel-automotive-industrial-lab.vercel.app/cases/016/) |
| #020 Causas-raiz de atrasos | 5.819.079 voos domésticos dos EUA em 2015 com causas e matrícula (BTS, domínio público, não versionados) | [/cases/020/](https://gabriel-automotive-industrial-lab.vercel.app/cases/020/) |
| #059 Rotas multicritério | Os mesmos voos, como rede de trechos | [/cases/recommendation/059/](https://gabriel-automotive-industrial-lab.vercel.app/cases/recommendation/059/) |

Código: [`operations/pitstops.py`](../../operations/pitstops.py), [`flights.py`](../../operations/flights.py), [`routes.py`](../../operations/routes.py). Dados do site: `python scripts/fetch_hf.py fetch flights2015` (uma vez, 144 MB) e `python scripts/build_operations_7c.py` (≈ 1 min, sementes fixas) → `site/data/operations-7c.json`. Navegador: [`frontend/science/operations7c.js`](../../frontend/science/operations7c.js). Testes: `python -m unittest tests.test_operations_7c` (os que leem os voos pulam sem os arquivos).

---

## 1. Procedência

**F1DB.** `github.com/f1db/f1db`, commit `39e0fde`, licença CC BY 4.0. `scripts/build_f1db_pitstops.py` lê os 621 `pit-stops.yml` com o `race.yml` de cada corrida e grava `data/f1db/pitstops.csv.gz`. O manifesto guarda o commit, o SHA-256 dos arquivos de origem concatenados e o do CSV. 22.831 paradas, 22.829 com tempo. O tempo é o de pit lane (entrada à saída), não o parado. O F1DB não documenta a origem dos tempos por temporada, e não há segunda fonte alcançável deste ambiente.

**BTS 2015.** Espelho `hsanchezp/us-dot-flight-delays-2015` no Hugging Face, fixado no commit `ef23b08` por `data/hf/flights2015.json`. O `flights.parquet` tem o mesmo SHA-256 (`4aaf9b4…`) na cópia `binayak777/us-dot-flight-delays-2015`. As duas cópias têm o mesmo cartão, então a conferência é de integridade, não de origem. As contagens batem com o conjunto do Kaggle (`usdot/flight-delays`): 5.819.079 voos, 89.884 cancelados, 15.187 desviados. Qualidade: os 486.165 voos de outubro trazem aeroportos em código numérico e ficam fora; 14.721 voos não têm matrícula.

---

## 2. #016 — a parada de box como setup

**Piso e excesso.** Piso da corrida = 10º percentil das paradas daquela corrida (pit lane no limite + parada bem feita); excesso = tempo − piso. Ficam fora 803 paradas com mais de 30 s de excesso (bandeira vermelha, carro recolhido).

| Medida | Resultado |
|---|---|
| Excesso mediano, 1994–2009 (com reabastecimento) | 1,86 s (IQR 0,65–3,61) |
| Excesso mediano, 2010–2025 (sem reabastecimento) | 0,80 s (IQR 0,25–1,88) |
| Queda anual do excesso mediano, 2011–2025 | −3,5 % [−4,5; −2,5] (reamostragem de corridas) |
| Variância do tempo de pit lane entre corridas, 2014–2025 | 51 % |
| Piso por circuito, 2014–2025 | de 18,6 s (Melbourne) a 30,0 s (Paul Ricard) |
| Paradas com mais de 3 s de excesso / fatia do tempo perdido | 18 % / 72 % |
| Persistência ano a ano (Spearman, 100 pares equipe × temporada) | excesso mediano 0,67; fração acima de 3 s 0,18 (p = 0,08) |

Antes de 2010 parte do excesso era combustível, uma decisão de estratégia; a comparação entre eras mostra o efeito de tirar uma atividade da parada, não só o trabalho da equipe.

**PERT (tempos hipotéticos).** Macacos em paralelo → quatro cantos em paralelo (pistola, roda sai, roda entra, pistola) → macacos descem → liberação; tempos de três pontos em beta-PERT, 200.000 simulações. O PERT clássico prevê 2,25 s; a simulação dá 2,44 s, porque a parada espera o canto mais lento. Com cada tarefa dos cantos 0,05 s mais rápida, os dois concordam (−0,20 s). Cortando pela metade a cauda lenta de cada tarefa, o PERT promete −0,11 s e a simulação entrega −0,17 s. Na rede simulada, 90 % das paradas cabem em 0,47 s; na pista, o 95º percentil do excesso é 8,4 s. A cauda real é outro tipo de evento.

---

## 3. #020 — causa-raiz e riscos competitivos

**Encadeamento.** Voos ordenados por matrícula, dia e partida programada em UTC (fuso do estado do aeroporto, com exceções nos estados de dois fusos). Em 98,2 % dos pares seguidos da mesma aeronave no mesmo dia, o segundo sai de onde o primeiro pousou.

**Redistribuição.** Os minutos de "aeronave atrasada" de um voo são divididos nas proporções das causas-raiz do voo anterior (já resolvidas); sem voo anterior com causas registradas, ficam "sem origem registrada". O total de minutos se conserva (teste).

| Causa | Registrado pela BTS | Causa-raiz |
|---|---|---|
| Companhia | 32,0 % | 46,4 % |
| Sistema aéreo (NAS) | 22,8 % | 34,2 % |
| Clima | 5,0 % | 7,6 % |
| Segurança | 0,1 % | 0,2 % |
| Aeronave atrasada / sem origem registrada | 40,1 % | 11,6 % |

Conferências: 498.919 dos 529.110 voos com minutos herdados têm o voo anterior encadeado; desses, 93,6 % seguem um voo que pousou atrasado e 90,2 % herdaram no máximo o atraso daquele voo. A fração herdada cresce de 4 % às 5 h para 51 % às 20 h.

**Riscos competitivos.** 1.250.071 dias de aeronave; evento = primeiro voo do dia com problema próprio (cancelado, desviado, ou 15+ min de atraso com minutos de causa própria), pela causa dominante; censura na última partida; tempos acima de 18 h censurados. Aalen–Johansen sobre contagens em faixas de 15 min (igual ao estimador exato, por teste), intervalos por reamostragem de dias. Em 12 h desde a primeira partida: companhia 20,2 %, NAS 18,8 %, clima 3,2 %, desvio 0,9 %, segurança 0,1 %; em 18 h, 31,7 %, 26,0 %, 4,4 %. Por estação, clima em 12 h: 4,9 % no inverno, 2,8 % no verão.

---

## 4. #059 — fronteira de Pareto de rotas

Trechos companhia × origem × destino com ao menos 200 voos no ano (5.672) ou 60 na estação. Critérios aditivos: minutos planejados e −log da chance de sucesso. Conexão só na mesma companhia, no máximo uma, com 75 min planejados e tolerância de 40 min de atraso do primeiro trecho (hipótese); a chegada soma o risco do último trecho pousar 15 min ou mais depois do planejado.

**Algoritmo.** Martins (1984): rótulos vetoriais retirados em ordem lexicográfica; um rótulo cai quando outro do mesmo estado o domina. O estado inclui o trecho de chegada, porque o risco da conexão depende dele. Igual à enumeração completa em 300 mercados sorteados.

**Independência dos trechos, testada.** 461.695 pares reais de voos da mesma companhia, no mesmo dia, com 45 a 180 min entre chegada e saída programadas, em 477 itinerários; previsão com a distribuição de cada trecho no mesmo mês. Previsto 79,6 %, observado 79,8 %. Por decil, de 60,9 % previsto e 61,7 % observado até 91,8 % e 91,5 %. Inverno: 76,6 % e 77,5 %.

**Resultado.** Nos seis mercados mostrados, a rota mais confiável da fronteira tem conexão: a folga absorve o atraso do primeiro trecho. A fronteira dá o preço da confiabilidade em horas. As tarifas não estão nos dados públicos.

---

## 5. Limites

- #016: tempo de pit lane, não tempo parado; o excesso acima de 3 s junta erro, espera do companheiro e punição cumprida, que os dados não separam. Os tempos do PERT são hipóteses.
- #020: são voos de passageiros; as causas são declaradas pelas companhias, e "NAS" junta tráfego, clima não extremo e aeroporto. A redistribuição supõe que o atraso herdado tem a composição do voo anterior. O fuso por estado erra até uma hora em alguns trechos.
- #059: sem preço, frequência ou capacidade; só conexões na mesma companhia; tempos de conexão fixos.
