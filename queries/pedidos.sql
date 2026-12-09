-- queries/pedidos.sql
-- Carteira de pedidos em aberto (foto da última carga). Regra da aba db_pedidos:
-- SitPed <= 2, CodFin = 1, sem clientes Dugraf (aplicada na carga).
SELECT origem, nro_pedido, filial, emissao_pedido, data_entrega, sit_pedido,
       cliente, pais_cliente, representante, segmento, familia, tipo, produto,
       qtde, m2, valor_brl, valor_usd, carregado_em
FROM fato_pedidos
