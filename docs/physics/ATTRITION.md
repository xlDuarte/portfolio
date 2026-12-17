# Pedidos de demissão no chão de fábrica e em TI: serviço federal dos EUA

Fase 9q do [plano científico](../PLANO-CIENTIFICO.md): projeto #034.

**Página:** [/cases/classification/034/](https://gabriel-automotive-industrial-lab.vercel.app/cases/classification/034/).

**Dados:** liberação pública do EHRI, a base de pessoal do OPM (Office of Personnel Management), em domínio público:

- retratos do quadro em 30 de setembro de 2016 a 2025 (10 arquivos);
- ações de desligamento de outubro de 2016 a setembro de 2026 (120 arquivos mensais);
- sempre a última revisão publicada de cada mês, num total de 808 MB;
- manifesto `data/hf/opm-ehri.json`, fixado no commit `ac63166` do espelho `impactproject/opm-ehri-data`, com SHA-256 por arquivo.

Os registros são só baixados. O site publica agregados de grupos com pelo menos 10 pessoas.

**Código:** [`attrition/cells.py`](../../attrition/cells.py):

- população;
- grupos de ocupação;
- recuo do tempo de casa;
- células;
- desenho do modelo;
- métricas.

**Como gerar os dados do site:** `scripts/build_attrition_9q.py`, que leva cerca de 50 s.

**Testes:** `python -m unittest tests.test_attrition_9q`.

## Procedência e conferência cruzada

- **Integridade:** os 130 arquivos batem com o SHA-256 do objeto LFS no commit fixado.
- **Revisões:** o espelho não tem cartão de dataset e guarda cada liberação mensal em até cinco revisões (`_v1` a `_v5`). O OPM republica os meses com correções. O build usa a última revisão.
- **Conferência com outra cópia:** o retrato de fevereiro de 2026 foi comparado com `drb348/opm-fedscope-employment-202602`.
  - Esse espelho é independente e veio da liberação de maio de 2026.
  - Contra a revisão `_v1` do nosso espelho, as 2.028.138 linhas coincidem como multiconjunto em órgão, série, plano de salário, grau, faixa de idade, tempo de casa, estado, estabilidade, jornada e chefia.
  - A única diferença: 1.248 registros com plano de salário "NA", que um espelho leu como ausente.
  - A revisão `_v3`, posterior, tem 837 linhas a menos e tempo de casa recalculado em 49 mil registros. As revisões são do próprio OPM, não erro de cópia.
- **Qualidade:**
  - 1.526 pedidos de demissão têm tempo de casa impossível (valores como 124,7) e ficam de fora.
  - 22 pedidos de demissão caem em células ausentes do retrato.
  - Ações lançadas até 24 meses depois do efeito; 1,7 % chegam com mais de três meses de atraso.

## Medida

| Item | Definição |
|---|---|
| População | Servidores efetivos (grupos de estabilidade 1 e 2) em tempo integral |
| Expostos | Retrato de 30 de setembro do ano fiscal anterior |
| Evento | Ação de desligamento da categoria QUIT (pedido de demissão) com efeito no ano fiscal (outubro a setembro) |
| Tempo de casa no início | Tempo de casa na saída − (meses desde 30 de setembro) / 12. Negativo = contratado durante o ano, fora do cálculo (72.261 pedidos de demissão) |
| Célula | Grupo × tempo de casa (7 faixas) × idade (5 faixas) × órgão (Defesa, VA, demais) × chefia × veterano |
| Grupos | Ofícios industriais: famílias 25–28, 31, 33, 34, 36–38, 40–48, 53, 54, 58, 65, 66, 82, 86 e 88 do sistema federal de salários. Operação e serviço: 35, 39, 50, 52, 57, 69, 70, 73, 74, 76 e 99. TI: série 2210. Técnicos: 0802, 0856 e 0895. Demais |

A classe "operário" do OPM coincide exatamente com as séries de 2500 a 9999 nos retratos. Nas ações de desligamento a categoria de ocupação falta em boa parte dos registros (80 % em setembro de 2024), por isso o grupo sai do código da série, que está sempre preenchido.

**Total:** 19,4 milhões de pessoas-ano (FY2017–2026), 543.549 pedidos de demissão e 16.386 células.

## Resultados

**Taxa anual de pedidos de demissão, %:**

| Grupo | 2017 | 2019 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|
| Ofícios industriais | 2,09 | 2,71 | 2,93 | 4,61 | 3,65 | 3,17 | 3,48 | 2,52 |
| Operação e serviço | 3,49 | 4,13 | 4,76 | 5,85 | 4,81 | 4,05 | 4,65 | 4,08 |
| TI (2210) | 1,56 | 1,83 | 1,69 | 2,81 | 1,81 | 1,46 | 5,10 | 1,99 |
| Técnicos | 0,96 | 1,13 | 1,34 | 2,20 | 1,57 | 1,30 | 2,76 | 1,56 |
| Demais | 2,19 | 2,40 | 2,45 | 3,37 | 2,52 | 2,22 | 5,38 | 2,77 |

**Por tempo de casa no início do ano, FY2017–2024, %:**

| Grupo | <1 | 1–2 | 2–3 | 3–5 | 5–10 | 10–20 | 20+ |
|---|---|---|---|---|---|---|---|
| Ofícios industriais | 6,9 | 5,7 | 5,1 | 4,4 | 3,2 | 1,5 | 0,5 |
| Operação e serviço | 11,0 | 8,0 | 7,2 | 5,8 | 3,9 | 1,6 | 0,5 |
| TI | 4,8 | 4,7 | 4,0 | 3,3 | 2,2 | 1,1 | 0,3 |
| Técnicos | 4,3 | 3,5 | 3,1 | 2,4 | 1,7 | 0,8 | 0,2 |
| Demais | 8,8 | 6,4 | 5,2 | 4,1 | 2,7 | 1,1 | 0,3 |

**Razões de taxa** (Poisson com efeito de ano, FY2017–2024; IC corrigido pela sobredispersão, φ = 3,7):

| Fator | Razão [IC 95 %] |
|---|---|
| Ofícios industriais (contra demais) | 0,90 [0,88; 0,93] |
| Operação e serviço | 1,30 [1,27; 1,34] |
| TI | 0,78 [0,75; 0,81] |
| Técnicos | 0,55 [0,51; 0,59] |
| <1 ano de casa (contra 10–20) | 5,99 [5,85; 6,12] |
| 1–2 / 2–3 / 3–5 / 5–10 anos | 4,40 / 3,67 / 3,01 / 2,12 |
| 20+ anos | 0,34 |
| Idade <25 / 25–34 (contra 35–44) | 1,30 / 1,17 |
| Idade 45–54 / 55+ | 0,82 / 0,62 |
| Defesa / VA (contra demais órgãos) | 1,31 / 1,28 |
| Supervisor | 0,94 |
| Veterano militar | 1,18 |

A taxa bruta dos ofícios industriais é maior que a das demais ocupações: 2,97 % contra 2,43 % ao ano. Comparando pessoas de mesmo tempo de casa, idade e órgão, ela fica 10 % menor. O excesso bruto é composição: mais gente nova e concentração na Defesa.

**Ano fiscal 2025:** o OPM marca num campo próprio as saídas do programa de demissão voluntária diferida.

| Grupo | Taxa em 2024 | Taxa em 2025 | Pelo programa | Parte do programa |
|---|---|---|---|---|
| Ofícios industriais | 3,2 % | 3,5 % | 0,7 % | 21 % |
| Operação e serviço | 4,1 % | 4,6 % | 0,6 % | 13 % |
| TI | 1,5 % | 5,1 % | 3,3 % | 64 % |
| Técnicos | 1,3 % | 2,8 % | 1,7 % | 60 % |
| Demais | 2,2 % | 5,4 % | 2,6 % | 48 % |

A adesão por pedido de demissão seguiu o padrão de tempo de casa: 8,0 % no primeiro ano contra 0,2 % com 20 anos ou mais. As adesões por aposentadoria não entram nesta medida.

**Previsão fora do tempo:** cada ano previsto pelos três anteriores. A variação explicada é a fração do desvio de Poisson eliminada em relação à taxa geral do ano anterior.

| Ano | Taxa do grupo | Poisson | Árvores | Observado ÷ previsto | Pedidos nos 10 % de maior risco |
|---|---|---|---|---|---|
| 2020 | 3,1 % | 83 % | 88 % | 0,82 | 32 % |
| 2021 | 2,8 % | 87 % | 91 % | 1,21 | 33 % |
| 2022 | 1,7 % | 82 % | 86 % | 1,40 | 31 % |
| 2023 | 3,1 % | 80 % | 85 % | 0,74 | 32 % |
| 2024 | 3,5 % | 84 % | 90 % | 0,83 | 32 % |
| 2025 | −2,9 % | 44 % | 47 % | 2,30 | 26 % |
| 2026 | −0,4 % | 47 % | 49 % | 0,58 | 22 % |

- **Árvores contra Poisson:** em 2020–2024 as árvores eliminam 5,0 pontos a mais [4,2; 5,8], pelo intervalo de 400 reamostragens de células.
- **Topo do risco em 2024:** os 10 % do quadro com maior risco previsto (211 mil pessoas) concentraram 32 % dos pedidos de demissão. Nesse grupo, 98 % tinham menos de três anos de casa e 56 % menos de 35 anos.
- **Previsto contra observado nesse topo:** taxa prevista de 8,8 %, observada de 6,9 %. É o erro de nível do ano, não de ordem.

## Leitura

1. **O tempo de casa é o fator dominante** em todos os grupos. O risco do primeiro ano é 6 vezes o de 10–20 anos, depois de ajustar idade, órgão e ocupação.
2. **O chão de fábrica federal perde mais gente porque é mais novo e está na Defesa,** não por causa do ofício. Programas de retenção que não olham o tempo de casa atacam o alvo errado.
3. **A estrutura se repete de um ano para outro; o nível, não.** Entre 2020 e 2024 a razão entre observado e previsto variou de 0,74 a 1,40, porque o modelo não vê o mercado de trabalho. Um planejamento de reposição precisa de cenários de nível, por exemplo com a taxa de pedidos de demissão do JOLTS, e não de uma previsão pontual.
4. **Choques de política quebram também a estrutura.** O programa de 2025 atingiu TI e escritórios muito mais que os ofícios.

## Limites

- **Só o pedido de demissão registrado,** sem motivo. Transferências entre órgãos e aposentadorias são outros eventos.
- **Idade em faixas de cinco anos,** sem recuo para o início do ano. Mudanças de ocupação ou chefia durante o ano trocam a célula.
- **Ano fiscal de 2026 um pouco subestimado** pelos lançamentos atrasados.
- **Recém-contratados no ano ficam de fora do denominador e do numerador.** A taxa do primeiro ano vale para quem estava no quadro em 30 de setembro com menos de 12 meses.
- **Serviço público com estabilidade e aposentadoria próprias.** O nível não se transfere para uma fábrica privada; o padrão por tempo de casa é o mesmo da literatura de rotatividade.

## Referências

- U.S. Office of Personnel Management, *EHRI public data release* (data.opm.gov).
- OPM, *Handbook of Blue Collar Occupational Families and Series*.
- McCullagh, P., Nelder, J. (1989). *Generalized Linear Models*, 2.ª ed., cap. 6 (dados de contagem e sobredispersão).
- Griffeth, R., Hom, P., Gaertner, S. (2000). A meta-analysis of antecedents and correlates of employee turnover. *Journal of Management* 26(3).
