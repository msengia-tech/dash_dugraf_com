/* Histórico de pedidos por cliente x produto x ano (aba Estoque por vendedor):
   todo SKU que cada cliente já pediu, para mostrar ao vendedor o que há em estoque.
   Todos os pedidos desde :data_ini, menos os cancelados (SitPed 5), CodFin = 1,
   sem pedidos para a própria Dugraf (mesmas regras da carteira).                    */
SELECT
    ped.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    ipd.CodPro                                   AS cod_produto,
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    ori.DesOri                                   AS origem_produto,
    rep.ApeRep                                   AS representante,
    cli.TipMer                                   AS tipo_mercado,
    cli.SigUfs                                   AS uf,
    EXTRACT(YEAR FROM ped.DatEmi)                AS ano,
    COUNT(DISTINCT ipd.CodFil || '-' || ipd.NumPed) AS pedidos,
    SUM(ipd.QtdPed)                              AS qtde,
    MAX(ped.DatEmi)                              AS ultimo_pedido
FROM E120IPD ipd
JOIN E120PED ped
     ON  ped.CodEmp = ipd.CodEmp AND ped.CodFil = ipd.CodFil AND ped.NumPed = ipd.NumPed
JOIN E075PRO pro ON pro.CodEmp = ipd.CodEmp AND pro.CodPro = ipd.CodPro
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
LEFT JOIN E085CLI cli ON cli.CodCli = ped.CodCli
LEFT JOIN E090REP rep ON rep.CodRep = ped.CodRep
WHERE ped.DatEmi >= :data_ini
  AND ped.SitPed <> 5
  AND ipd.CodFin = 1
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF MEXICO%'
GROUP BY ped.CodCli, cli.ApeCli, ipd.CodPro, pro.DesPro, pro.UniMed, ori.DesOri, rep.ApeRep,
         cli.TipMer, cli.SigUfs, EXTRACT(YEAR FROM ped.DatEmi)
