-- queries/cliente_produto.sql
-- Histórico de pedidos por cliente x produto x ano (todo SKU que cada cliente já pediu).
SELECT cod_cliente, cliente, cod_produto, produto, unidade, familia, representante,
       pais_cliente, ano, pedidos, qtde, ultimo_pedido
FROM fato_cliente_produto
