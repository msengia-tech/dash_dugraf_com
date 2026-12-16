-- queries/pedidos_estoque.sql
-- Itens da carteira de pedidos em aberto com o código do produto, para cruzar com o estoque
-- (aba Estoque por vendedor). Mesma foto de pedidos.sql.
SELECT origem, nro_pedido, cod_cliente, cliente, pais_cliente, representante, segmento,
       familia, tipo, cod_produto, produto, unidade, qtde, qtde_aberta, carregado_em
FROM fato_pedidos
