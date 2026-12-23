# Compras de autopeças importadas por cidade

Fase 9w do [plano científico](../PLANO-CIENTIFICO.md): projeto #007.

**Página:** [/cases/007/](https://gabriel-automotive-industrial-lab.vercel.app/cases/007/).

**Dados:** Comex Stat, base municipal (MDIC/Secex), importações de 2015 a 2025 baixadas pela API oficial.

- **Conteúdo:** 598.158 registros por mês, município, país de origem e posição SH4, com valor FOB (US$) e peso.
- **Posições:** 4011 pneus novos, 8407 motores a gasolina ou flex, 8408 motores a diesel, 8409 partes de motores, 8511 ignição e partida, 8512 iluminação e sinalização, 8708 partes e acessórios de veículos.
- **Conferência:** nos 77 pares de posição e ano, a soma dos municípios é igual ao total da base nacional.
- **Versão fixada:** a Secex revisa meses passados, então a tabela fica em [`data/comexstat/`](../../data/comexstat/manifest.json), conferida por SHA-256.

**Código:** [`autoparts/sourcing.py`](../../autoparts/sourcing.py).

**Como gerar os dados do site:** `scripts/fetch_comexstat.py` e `scripts/build_sourcing_9w.py`.

**Testes:** `python -m unittest tests.test_sourcing_9w`.

## Medida

| Item | Definição |
|---|---|
| Linha | Município e posição SH4 |
| Relação | Linha e país de origem |
| Frequência | Meses do ano com importação na linha |
| Concentração | HHI das origens (0 a 1) por linha e ano; média ponderada pelo valor |
| Decomposição da China | Mudança da parte da China entre 2015 e 2025: dentro das linhas, entre linhas, entrada e saída. Soma exata |
| Duração | Do primeiro ao último mês de compra; acaba com 12 meses de silêncio observado, senão é censurada. Relações vistas em 2015 ficam fora |
| Regularidade | Coeficiente de variação dos quatro trimestres do ano seguinte; linhas de US$ 100 mil ou mais; efeitos fixos de posição × ano e de linha, erros agrupados por cidade |
| Modelo | Chance de 12 meses sem compra, com variáveis dos 12 meses anteriores e se a relação já existia no ano antes; relações com US$ 10 mil ou mais e 2 meses ou mais. Cortes de ajuste em janeiro de 2017–2022, teste em janeiro de 2023–2025; IC por reamostragem de cidades |

## Resultados

- **China:** de 10,6 % para 20,9 % do valor. Dos 10,3 pontos, 8,5 são mudança dentro das linhas, 1,3 entre linhas e 0,5 de linhas novas.
- **Frequência:** 24 % das linhas compram todos os meses e fazem 98 % do valor.
- **Concentração em 2025:** HHI de 0,09 no país e de 0,37 na média das linhas; 49 % das linhas têm uma só origem; 16 % do valor está em linhas com mais de 80 % de um só país.
- **Duração:** 51 % dos períodos de compra têm um único mês. Seguem ativas 36 % após 1 ano e 16 % após 5. Com US$ 50 mil ou mais no primeiro mês, 50 % passam de 1 ano.
- **Regularidade:** HHI de 0 para 1 soma 0,08 [0,03; 0,14] ao coeficiente de variação do ano seguinte na mesma linha (0,21 entre linhas diferentes).
- **Previsão de fim da relação** (6,1 % por ano, 0,9 % do valor):

  | Modelo | AUC [IC 95 %] | Brier |
  |---|---|---|
  | Só a frequência | 0,878 [0,860; 0,893] | 0,049 |
  | Logística | 0,910 [0,896; 0,923] | 0,044 |
  | Árvores | 0,907 [0,892; 0,919] | 0,044 |

  A logística supera a frequência em 0,032 [0,026; 0,039]. As árvores não superam a logística.

## Limites

- O município é o do domicílio fiscal do importador, não o da fábrica nem o do porto.
- Sem nomes de empresas, uma linha pode somar importadores e um país pode esconder fornecedores: o HHI é de origens.
- Compras nacionais não aparecem. Algumas posições incluem peças para usos não automotivos.
- Dólares correntes. As associações não provam causa.
