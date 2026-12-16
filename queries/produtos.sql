-- queries/produtos.sql
-- Cadastro dos produtos acabados (medidas e Bobina Ideal = E075PRO.CodRef), foto da última carga.
SELECT cod_produto, produto, unidade, cod_origem, familia, tipo, modelo,
       largura, comprimento, espessura, bobina_ideal, desc_bobina_ideal
FROM dim_produto
