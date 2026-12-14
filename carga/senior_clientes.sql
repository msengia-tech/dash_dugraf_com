/* Cadastro de clientes do Senior para o "Analítico de Carteira".
   Uma linha por cliente e filial (o representante é definido por filial, em E085HCL).
   O script junta as filiais num cliente só e tira o representante 1
   ("própria empresa"), como a aba db_clientes da planilha (K <> '1').
   Se algum nome de coluna não bater na sua versão do Senior, rode:
       python carga_senior.py --colunas E085CLI,E085HCL                         */
SELECT
    cli.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    cli.NomCli                                   AS razao_social,
    cli.CgcCpf                                   AS cnpj,
    cli.TipMer                                   AS tipo_mercado,   -- I interno / E externo
    cli.SitCli                                   AS situacao,       -- A ativo / I inativo
    ram.DesRam                                   AS segmento,
    cli.CodPai                                   AS cod_pais,
    pai.NomPai                                   AS nome_pais,
    cli.SigUfs                                   AS uf,
    cli.CidCli                                   AS cidade,
    cli.BaiCli                                   AS bairro,
    cli.EndCli                                   AS endereco,
    cli.CplEnd                                   AS complemento,
    cli.CepCli                                   AS cep,
    cli.FonCli                                   AS fone_1,
    cli.FonCl2                                   AS fone_2,
    cli.IntNet                                   AS email,
    hcl.CodFil                                   AS cod_filial,
    hcl.CodRep                                   AS cod_rep,
    rep.ApeRep                                   AS vendedor
FROM E085CLI cli
LEFT JOIN E085HCL hcl ON hcl.CodCli = cli.CodCli
LEFT JOIN E090REP rep ON rep.CodRep = hcl.CodRep
LEFT JOIN E026RAM ram ON ram.CodRam = cli.CodRam
LEFT JOIN E006PAI pai ON pai.CodPai = cli.CodPai
WHERE NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'   -- empresa comercial do grupo
