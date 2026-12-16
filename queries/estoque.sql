-- queries/estoque.sql
-- Estoque disponível para faturar por produto e depósito (foto da última carga do Senior).
SELECT cod_produto, produto, deposito, cod_origem, familia, tipo, unidade,
       qtde_estoque, qtde_reserva, qtde_bloqueada, disponivel, carregado_em
FROM fato_estoque
