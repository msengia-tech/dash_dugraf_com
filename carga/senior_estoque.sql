/* Estoque disponível para faturar (foto do momento), mesma seleção da consulta F211
   "Posição do Estoque" usada na aba "Estoque Produzido" da planilha:
     Empresa 1, depósitos 1-100 e 1-200, origens 001, 011, 021, 050 e 051, só com estoque.
   est.* traz todas as quantidades do Senior (estoque, reserva, bloqueio...): a carga calcula
   o disponível com as colunas que existirem (Disp. p/ faturamento = estoque - reserva - bloqueio). */
SELECT
    est.*,
    pro.DesPro                                   AS produto,
    pro.UniMed                                   AS unidade,
    pro.CodOri                                   AS cod_origem,
    ori.DesOri                                   AS origem_produto,
    fam.DesFam                                   AS familia_senior
FROM E210EST est
JOIN E075PRO pro ON pro.CodEmp = est.CodEmp AND pro.CodPro = est.CodPro
LEFT JOIN E012FAM fam ON fam.CodEmp = pro.CodEmp AND fam.CodFam = pro.CodFam
LEFT JOIN E083ORI ori ON ori.CodEmp = pro.CodEmp AND ori.CodOri = pro.CodOri
WHERE est.CodEmp = 1
  AND est.CodDep IN ('1-100', '1-200')
  AND pro.CodOri IN ('001', '011', '021', '050', '051')
  AND est.QtdEst > 0
