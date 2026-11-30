> **Atualização científica (fase 5b):** pluma gaussiana (Pasquill–Gifford, Briggs) dirigida por 4 anos de tempo horário real de Taubaté (INMET A728) para uma chaminé hipotética: campo de concentração anual, pior média de 24 h e emissão máxima compatível com os valores-guia da OMS (27 g/s de MP10, sem fundo). Método em [docs/physics/THERMAL.md](../../../docs/physics/THERMAL.md).

> **Relevo e inversões (AERMOD):** a mesma chaminé roda no AERMOD 26135 da EPA, compilado do código-fonte e validado contra o caso-exemplo da EPA, que sai idêntico. Entram o AERMET com o tempo de Taubaté de 2023, a nebulosidade da ERA5 e a sondagem 83779, e o AERMAP com o relevo SRTM. O relevo leva o percentil 99 de 24 h a 1,7× e o desloca para 3,5 km, numa encosta acima da boca da chaminé, nas noites estáveis. A emissão compatível com a OMS cai para 18,6 g/s. Seção 6 do mesmo documento.

# #69 — Industrial ESG Emissions Forecasting

**Status:** motor de previsão executável; observações são 100% sintéticas, métricas não constituem acurácia de produção.

## Escopo concluído
Emissões industriais simuladas, não medições auditadas. Unidade alvo: **tCO2e/week**. Série determinística, semanal, com 240 registros; controles para valores negativos, buracos e duplicidades temporais e limite de 100% para ocupação (#067).

**Técnica:** Statsmodels ETS (tendência, sazonalidade semanal de período 13), Prophet (com sazonalidade anual), NumPy/Pandas, gráficos Plotly e baseline sazonal ingênuo. Backtest expanding-window em 168, 192, 216 observações e 8 semanas por origem; holdout intocado de 8 semanas finais. Seleção de baseline ou ETS pelo MAE da validação e avaliação adicional do Prophet sem selecionar pelo teste. Inclui MAE, RMSE, WAPE, MAPE e sMAPE e cálculo descritivo de cobertura de intervalos.

## Executar
```bash
python -m pip install -r requirements/timeseries.txt
python projetos/07-timeseries/069-industrial-esg-emissions-forecasting/main.py --save
python projetos/07-timeseries/069-industrial-esg-emissions-forecasting/main.py --future --save
python -m unittest discover -s tests -p test_timeseries_batch.py -v
```

**Arquivos:** dados `timeseries_batch/data/69.csv`, relatório `timeseries_batch/reports/69.json`, previsões `timeseries_batch/reports/69_predictions.csv`, futuro `timeseries_batch/reports/69_future.json`, gráfico `timeseries_batch/figures/69.html` (Plotly offline).

**Limitações:** gerador artificial, ausência de dados autorizados reais, benchmarking de produção, atualizações de fonte, auditoria ESG, APIs climáticas ou cambiais; uso depende de validação e controles do domínio.
