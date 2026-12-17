-- queries/estoque_foto.sql
-- Fotos do estoque por depósito x produto x lote, com CMC e dias sem movimentação (aba Gestão de estoque).
-- Só as últimas :n_fotos datas (a tela mostra a foto atual e a evolução das anteriores).
SELECT data_foto, deposito, cod_produto, produto, cod_origem, origem, familia, tipo, nacional_importado,
       unidade, lote, largura, comprimento, qtde, m2, cmc, valor, ultima_entrada, ultima_saida, dias_sem_mov,
       COALESCE(qtde_reservada, 0) AS qtde_reservada, COALESCE(valor_reservado, 0) AS valor_reservado
FROM fato_estoque_foto
WHERE data_foto IN (SELECT DISTINCT data_foto FROM fato_estoque_foto ORDER BY data_foto DESC LIMIT :n_fotos)
