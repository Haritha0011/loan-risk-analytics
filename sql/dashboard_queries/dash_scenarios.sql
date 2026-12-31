SELECT * FROM UNNEST([
  STRUCT('Best' AS scenario, 9.95 AS lending_billions, 0.66 AS losses_billions, 1.38 AS profit_billions, 8.8 AS return_pct),
  ('Base', 7.65, 0.68, 0.89, 7.4),
  ('Worst', 6.12, 0.81, 0.44, 4.6)
])
