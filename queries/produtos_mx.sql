-- queries/produtos_mx.sql
-- Cadastro dos SKUs do México (catálogo do JetAccess), gravado pela carga_mexico.py.
-- Medidas e espessura tiradas da descrição; Modelo e Bobina Ideal não existem no JetAccess (vazios).
-- m2_un = m² de 1 unidade quando a descrição não tem as duas medidas (média das vendas do SKU).
SELECT cod_produto, produto, unidade, cod_origem, familia, tipo, modelo,
       largura, comprimento, espessura, bobina_ideal, desc_bobina_ideal, m2_un
FROM dim_produto_mx
