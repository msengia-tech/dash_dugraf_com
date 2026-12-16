-- queries/saidas_sku.sql
-- Saídas (vendas faturadas) por produto x cliente x mês, de 1º de janeiro de 2 anos atrás até hoje.
SELECT cod_produto, cod_cliente, cliente, segmento, ano, mes, qtde, nfs, ultima_saida, carregado_em
FROM fato_saida_sku
