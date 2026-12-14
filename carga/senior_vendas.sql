/* Itens de NF de saída do Senior (Oracle), no formato do painel.
   :data_ini = primeira data a carregar (o script passa esse valor).
   CONFERIR com a Senior antes da primeira carga completa:
   - SitNfv = 2 e VenFat = 'S' como filtro de "é venda"
   - tabela de ramos (E026RAM) e de origens (E083ORI) na sua versão   */
SELECT
    ipv.CodEmp                                   AS cod_empresa,
    ipv.CodFil                                   AS cod_filial,
    ipv.CodSnf                                   AS serie_nf,
    ipv.NumNfv                                   AS nro_nf,
    ipv.SeqIpv                                   AS item,
    nfv.DatEmi                                   AS emissao,
    nfv.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    cli.TipMer                                   AS tipo_mercado,   -- I interno / E externo
    cli.SigUfs                                   AS uf,
    cli.CodPai                                   AS cod_pais,
    pai.NomPai                                   AS nome_pais,
    ram.DesRam                                   AS segmento,
    rep.ApeRep                                   AS representante,
    ori.DesOri                                   AS origem_produto,  -- ex.: BLANQUETA PRODUZIDA
    fam.DesFam                                   AS familia_senior,  -- ex.: 628 PROD
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    pro.LarPro                                   AS largura,
    pro.ComPro                                   AS comprimento,
    ipv.QtdFat                                   AS qtde,
    ipv.VlrLiq                                   AS valor_brl
FROM E140IPV ipv
JOIN E140NFV nfv
     ON  nfv.CodEmp = ipv.CodEmp AND nfv.CodFil = ipv.CodFil
     AND nfv.CodSnf = ipv.CodSnf AND nfv.NumNfv = ipv.NumNfv
JOIN E001TNS tns ON tns.CodEmp = ipv.CodEmp AND tns.CodTns = ipv.TnsPro
JOIN E075PRO pro ON pro.CodEmp = ipv.CodEmp AND pro.CodPro = ipv.CodPro
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
LEFT JOIN E085CLI cli ON cli.CodCli = nfv.CodCli
LEFT JOIN E026RAM ram ON ram.CodRam = cli.CodRam
LEFT JOIN E006PAI pai ON pai.CodPai = cli.CodPai
LEFT JOIN E090REP rep ON rep.CodRep = nfv.CodRep
WHERE tns.VenFat = 'S'                 -- transação conta como venda
  AND nfv.SitNfv = 2                     -- NF emitida (sem canceladas)
  AND nfv.TipNfs = 1                     -- NF de saída normal (igual à planilha)
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'   -- venda entre empresas do grupo
  AND nfv.DatEmi >= :data_ini
