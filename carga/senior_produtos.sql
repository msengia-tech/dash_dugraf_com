/* Cadastro dos produtos acabados (aba Analítico de SKU): medidas e a Bobina Ideal.
   Mesmas origens do estoque (001, 011, 021, 050 e 051).
   pro.* traz todas as colunas do E075PRO: a carga pega largura (LarPro), fibra/comprimento
   (ComPro) e a Bobina Ideal (CodRef, campo que não era usado). A espessura sai da descrição
   (ex.: "1.96MM"). Se a Bobina Ideal for um código de produto, a descrição dela vem junto. */
SELECT
    pro.*,
    ori.DesOri                                   AS origem_produto,
    fam.DesFam                                   AS familia_senior,
    bob.DesPro                                   AS desc_bobina_ideal
FROM E075PRO pro
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
LEFT JOIN E075PRO bob ON bob.CodEmp = pro.CodEmp AND bob.CodPro = pro.CodRef
WHERE pro.CodEmp = 1
  AND pro.CodOri IN ('001', '011', '021', '050', '051')
