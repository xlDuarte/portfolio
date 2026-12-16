# Segurança fabril com relatos reais de lesão grave

Fase 9m do [plano científico](../PLANO-CIENTIFICO.md): projeto #012.

**Página:** [/cases/012/](https://gabriel-automotive-industrial-lab.vercel.app/cases/012/).

## Dados

**Fonte:** OSHA Severe Injury Reports, de 1/1/2015 a 30/11/2025, do Departamento do Trabalho dos EUA. É obra do governo dos EUA, em domínio público.

**Regra de comunicação:** desde 2015, todo empregador sob a OSHA federal deve comunicar em 24 horas cada internação, amputação ou perda de olho causada pelo trabalho (29 CFR 1904.39). Mortes seguem outro canal.

**Procedência:**

- **Cópia usada:** o site da OSHA não é acessível deste ambiente. O arquivo `January2015toNovember2025.csv` vem de uma cópia pública do download oficial, `elliotherrera/osha-severe-injury-reports` @ `066a466`.
  - Tamanho: 57.296.781 bytes.
  - SHA-256: `60a8c4a1…41c7`.
  - Blob git: `828df5ab…`.
- **Conferência cruzada:** uma cópia baixada por outra pessoa (`william-katelan/osha-severe-injury-sql-analysis` @ `1bf2c7e`, compactada, 57.403.269 bytes) tem o resultado abaixo.
  - Os mesmos 105.996 relatos e os mesmos IDs.
  - Fora 5 IDs que rotulam dois relatos diferentes nas duas cópias, todos os campos codificados são idênticos: data, empregador, endereço, NAICS, internados, amputação, inspeção, natureza, parte do corpo, evento e fonte.
  - As narrativas diferem só em quebras de linha (CRLF contra LF), o que explica a diferença de bytes.
- **Guarda:** o arquivo tem nomes de empregadores, endereços e narrativas. `scripts/fetch_osha.py` baixa e confere o hash, e nada disso é versionado. O site publica só agregados.

**Filtros:**

- Saem os 2.492 relatos de estados com plano estadual próprio (`FederalState` = 0), que não seguem a regra federal.
- Ficam 103.504 relatos; 34.102 são da indústria de transformação (NAICS 31–33).

**Codificação:** eventos, fontes, naturezas e partes do corpo seguem a OIICS. A versão 2.01 vale até 2023; a 3.0 aparece a partir de 2024, com títulos que começam com espaço. Os rankings de evento e fonte usam só 2015–2023. Máquina em movimento usa os mesmos conceitos nas duas versões:

- manutenção ou limpeza: 6411 e 652;
- operação normal: 6412 e 653.

**Código:**

- [`injuries/osha.py`](../../injuries/osha.py): leitura, chave de estabelecimento, primeiros relatos com censura, Kaplan–Meier e intervalo de Poisson exato.
- `scripts/build_injuries_9m.py`, que leva cerca de 6 s.
- Testes: `python -m unittest tests.test_injuries_9m`.

## O que fere

**Indústria contra os demais setores:**

| Medida | Indústria | Demais setores |
|---|---|---|
| Contato com objetos e equipamentos | 68 % | 35 % |
| Quedas | 16 % | 38 % (lideram) |
| Relatos com amputação | 45 % [44; 45] | 18 % |

Em 2015–2023, 49 % dos relatos da indústria atingem os dedos.

**Eventos mais comuns** (2015–2023), e os dois mais comuns são ficar preso em máquina em movimento:

| Evento | Parte dos relatos da indústria | Com amputação |
|---|---|---|
| Na operação normal | 16,4 % | 75 % |
| Na manutenção ou limpeza | 13,2 % | 74 % |

O segundo é o trabalho que o bloqueio e etiquetagem de energia (29 CFR 1910.147) deveria tornar seguro.

**Tendência:** a parcela de manutenção entre os acidentes com máquina subiu de 38 % em 2015 para 49 % em 2023, na mesma codificação. Os relatos não dizem se o motivo é risco, proteção da operação ou preenchimento.

## Repetição por estabelecimento

**Chave de estabelecimento:**

- nome do empregador sem pontuação e sem sufixos societários (INC, LLC, CORP…);
- os 12 primeiros caracteres do endereço, com abreviações padronizadas (STREET → ST, ROAD → RD…);
- CEP de 5 dígitos.

Variações restantes de grafia separam um mesmo local, o que reduz a repetição medida.

**Desenho:**

- **Primeiro relato:** o primeiro relato de cada estabelecimento até 30/11/2024, com pelo menos um ano de acompanhamento.
- **Evento:** outro relato do mesmo estabelecimento em outro dia.
- **Censura:** em 30/11/2025.
- **Curva:** 1 − Kaplan–Meier com faixas de Greenwood.

**Resultado:**

- Há 24.189 estabelecimentos industriais. 22 % deles têm mais de um relato e somam 45 % dos relatos.
- Repetição após o primeiro relato: 7,9 % em 1 ano, 12,9 % em 2 anos e 16,8 % em 3 anos.
- Em 2 anos, o segmento varia de 8,7 % (químicos) a 19,3 % (alimentos) e 19,2 % (metalurgia básica). A diferença mistura risco e tamanho da fábrica.

**Inspeção:** Cox com empates de Efron, ajustado por amputação, dois ou mais internados, contato com máquina, NAICS de 3 dígitos, ano e estado.

| Inspeção após o 1º relato | Razão de risco [IC 95 %] |
|---|---|
| Sem ajuste | 1,15 [1,09; 1,21] |
| Ajustada | 1,09 [1,02; 1,15] |

A inspeção não aparece associada a menos repetição, mas isso não identifica efeito causal:

- a OSHA escolhe onde inspecionar, inclusive pelo que o relato não mostra;
- uma empresa inspecionada pode passar a comunicar com mais rigor.

Separar os dois exigiria regra de seleção conhecida ou sorteio de inspeções.

## Calor

**Recorte:** eventos OIICS 531 e 5310–5312, exposição a calor ambiente.

**Resultado:**

- São 2.501 relatos; 80 % [78; 82] caem em junho, julho e agosto.
- 470 relatos (19 %) vêm da indústria.
- Por ano, o calor fica entre 1,9 % e 3,3 % dos relatos.

Sem temperatura para comparar, a série não diz se o calor no trabalho está aumentando.

## Limites

- **Sem denominador:** os relatos não têm horas trabalhadas nem número de empregados. Nada é taxa por trabalhador, e fábricas grandes repetem mais por terem mais gente exposta.
- **Cobertura:** o dever de comunicar não garante que tudo seja comunicado.
- **O que fica sintético:** clima organizacional e ergonomia não têm dado real aberto equivalente e seguem na demonstração sintética da página.
