# Alarmes de ataque num sistema de controle industrial: HAI 21.03

Fase 9r do [plano científico](../PLANO-CIENTIFICO.md): projeto #035.

**Página:** [/cases/classification/035/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/035/).

**Dados:** HAI 21.03 (HIL-based Augmented ICS), do ETRI e do NSR (Coreia do Sul), sob licença CC BY-SA 4.0.

- **Planta:** caldeira em DCS Emerson Ovation (P1), turbina em DCS GE Mark VIe (P2), circuito de tratamento de água FESTO (P3) e simulador de usina ligado em malha (P4). São 79 variáveis registradas a 1 Hz; o relatório técnico diz 78 (ver a auditoria do catálogo em [TAGAUDIT.md](TAGAUDIT.md)).
- **Arquivos:** 3 normais com 256 h e 5 de ataque com 112 h.
- **Ataques:** 50, sendo 25 simples (testes 1–2) e 25 combinações de dois ataques simples (testes 3–5).
- **Cópia usada:** repositório oficial `icsdataset/hai`, fixado no commit `2a814ce` ([`data/hai/manifest.json`](../../data/hai/manifest.json)). A lista de arquivos com SHA-256 é conferida por `scripts/fetch_git_dataset.py hai`.
- **Tabela de ataques:** transcrita do relatório técnico, pp. 36–38, em [`data/hai/attacks.json`](../../data/hai/attacks.json).

Os 187 MB comprimidos não são versionados; o site publica agregados.

**Código:** [`otsec/detect.py`](../../otsec/detect.py):

- episódios de alarme;
- detectores de limites e de erro PCA;
- avaliação por ataque e por segundo;
- calibração do limiar por orçamento de alarmes falsos.

**Como gerar os dados do site:** `scripts/build_otsec_9r.py`, que leva cerca de 40 s.

**Testes:** `python -m unittest tests.test_otsec_9r`.

## Procedência e conferência

O Kaggle, outra cópia oficial, não é alcançável daqui. A conferência foi feita contra a documentação dos autores:

| Item | Resultado |
|---|---|
| Linhas e horas por arquivo | Batem com o README para os testes 1–5 e os treinos 1–2. O treino 3 tem 133 h contínuas; a tabela do README diz 229 h. |
| Lacunas de tempo | Nenhuma em nenhum arquivo, todos a 1 s. |
| 50 ataques contra o relatório | Arquivo, ordem, horário de início e duração batem um a um, com duas exceções: o A209 tem 199 s nos rótulos e 159 s no relatório, e o A512 começa às 11:20, e não às 11:21. |
| Licença | O README diz CC BY-SA 4.0; o bloco schema.org do mesmo README diz CC BY 4.0. Vale a mais restritiva. |

## Medida

| Item | Definição |
|---|---|
| Ajuste dos detectores | Treinos 1 e 3 (193 h normais); 57 das 79 variáveis variam e são padronizadas |
| Limiar | O menor que dá no máximo 1 alarme falso por dia no treino 2 (63 h normais, separado) |
| Alarme | Segundos acima do limiar, unidos quando separados por menos de 60 s |
| Ataque detectado | Um alarme começa entre o início do ataque e 60 s depois do fim. Alarme já ligado antes não conta. |
| Alarme falso | Alarme formado pelos segundos fora de todas as janelas [início, fim + 60 s] |
| Limites | Maior excursão de qualquer variável fora da faixa do treino, em desvios-padrão (alarme de alto e baixo do DCS) |
| Erro PCA | Estatística Q (Jackson e Mudholkar, 1979) de um modelo PCA com 30 componentes, 99 % da variância |
| Erro PCA, 30 s | Média móvel do erro PCA, só com o passado |
| F1 ajustado por ponto | O ataque inteiro conta como acerto quando um segundo dele dispara; mostrado só para comparação (Kim et al., AAAI 2022) |

## Resultados

**Com o orçamento de 1 alarme falso por dia** (testes 1–5: 112 h, 50 ataques):

| Detector | Ataques [IC 95 %] | Alarmes falsos por dia | Tempo em alarme falso | Mediana até o alarme | Precisão por segundo | F1 por segundo |
|---|---|---|---|---|---|---|
| Limites | 38 [63 %; 86 %] | 2,9 | 2,78 % | 22 s | 29 % | 0,37 |
| Erro PCA | 34 [54 %; 79 %] | 1,6 | 0,01 % | 31 s | 85 % | 0,40 |
| Erro PCA, 30 s | **42** [71 %; 92 %] | 2,4 | 0,08 % | 26 s | 78 % | 0,66 |

**Limiar escolhido no próprio teste** (como costuma ser publicado):

| Escore | Melhor F1 por segundo | Melhor F1 ajustado por ponto |
|---|---|---|
| Limites | 0,57 | 0,86 |
| Erro PCA | 0,69 | 0,91 |
| Erro PCA, 30 s | 0,68 | 0,87 |
| Aleatório | 0,04 | 0,73 |

**Por tipo de ataque** (erro PCA, 30 s):

| Tipo | Detectados |
|---|---|
| Só altera set point ou saída | 25/31 |
| Também falsifica a medição na IHM | 17/19 |
| Ataque curto | 8/10 |
| Simples | 20/25 |
| Combinados | 22/25 |
| Caldeira (P1) | 30/34 |
| Turbina (P2) | 20/22 |
| Água (P3) | 5/8 |

Escaparam A205, A214, A215, A219, A220, A301, A506 e A509.

**Supervisionado contra sem rótulos:** um classificador de árvores com gradiente foi treinado com os ataques simples (testes 1–2) e segundos normais. As variáveis são as padronizadas, os resíduos PCA e o erro PCA de 30 s. Ele foi testado nos ataques combinados (testes 3–5), com o mesmo orçamento de alarmes.

| | Ataques | Alarmes falsos por dia | F1 por segundo |
|---|---|---|---|
| Supervisionado, ataques do treino | 25/25 | 0,0 | 0,97 |
| Supervisionado, ataques combinados novos | 21/25 | 4,8 | 0,65 |
| Erro PCA, 30 s, ataques combinados | 22/25 | 2,6 | 0,73 |

## Leitura

1. **O orçamento prometido não se cumpre.** Calibrado para 1 alarme falso por dia em dias do fim de julho e início de agosto, o detector deu 2,4 por dia nos dias de teste. Apertar o limiar não baixa de cerca de 1,8 por dia: a diferença entre dias de operação é o piso, não o limiar. Um centro de operações industrial precisa recalibrar e acompanhar a taxa de alarmes, não confiar no número do projeto.
2. **Alarmes de limite por variável ficam presos.** Uma variável fora da faixa histórica por horas não indica ataque, e mascara o próximo.
3. **A coerência entre variáveis vale mais que o nível de cada uma.** O erro PCA pegou 17 de 19 ataques que falsificam a tela do operador, porque a falsificação quebra a física entre as medições. É uma leitura coerente com o método, não uma prova: os intervalos se sobrepõem.
4. **O F1 ajustado por ponto não serve para comparar detectores.** Um escore aleatório chega a 0,73.
5. **Rótulos de ataques passados não deram vantagem contra combinações novas.** O desempenho perfeito dentro da amostra é ilusão.

## Limites

- **Banco de testes de laboratório.** Os ataques foram roteirizados pelos próprios autores; um atacante real escolhe o momento e o alvo.
- **Amostra pequena.** São 50 ataques, e os intervalos por tipo são largos.
- **Arquivos normais e de ataque em datas diferentes.** Parte dos alarmes falsos vem da diferença entre dias, o que também aconteceria em operação.
- **Só dados de processo.** Não há tráfego de rede nem registros de controlador; um centro de operações de segurança combina essas fontes.

## Referências

- Shin, H.-K., Lee, W., Yun, J.-H., Min, B.-G. (2021). Two ICS security datasets and anomaly detection contest on the HIL-based augmented ICS testbed. *CSET '21*, ACM. doi:10.1145/3474718.3474719.
- Jackson, J. E., Mudholkar, G. S. (1979). Control procedures for residuals associated with principal component analysis. *Technometrics* 21(3).
- Kim, S., Choi, K., Choi, H.-S., Lee, B., Yoon, S. (2022). Towards a rigorous evaluation of time-series anomaly detection. *AAAI* 36(7).
- ANSI/ISA-18.2-2016, *Management of Alarm Systems for the Process Industries*.
