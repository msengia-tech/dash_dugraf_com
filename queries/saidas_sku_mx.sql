-- queries/saidas_sku_mx.sql
-- Saídas do México por SKU x cliente x mês (MxApp + JetAccess), montadas pela carga_mexico.py.
-- O México não tem código de cliente: cod_cliente = nome do cliente.
SELECT cod_produto, cod_cliente, cliente, segmento, ano, mes, qtde, nfs, ultima_saida, carregado_em
FROM fato_saida_sku_mx
