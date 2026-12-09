-- Exceções que o Senior NÃO resolve sozinho (não passam por NF de devolução/estorno).
-- Todas as outras canceladas/devolvidas da lista antiga já são descontadas
-- automaticamente pela carga (tabela E440IPC).
-- Rode UMA vez no Neon (SQL Editor). Nova exceção: inserir uma linha igual a estas.
INSERT INTO ajuste_exclusao (origem, nota_fiscal, motivo) VALUES
  ('BRASIL', '1-EP-342',  'NF venda de ativo (Jeep)'),
  ('BRASIL', '2-EP-1680', 'Venda de sucata. E-mail Renata em 20/07/2026'),
  ('BRASIL', '2-EP-1204', 'E-mail Bruna em 22/06/2026 (sem NF de estorno no Senior)');
