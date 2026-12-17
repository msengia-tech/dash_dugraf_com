/* senior_estoque_lote_sem_mov_lote.sql
   Estoque por produto x depósito x lote, com custo (CMC) e datas da última entrada e saída,
   para a aba Gestão de estoque (slow moving). Substitui o relatório que alimentava a aba
   db_slow da planilha "Dashboard Gestão de Estoque".
     - Todos os depósitos e todas as origens com saldo (compradas e produzidas), Empresa 1.
     - Saldo por lote: E210DLS (dls.* traz todas as quantidades; a carga usa QtdEst).
     - CMC: preço médio da derivação (E075DER.PreMed), o mesmo da coluna PreMed do db_produtos.
     - Reservado: QtdRes do lote (se o E210DLS tiver) ou do produto no depósito (E210EST), que a carga
       distribui pelos lotes mais antigos primeiro. O reservado já tem pedido e sai do slow moving.
     - Última entrada / saída: maior data de movimento do lote (E210MVP, EstEos = E / S).
   Versão de reserva, usada quando o E210MVP do Senior não tem o lote: as datas são as do produto
   no depósito (todos os lotes juntos). */
SELECT
    dls.*,
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    pro.CodOri                                   AS cod_origem,
    ori.DesOri                                   AS origem_produto,
    pro.CodFam                                   AS cod_familia,
    fam.DesFam                                   AS familia_senior,
    pro.LarPro                                   AS largura,
    pro.ComPro                                   AS comprimento,
    pro.CodStr                                   AS cod_str,
    der.PreMed                                   AS cmc,
    est.QtdRes                                   AS qtd_res_deposito,
    mov.ultima_entrada,
    mov.ultima_saida
FROM E210DLS dls
JOIN E075PRO pro ON pro.CodEmp = dls.CodEmp AND pro.CodPro = dls.CodPro
LEFT JOIN E075DER der ON der.CodEmp = dls.CodEmp AND der.CodPro = dls.CodPro AND der.CodDer = dls.CodDer
LEFT JOIN E210EST est ON est.CodEmp = dls.CodEmp AND est.CodPro = dls.CodPro AND est.CodDer = dls.CodDer
                     AND est.CodDep = dls.CodDep
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
LEFT JOIN (
    SELECT CodEmp, CodPro, CodDer, CodDep,
           MAX(CASE WHEN EstEos = 'E' THEN DatMov END) AS ultima_entrada,
           MAX(CASE WHEN EstEos = 'S' THEN DatMov END) AS ultima_saida
    FROM E210MVP
    WHERE CodEmp = 1
    GROUP BY CodEmp, CodPro, CodDer, CodDep
) mov ON  mov.CodEmp = dls.CodEmp AND mov.CodPro = dls.CodPro AND mov.CodDer = dls.CodDer
      AND mov.CodDep = dls.CodDep
WHERE dls.CodEmp = 1
  AND dls.QtdEst > 0
