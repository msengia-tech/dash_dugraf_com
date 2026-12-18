-- queries/vendas.sql
-- Lê a visão unificada do banco novo (Brasil + México).
-- A visão ainda será criada; as colunas abaixo são o "contrato" com o painel.
-- NFs e clientes a ignorar ficam na tabela ajuste_exclusao, não no código.
SELECT
  v.origem, v.filial, v.nota_fiscal, v.emissao,
  v.cliente, v.pais_cliente, v.representante, v.segmento,
  v.familia, v.tipo, v.produto,
  v.qtde, v.unidade, v.m2,
  v.valor_usd, v.valor_brl, v.cod_cliente
FROM vw_vendas_painel v
WHERE v.emissao >= DATE '2017-01-01'
  AND NOT EXISTS (
    SELECT 1 FROM ajuste_exclusao a
    WHERE (a.nota_fiscal = v.nota_fiscal AND a.origem = v.origem)
       OR (a.cliente = v.cliente AND a.nota_fiscal IS NULL)
  )
ORDER BY v.emissao;
