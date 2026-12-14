/* Devoluções e estornos de venda (NF de entrada ligada à NF de saída).
   Cada item vira uma linha NEGATIVA na data da venda original,
   descontando o faturamento e o m² do mês em que a venda foi feita.
   Transações combinadas com a Dugraf (e-mail Ticket 1533440, dez/2026).
   Fora da lista de propósito: 2919 e 2202B (consignado / devolução a fornecedor).
   Nova transação de devolução no Senior = incluir aqui.                      */
SELECT
    ipc.CodEmp                                   AS cod_empresa,
    ipc.CodFil                                   AS fil_entrada,
    ipc.CodFor                                   AS cod_fornecedor,
    ipc.CodSnf                                   AS serie_entrada,
    ipc.NumNfc                                   AS nro_entrada,
    ipc.SeqIpc                                   AS item_entrada,
    ipc.TnsPro                                   AS transacao_devolucao,
    nfc.DatEnt                                   AS data_devolucao,
    ipv.CodFil                                   AS cod_filial,
    ipv.CodSnf                                   AS serie_nf,
    ipv.NumNfv                                   AS nro_nf,
    ipv.SeqIpv                                   AS item,
    nfv.DatEmi                                   AS emissao,
    nfv.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    cli.TipMer                                   AS tipo_mercado,
    cli.SigUfs                                   AS uf,
    cli.CodPai                                   AS cod_pais,
    pai.NomPai                                   AS nome_pais,
    ram.DesRam                                   AS segmento,
    rep.ApeRep                                   AS representante,
    ori.DesOri                                   AS origem_produto,
    fam.DesFam                                   AS familia_senior,
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    pro.LarPro                                   AS largura,
    pro.ComPro                                   AS comprimento,
    -ipc.QtdRec                                  AS qtde,
    -ipc.VlrLiq                                  AS valor_brl
FROM E440IPC ipc
JOIN E440NFC nfc
     ON  nfc.CodEmp = ipc.CodEmp AND nfc.CodFil = ipc.CodFil AND nfc.CodFor = ipc.CodFor
     AND nfc.NumNfc = ipc.NumNfc AND nfc.CodSnf = ipc.CodSnf
JOIN E140IPV ipv
     ON  ipv.CodEmp = ipc.CodEmp AND ipv.CodFil = ipc.FilNfv
     AND ipv.CodSnf = ipc.SnfNfv AND ipv.NumNfv = ipc.NumNfv
     AND (ipv.SeqIpv = ipc.SeqIpv OR (ipc.SeqIpv IS NULL AND ipv.CodPro = ipc.CodPro))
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
WHERE ipc.TnsPro IN ('1202','1202A','1202B','1202E','1949B','1949C','2202','2202A','2202E','2949B','3202','3949')
  -- só desconta de vendas que entram no faturamento (mesmos filtros de senior_vendas.sql)
  AND tns.VenFat = 'S'
  AND nfv.SitNfv = 2
  AND nfv.TipNfs = 1
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'
