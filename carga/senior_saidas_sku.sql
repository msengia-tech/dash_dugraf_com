/* Saídas (vendas faturadas) por produto x cliente x mês, para a aba Analítico de SKU.
   Mesmas regras de "é venda" do senior_vendas.sql (VenFat = 'S', NF emitida, NF de saída normal,
   sem venda entre empresas do grupo no Brasil) e só os produtos acabados das origens do estoque.
   :data_ini = primeira data (a carga lê de 1º de janeiro de 2 anos atrás até hoje).          */
SELECT
    ipv.CodPro                                   AS cod_produto,
    nfv.CodCli                                   AS cod_cliente,
    cli.ApeCli                                   AS cliente,
    ram.DesRam                                   AS segmento,
    EXTRACT(YEAR FROM nfv.DatEmi)                AS ano,
    EXTRACT(MONTH FROM nfv.DatEmi)               AS mes,
    SUM(ipv.QtdFat)                              AS qtde,
    COUNT(DISTINCT ipv.CodFil || '-' || ipv.CodSnf || '-' || ipv.NumNfv) AS nfs,
    MAX(nfv.DatEmi)                              AS ultima_saida
FROM E140IPV ipv
JOIN E140NFV nfv
     ON  nfv.CodEmp = ipv.CodEmp AND nfv.CodFil = ipv.CodFil
     AND nfv.CodSnf = ipv.CodSnf AND nfv.NumNfv = ipv.NumNfv
JOIN E001TNS tns ON tns.CodEmp = ipv.CodEmp AND tns.CodTns = ipv.TnsPro
JOIN E075PRO pro ON pro.CodEmp = ipv.CodEmp AND pro.CodPro = ipv.CodPro
LEFT JOIN E085CLI cli ON cli.CodCli = nfv.CodCli
LEFT JOIN E026RAM ram ON ram.CodRam = cli.CodRam
WHERE tns.VenFat = 'S'
  AND nfv.SitNfv = 2
  AND nfv.TipNfs = 1
  AND NVL(cli.ApeCli, ' ') NOT LIKE 'DUGRAF COMERCIO%'
  AND pro.CodOri IN ('001', '011', '021', '050', '051')
  AND nfv.DatEmi >= :data_ini
GROUP BY ipv.CodPro, nfv.CodCli, cli.ApeCli, ram.DesRam,
         EXTRACT(YEAR FROM nfv.DatEmi), EXTRACT(MONTH FROM nfv.DatEmi)
