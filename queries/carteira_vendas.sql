-- queries/carteira_vendas.sql
-- Vendas do Brasil de um período (o ano e os 2 anteriores), para o Analítico de Carteira (R$ com IPI, devoluções já negativas).
-- Mesmas exclusões de vendas.sql. :ini e :fim = 1º de janeiro de 2 anos antes e do ano seguinte.
SELECT v.cod_cliente, v.cliente, v.emissao, v.nota_fiscal, v.familia, v.valor_brl, v.valor_usd
FROM vw_vendas_painel v
WHERE v.origem = 'BRASIL'
  AND v.emissao >= CAST(:ini AS date)
  AND v.emissao <  CAST(:fim AS date)
  AND NOT EXISTS (
    SELECT 1 FROM ajuste_exclusao a
    WHERE (a.nota_fiscal = v.nota_fiscal AND a.origem = v.origem)
       OR (a.cliente = v.cliente AND a.nota_fiscal IS NULL)
  )
