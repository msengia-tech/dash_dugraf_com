# data/demo.py
# Dados FICTÍCIOS para ver o painel funcionando antes do banco novo existir.
# Nada aqui é dado real da Dugraf: nomes, valores e quantidades são inventados.
import numpy as np
import pandas as pd

# (familia, tipo, unidade, m2 por unidade, US$ por m2)
_PRODUTOS = [
    ("BLANQUETA", "BCB ADVANCED", "UN", 0.9, 150.0),
    ("BLANQUETA", "UV PRO III", "UN", 0.8, 170.0),
    ("BLANQUETA", "METAL PRINT", "UN", 1.1, 140.0),
    ("PANO", "PANO LIMPEZA ROLO", "RL", 400.0, 1.0),
    ("PANO", "PANO LIMPEZA FOLHA", "CX", 30.0, 1.4),
    ("CHAPA", "CHAPA CTP", "UN", 0.6, 9.0),
    ("QUIMICO", "LAVADOR", "LT", 0.0, 0.0),
]
_FILIAIS = {"BRASIL": ["SÃO PAULO", "PORTO ALEGRE", "RECIFE"], "MEXICO": ["CDMX", "MONTERREY"]}
_PAISES_LATAM = ["ARGENTINA", "CHILE", "PERU", "COLÔMBIA", "URUGUAI", "PARAGUAI"]
_SEGMENTOS = ["OFFSET", "DRY OFFSET", "METALGRAFIA", "REVENDA", "NÃO INFORMADO"]


def gerar_vendas_demo(seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    inicio = pd.Timestamp(hoje.year - 2, 1, 1)
    dias = pd.date_range(inicio, hoje, freq="D")

    linhas = []
    for origem, peso in (("BRASIL", 900), ("MEXICO", 350)):
        clientes = [f"CLIENTE {origem[:2]} {i:03d}" for i in range(1, 61)]
        reps = [f"REPRESENTANTE {origem[:2]} {i}" for i in range(1, 9)]
        if origem == "BRASIL":
            pais = {c: (rng.choice(_PAISES_LATAM) if rng.random() < 0.2 else "BRASIL") for c in clientes}
        else:
            pais = {c: "MÉXICO" for c in clientes}
        n = peso * 3
        for k in range(n):
            fam, tipo, un, m2_un, usd_m2 = _PRODUTOS[rng.choice(len(_PRODUTOS), p=[.18, .12, .08, .22, .12, .18, .10])]
            qtde = int(rng.integers(1, 40))
            m2 = round(qtde * m2_un, 2)
            if usd_m2:
                valor_usd = m2 * usd_m2 * rng.uniform(0.85, 1.15)
            else:
                valor_usd = qtde * rng.uniform(15, 40)
            taxa = rng.uniform(4.9, 5.6)
            linhas.append(
                {
                    "origem": origem,
                    "filial": rng.choice(_FILIAIS[origem]),
                    "nota_fiscal": f"{origem[:2]}{100000 + k}",
                    "emissao": dias[int(rng.integers(0, len(dias)))],
                    # Pareto: poucos clientes concentram a maior parte
                    "cliente": (cli := clientes[min(int(rng.pareto(1.2)), len(clientes) - 1)]),
                    "pais_cliente": pais[cli],
                    "representante": rng.choice(reps),
                    "segmento": rng.choice(_SEGMENTOS, p=[.45, .1, .15, .2, .1]),
                    "familia": fam,
                    "tipo": tipo,
                    "produto": f"{tipo} {int(rng.integers(1, 6))}",
                    "qtde": qtde,
                    "unidade": un,
                    "m2": m2,
                    "valor_usd": round(valor_usd, 2),
                    "valor_brl": round(valor_usd * taxa, 2),
                }
            )
    return pd.DataFrame(linhas).sort_values("emissao").reset_index(drop=True)


def gerar_pedidos_demo(seed: int = 11) -> pd.DataFrame:
    """Carteira de pedidos FICTÍCIA, com as mesmas colunas de fato_pedidos."""
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    linhas = []
    for k in range(80):
        fam, tipo, un, m2_un, usd_m2 = _PRODUTOS[rng.choice(len(_PRODUTOS))]
        qtde = int(rng.integers(1, 40))
        usd = round(qtde * max(m2_un * usd_m2, 20.0), 2)
        pais = rng.choice(_PAISES_LATAM) if rng.random() < 0.15 else "BRASIL"
        linhas.append({
            "origem": "BRASIL", "nro_pedido": f"{k % 2 + 1}-{9000 + k}",
            "filial": rng.choice(_FILIAIS["BRASIL"]),
            "emissao_pedido": hoje - pd.Timedelta(days=int(rng.integers(0, 30))),
            "data_entrega": hoje + pd.Timedelta(days=int(rng.integers(1, 60))),
            "sit_pedido": 1, "cod_cliente": str(1000 + (n_cli := int(rng.integers(1, 61)))),
            "cliente": f"CLIENTE BR {n_cli:03d}",
            "pais_cliente": pais, "representante": f"REPRESENTANTE BR {int(rng.integers(1, 9))}",
            "segmento": rng.choice(_SEGMENTOS), "familia": fam, "tipo": tipo,
            "cod_produto": f"P{_PRODUTOS.index((fam, tipo, un, m2_un, usd_m2)):02d}{un}",
            "produto": f"{tipo} {un}", "qtde": qtde, "qtde_aberta": qtde, "unidade": un,
            "m2": round(qtde * m2_un, 2),
            "valor_usd": usd, "valor_brl": round(usd * 5.4, 2), "carregado_em": hoje,
        })
    return pd.DataFrame(linhas)


def gerar_estoque_demo(seed: int = 17) -> pd.DataFrame:
    """Estoque FICTÍCIO por produto e depósito (mesmas colunas de fato_estoque)."""
    rng = np.random.default_rng(seed)
    agora = pd.Timestamp.now(tz="America/Sao_Paulo").floor("min")
    linhas = []
    for i, (fam, tipo, un, _m2, _usd) in enumerate(_PRODUTOS):
        for dep in ("1-100", "1-200"):
            if rng.random() < 0.3:
                continue  # nem todo produto tem estoque nos dois depósitos
            est = float(rng.integers(0, 250))
            res = float(rng.integers(0, int(est) + 1)) if rng.random() < 0.4 else 0.0
            linhas.append({
                "cod_produto": f"P{i:02d}{un}", "produto": f"{tipo} {un}", "deposito": dep,
                "cod_origem": "011", "familia": fam, "tipo": tipo, "unidade": un,
                "qtde_estoque": est, "qtde_reserva": res, "qtde_bloqueada": 0.0,
                "disponivel": est - res, "carregado_em": agora,
            })
    linhas += _estoque_sku_demo(agora)
    return pd.DataFrame(linhas)


# ---------------------------------------------------------------- Analítico de SKU (fictício)
# Blanquetas inventadas: modelo, espessura e medidas (mm). A Bobina Ideal é a largura de bobina
# que dá menos perda para cortar o SKU.
_MODELOS_SKU = [("0100", 1.96), ("0200", 1.96), ("0300", 1.70), ("0400", 1.95)]
_MEDIDAS_SKU = [(50, 1350), (360, 700), (520, 445), (590, 873), (700, 300), (900, 440), (1050, 860)]
_BOBINAS = [1400, 1250, 1060]


def _skus_demo() -> list[dict]:
    skus = []
    for m, (modelo, esp) in enumerate(_MODELOS_SKU):
        for k, (lar, com) in enumerate(_MEDIDAS_SKU):
            if (m + k) % 4 == 3:
                continue  # nem todo modelo tem todas as medidas
            bob = next((b for b in _BOBINAS if b % lar < 120 or b - lar < 120), _BOBINAS[0])
            skus.append({
                "cod_produto": f"P0{modelo}{k + 1:04d}", "produto": f"BLANQUETA MODELO {modelo} {esp:.2f}MM - {lar}X{com}",
                "unidade": "UN", "cod_origem": "011", "familia": "BLANQUETA", "tipo": modelo, "modelo": modelo,
                "largura": lar / 1000, "comprimento": com / 1000, "espessura": esp,
                "bobina_ideal": f"BOB-{modelo}-{bob}", "desc_bobina_ideal": f"BOBINA MODELO {modelo} {esp:.2f}MM {bob}MM",
            })
    return skus


def gerar_produtos_demo() -> pd.DataFrame:
    """Cadastro FICTÍCIO dos produtos acabados (mesmas colunas de dim_produto)."""
    return pd.DataFrame(_skus_demo())


def gerar_saidas_sku_demo(seed: int = 23) -> pd.DataFrame:
    """Saídas FICTÍCIAS por produto x cliente x mês (mesmas colunas de fato_saida_sku)."""
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    meses = pd.period_range(pd.Period(f"{hoje.year - 2}-01", "M"), hoje.to_period("M"), freq="M")
    linhas = []
    for i, sku in enumerate(_skus_demo()):
        ritmo = float(rng.choice([0.0, 2.0, 6.0, 15.0, 40.0], p=[.08, .3, .3, .22, .1]))
        tendencia = float(rng.uniform(-0.03, 0.04))  # alguns crescem, outros caem
        for n_cli in rng.choice(np.arange(1, 61), size=int(rng.integers(1, 5)), replace=False):
            peso = float(rng.uniform(0.2, 1.0))
            for j, mes in enumerate(meses):
                if rng.random() < 0.45:
                    continue  # cliente não compra todo mês
                media = ritmo * peso * max(0.1, 1 + tendencia * (j - len(meses)))
                qtde = float(rng.poisson(media)) if media else 0.0
                if qtde <= 0:
                    continue
                ultimo_dia = min(hoje.day, 28) if mes == hoje.to_period("M") else 28
                ultima = mes.to_timestamp() + pd.Timedelta(days=int(rng.integers(0, ultimo_dia)))
                linhas.append({
                    "cod_produto": sku["cod_produto"], "cod_cliente": str(1000 + int(n_cli)),
                    "cliente": f"CLIENTE BR {int(n_cli):03d}", "segmento": _SEGMENTOS[int(n_cli) % 4],
                    "ano": mes.year, "mes": mes.month, "qtde": qtde, "nfs": int(rng.integers(1, 3)),
                    "ultima_saida": ultima, "carregado_em": hoje,
                })
    return pd.DataFrame(linhas)


def _estoque_sku_demo(agora: pd.Timestamp, seed: int = 29) -> list[dict]:
    """Estoque FICTÍCIO dos SKUs acima: alguns zerados, outros com excesso."""
    rng = np.random.default_rng(seed)
    saidas = gerar_saidas_sku_demo()
    media = saidas.groupby("cod_produto")["qtde"].sum() / 36  # ~ média mensal fictícia
    linhas = []
    for sku in _skus_demo():
        cobertura = float(rng.choice([0.0, 0.5, 1.5, 3.0, 5.0, 12.0], p=[.12, .15, .18, .25, .15, .15]))
        est = float(round(cobertura * media.get(sku["cod_produto"], 2.0)))
        if est <= 0:
            continue
        linhas.append({
            "cod_produto": sku["cod_produto"], "produto": sku["produto"], "deposito": "1-100",
            "cod_origem": "011", "familia": "BLANQUETA", "tipo": sku["tipo"], "unidade": "UN",
            "qtde_estoque": est, "qtde_reserva": 0.0, "qtde_bloqueada": 0.0, "disponivel": est,
            "carregado_em": agora,
        })
    return linhas


def gerar_cliente_produto_demo(seed: int = 19) -> pd.DataFrame:
    """Histórico FICTÍCIO de pedidos por cliente x produto x ano (colunas de fato_cliente_produto)."""
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    linhas = {}
    for _ in range(900):
        i = int(rng.integers(len(_PRODUTOS)))
        fam, tipo, un, _m2, _usd = _PRODUTOS[i]
        n_cli = int(rng.integers(1, 61))
        ano = int(rng.integers(hoje.year - 4, hoje.year + 1))
        chave = (n_cli, i, ano)
        if chave in linhas:
            continue
        linhas[chave] = {
            "cod_cliente": str(1000 + n_cli), "cliente": f"CLIENTE BR {n_cli:03d}",
            "cod_produto": f"P{i:02d}{un}", "produto": f"{tipo} {un}", "unidade": un, "familia": fam,
            "representante": f"REPRESENTANTE BR {n_cli % 8 + 1}", "pais_cliente": "BRASIL", "ano": ano,
            "pedidos": int(rng.integers(1, 6)), "qtde": float(rng.integers(1, 80)),
            "ultimo_pedido": min(pd.Timestamp(ano, int(rng.integers(1, 13)), 15), hoje),
        }
    # SKUs de blanqueta (os do Analítico de SKU): cada cliente que já comprou o SKU
    sai = gerar_saidas_sku_demo()
    nomes = {k["cod_produto"]: k for k in _skus_demo()}
    por_ano = sai.groupby(["cod_cliente", "cliente", "cod_produto", "ano"], as_index=False).agg(
        pedidos=("nfs", "sum"), qtde=("qtde", "sum"), ultimo_pedido=("ultima_saida", "max"))
    for r in por_ano.itertuples():
        sku = nomes[r.cod_produto]
        n_cli = int(r.cod_cliente) - 1000
        linhas[(r.cod_cliente, r.cod_produto, r.ano)] = {
            "cod_cliente": r.cod_cliente, "cliente": r.cliente, "cod_produto": r.cod_produto,
            "produto": sku["produto"], "unidade": "UN", "familia": "BLANQUETA",
            "representante": f"REPRESENTANTE BR {n_cli % 8 + 1}", "pais_cliente": "BRASIL", "ano": int(r.ano),
            "pedidos": int(r.pedidos), "qtde": float(r.qtde), "ultimo_pedido": r.ultimo_pedido,
        }
    return pd.DataFrame(list(linhas.values()))


# ---------------------------------------------------------------- Gestão de estoque (fictício)
# Bobinas compradas inventadas: (código, descrição, tipo, largura m, CMC por m²)
_BOBINAS_COMPRADAS = [
    ("BOB0100140", "BLANQUETA MODELO 0100 1.96MM - BOBINA 1400MM", "0100", 1.40, 210.0),
    ("BOB0200125", "BLANQUETA MODELO 0200 1.96MM - BOBINA 1250MM", "0200", 1.25, 260.0),
    ("BOB0300106", "BLANQUETA MODELO 0300 1.70MM - BOBINA 1060MM", "0300", 1.06, 185.0),
    ("BOB0400140", "BLANQUETA MODELO 0400 1.95MM - BOBINA 1400MM", "0400", 1.40, 330.0),
    ("BOB0500125", "BLANQUETA MODELO 0500 1.15MM - BOBINA 1250MM", "0500", 1.25, 150.0),
]
_OUTROS_ESTOQUE = [  # (origem, tipo, unidade, CMC)
    ("CHAPA COMPRADA", "CHAPA CTP", "UN", 45.0), ("PANO COMPRADO", "PANO LIMPEZA ROLO", "UN", 380.0),
    ("BARRA COMPRADA", "BARRA ACO", "UN", 6.0), ("FITA", "FITA DUPLA FACE", "UN", 90.0),
    ("QUIMICO", "LAVADOR", "LT", 35.0),
]


def gerar_estoque_fotos_demo(seed: int = 31, n_fotos: int = 8) -> pd.DataFrame:
    """Fotos FICTÍCIAS do estoque por lote, uma a cada 2 semanas (mesmas colunas de fato_estoque_foto)."""
    rng = np.random.default_rng(seed)
    hoje = pd.Timestamp.today().normalize()
    datas = [hoje - pd.Timedelta(days=14 * k) for k in range(n_fotos - 1, -1, -1)]
    itens = []
    for cod, desc, tipo, larg, cmc in _BOBINAS_COMPRADAS:
        for n in range(int(rng.integers(2, 6))):
            itens.append(dict(cod_produto=cod, produto=desc, origem="BLANQUETA COMPRADA", tipo=tipo, unidade="M2",
                              largura=larg, comprimento=0.0, cmc=cmc, nacional_importado="IMPORTADO",
                              lote=f"L{cod[-4:]}{n:02d}", qtde=float(rng.integers(20, 400)), deposito="1-200"))
    for sku in _skus_demo():
        if rng.random() < 0.35:
            continue
        for n in range(int(rng.integers(1, 3))):
            area = sku["largura"] * sku["comprimento"]
            itens.append(dict(cod_produto=sku["cod_produto"], produto=sku["produto"], origem="BLANQUETA PRODUZIDA",
                              tipo=sku["modelo"], unidade="UN", largura=sku["largura"],
                              comprimento=sku["comprimento"], cmc=round(area * 240, 2),
                              nacional_importado="NACIONAL", lote=f"P{n:03d}", qtde=float(rng.integers(1, 60)),
                              deposito=str(rng.choice(["1-100", "1-200"]))))
    for k, (origem, tipo, un, cmc) in enumerate(_OUTROS_ESTOQUE):
        for n in range(int(rng.integers(2, 5))):
            itens.append(dict(cod_produto=f"OUT{k:02d}{n:02d}", produto=f"{tipo} {n + 1}", origem=origem, tipo=tipo,
                              unidade=un, largura=0.0, comprimento=0.0, cmc=cmc, nacional_importado="NACIONAL",
                              lote="0000SLA", qtde=float(rng.integers(5, 300)), deposito="1-100"))
    linhas = []
    for item in itens:
        # cada lote tem uma "data da última movimentação" que às vezes anda (houve venda/entrada)
        ultimo = datas[0] - pd.Timedelta(days=int(rng.choice([5, 20, 45, 75, 110, 200, 400])))
        qtde = item["qtde"]
        parado = rng.random() < 0.45  # lote encalhado: não se mexe em nenhuma foto
        reserva = float(rng.choice([0.0] * 6 + [0.3, 1.0]))  # parte do lote já separada para um pedido
        for d in datas:
            if not parado and rng.random() < 0.5:
                ultimo = d - pd.Timedelta(days=int(rng.integers(0, 10)))
                qtde = max(0.0, qtde * float(rng.uniform(0.6, 1.3)))
            if qtde <= 0:
                continue
            area = item["largura"] * item["comprimento"]
            m2 = qtde if item["unidade"] == "M2" else (qtde * area if area > 0 else None)
            linhas.append({
                "data_foto": d.date(), "deposito": item["deposito"], "cod_produto": item["cod_produto"],
                "produto": item["produto"], "cod_origem": "", "origem": item["origem"],
                "familia": item["origem"].split()[0], "tipo": item["tipo"],
                "nacional_importado": item["nacional_importado"], "unidade": item["unidade"],
                "lote": item["lote"], "largura": item["largura"], "comprimento": item["comprimento"],
                "qtde": round(qtde, 2), "m2": m2, "cmc": item["cmc"], "valor": round(qtde * item["cmc"], 2),
                "ultima_entrada": ultimo.date(), "ultima_saida": None, "dias_sem_mov": int((d - ultimo).days),
                "qtde_reservada": (res := round(qtde * reserva, 2)), "valor_reservado": round(res * item["cmc"], 2),
            })
    return pd.DataFrame(linhas)


_UFS = {
    "SP": ["SÃO PAULO", "CAMPINAS", "GUARULHOS"], "SC": ["JOINVILLE", "BLUMENAU"],
    "MG": ["BELO HORIZONTE", "CONTAGEM"], "RS": ["PORTO ALEGRE", "CAXIAS DO SUL"],
    "PE": ["RECIFE"], "BA": ["SALVADOR"], "GO": ["GOIÂNIA"], "PR": ["CURITIBA"],
}


def gerar_clientes_demo(seed: int = 13) -> pd.DataFrame:
    """Cadastro de clientes FICTÍCIO (mesmas colunas de dim_cliente).
    Os 60 primeiros têm o mesmo nome dos clientes das vendas fictícias; o resto nunca comprou."""
    rng = np.random.default_rng(seed)
    vendas = gerar_vendas_demo()
    vendas = vendas[vendas["origem"] == "BRASIL"]
    pais = vendas.groupby("cliente")["pais_cliente"].first()
    linhas = []
    for i in range(1, 91):
        nome = f"CLIENTE BR {i:03d}"
        p = pais.get(nome, "BRASIL")
        uf = rng.choice(list(_UFS)) if p == "BRASIL" else "EX"
        linhas.append({
            "cod_cliente": str(1000 + i),
            "cliente": nome,
            "razao_social": f"{nome} INDÚSTRIA GRÁFICA LTDA",
            "cnpj": f"00.000.{i:03d}/0001-00",
            "vendedor": f"REPRESENTANTE BR {int(rng.integers(1, 9))}",
            "segmento": rng.choice(_SEGMENTOS, p=[.45, .1, .15, .2, .1]),
            "pais": p,
            "uf": uf,
            "cidade": rng.choice(_UFS[uf]) if uf != "EX" else "CAPITAL",
            "bairro": "CENTRO",
            "endereco": f"RUA EXEMPLO {i}",
            "complemento": "" if i % 3 else "SALA 2",
            "cep": f"00000-{i:03d}",
            "fone_1": f"(11) 0000-{i:04d}",
            "fone_2": "",
            "email": f"compras{i}@exemplo.com",
            "situacao": "A",
            "tipo_mercado": "I" if p == "BRASIL" else "E",
        })
    return pd.DataFrame(linhas)
