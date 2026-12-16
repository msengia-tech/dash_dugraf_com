/* Carteira de pedidos em aberto (itens), mesma regra da aba db_pedidos da planilha:
   SitPed <= 2 (aberto / parcial), CodFin = 1, sem pedidos para a própria Dugraf.
   Lê TODA a carteira aberta (é uma foto do momento); o painel filtra o ano.       */
SELECT
    ipd.CodEmp                                   AS cod_empresa,
    ipd.CodFil                                   AS cod_filial,
    ipd.NumPed                                   AS nro_pedido,
    ipd.SeqIpd                                   AS item,
    ped.DatEmi                                   AS emissao_pedido,
    ipd.DatEnt                                   AS data_entrega,
    ped.SitPed                                   AS sit_pedido,
    ipd.SitIpd                                   AS sit_item,
    ipd.TnsPro                                   AS transacao,
    moe.SigMoe                                   AS moeda,
    ped.CotMoe                                   AS cotacao_pedido,
    ped.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    cli.TipMer                                   AS tipo_mercado,
    cli.SigUfs                                   AS uf,
    cli.CodPai                                   AS cod_pais,
    pai.NomPai                                   AS nome_pais,
    ram.DesRam                                   AS segmento,
    rep.ApeRep                                   AS representante,
    ori.DesOri                                   AS origem_produto,
    fam.DesFam                                   AS familia_senior,
    ipd.CodPro                                   AS cod_produto,
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    pro.LarPro                                   AS largura,
    pro.ComPro                                   AS comprimento,
    ipd.QtdPed                                   AS qtde,
    ipd.QtdAbe                                   AS qtde_aberta,
    ipd.PreUni                                   AS preco_unitario,
    ipd.VlrLiq                                   AS valor_item
FROM E120IPD ipd
JOIN E120PED ped
     ON  ped.CodEmp = ipd.CodEmp AND ped.CodFil = ipd.CodFil AND ped.NumPed = ipd.NumPed
JOIN E075PRO pro ON pro.CodEmp = ipd.CodEmp AND pro.CodPro = ipd.CodPro
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
LEFT JOIN E085CLI cli ON cli.CodCli = ped.CodCli
LEFT JOIN E026RAM ram ON ram.CodRam = cli.CodRam
LEFT JOIN E006PAI pai ON pai.CodPai = cli.CodPai
LEFT JOIN E090REP rep ON rep.CodRep = ped.CodRep
LEFT JOIN E031MOE moe ON moe.CodMoe = ped.CodMoe
WHERE ped.SitPed <= 2
  AND ipd.CodFin = 1
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF MEXICO%'
