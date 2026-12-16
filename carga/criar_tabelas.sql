-- Rode UMA vez no banco do painel (Neon > SQL Editor > colar > Run).
-- Cria as tabelas, a visão que o painel lê e o usuário só-leitura do Streamlit.

CREATE TABLE IF NOT EXISTS fato_vendas (
    origem         text        NOT NULL,   -- BRASIL / MEXICO (quem fatura)
    sistema_fonte  text        NOT NULL,   -- SENIOR / SII / MXAPP / JETACCESS
    chave_item     text        NOT NULL,   -- identifica o item da NF na fonte
    filial         text,
    nota_fiscal    text        NOT NULL,
    cod_cliente    text,                   -- código do cliente no Senior (SII/México: vazio)
    emissao        date        NOT NULL,
    cliente        text,
    pais_cliente   text,
    representante  text,
    segmento       text,
    familia        text,
    tipo           text,
    produto        text,
    qtde           numeric,
    unidade        text,
    m2             numeric,
    valor_brl      numeric,
    valor_usd      numeric,
    taxa_usd       numeric,
    carregado_em   timestamptz DEFAULT now(),
    PRIMARY KEY (sistema_fonte, chave_item)
);
CREATE INDEX IF NOT EXISTS ix_fato_vendas_emissao ON fato_vendas (emissao);

CREATE TABLE IF NOT EXISTS taxa_cambio (
    data     date PRIMARY KEY,
    usd_brl  numeric NOT NULL           -- PTAX venda (Banco Central)
);

-- Cadastro de clientes do Senior (Analítico de Carteira). A carga do Senior troca tudo a cada rodada.
CREATE TABLE IF NOT EXISTS dim_cliente (
    cod_cliente text PRIMARY KEY, cliente text, razao_social text, cnpj text,
    vendedor text, segmento text, pais text, uf text, cidade text, bairro text,
    endereco text, complemento text, cep text, fone_1 text, fone_2 text, email text,
    situacao text, tipo_mercado text, carregado_em timestamptz DEFAULT now()
);

-- NFs ou clientes que o painel deve ignorar (antes ficavam escritos no código)
CREATE TABLE IF NOT EXISTS ajuste_exclusao (
    id           serial PRIMARY KEY,
    origem       text,
    nota_fiscal  text,                  -- vazio = exclui o cliente inteiro
    cliente      text,
    motivo       text,
    criado_em    timestamptz DEFAULT now()
);

CREATE TABLE IF NOT EXISTS log_carga (
    id          serial PRIMARY KEY,
    fonte       text,
    data_ini    date,
    linhas      integer,
    inicio      timestamptz,
    fim         timestamptz DEFAULT now()
);

CREATE OR REPLACE VIEW vw_vendas_painel AS
SELECT origem, filial, nota_fiscal, emissao, cliente, pais_cliente, representante,
       segmento, familia, tipo, produto, qtde, unidade, m2, valor_usd, valor_brl, cod_cliente
FROM fato_vendas;

-- Usuário que o Streamlit usa: só consegue LER.
-- Troque a senha abaixo antes de rodar (e guarde-a: vai nos Secrets do Streamlit).
CREATE ROLE painel_leitura WITH LOGIN PASSWORD 'TROQUE_ESTA_SENHA';
GRANT USAGE ON SCHEMA public TO painel_leitura;
GRANT SELECT ON vw_vendas_painel, ajuste_exclusao, log_carga, taxa_cambio, dim_cliente TO painel_leitura;
-- fato_pedidos é criada pela carga; depois da 1ª carga com pedidos rode:
-- GRANT SELECT ON fato_pedidos TO painel_leitura;
-- fato_estoque também é criada pela carga (e já recebe o GRANT para painel_leitura).
-- dim_produto e fato_saida_sku (Analítico de SKU) idem.
