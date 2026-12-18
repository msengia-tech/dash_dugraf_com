# Dashboard Dugraf (Brasil + México)

Painel comercial único em Streamlit. Uma coluna `origem` separa Brasil e México, e cada pessoa vê só as origens que tem liberadas.

## Onde fica cada coisa

| Pasta / arquivo | Para que serve |
|---|---|
| `Home.py` | Ponto de entrada: monta o menu de páginas no topo |
| `paginas/` | As páginas do painel (`0_Visão_Geral.py` é a inicial). Página nova: criar aqui e incluir na lista do `Home.py`. A pasta não se chama `pages/` de propósito: com esse nome o Streamlit monta sozinho um menu na barra lateral e o menu do topo some |
| `components/` | Pedaços de tela reaproveitados (cabeçalho, filtros) |
| `data/` | Conexão com o banco e carga dos dados |
| `queries/` | Consultas SQL, separadas do código |
| `transforms/` | Cálculos (KPIs, Pareto, m² por família) |
| `auth/` | Login Google e quem vê o quê |
| `utils/` | Formatação de moeda, número e % |

## Regras do negócio que estão no código

- **m² só se compara dentro da mesma família** (pano com pano, blanqueta com blanqueta). Nenhuma tela soma m² de famílias diferentes (`transforms/kpis.py`, função `m2_por_familia`).
- **Faturamento pode ser comparado entre tudo**, em US$ ou R$ (escolha na barra lateral).
- NFs e clientes que devem ser ignorados ficam na tabela `ajuste_exclusao` do banco, não no código.

## Analítico de Carteira

Página `paginas/2_Analítico_de_Carteira.py`: um cliente por linha (cadastro do Senior, tabela `dim_cliente`),
sem os clientes do representante 1 ("própria empresa", o `K <> '1'` da planilha), com as vendas do ano
mês a mês e o total. Filtros por vendedor, região, UF, cidade, segmento, país, cliente e compra no ano.
Baixa a tabela filtrada em PDF (ou um PDF por vendedor, num .zip), com a data da extração e a da
última carga de vendas.

## Estoque por vendedor

Página `paginas/3_Estoque_por_Vendedor.py`: o relatório que ficava na planilha (aba Estoque Produzido + `db_pedidos`),
para direcionar os assistentes de venda. Mostra tudo o que há **disponível para faturar** (estoque - reserva - bloqueio)
nos depósitos 1-100 e 1-200, origens 001, 011, 021, 050 e 051 (mesma seleção do F211 no Senior), e, para cada SKU,
**uma linha para cada cliente que já pediu esse SKU** (histórico de pedidos desde 2020, menos cancelados; tabela
`fato_cliente_produto`). O vendedor é o do cadastro do cliente. Ordem: vendedor, maior estoque, produto, cliente.
Soma os depósitos (a planilha pegava o primeiro que o PROCX achava) e mostra cada um numa coluna.
Filtros: ano a partir do qual o cliente pediu, vendedor, família, depósito, cliente e produto; baixa em CSV, em PDF
ou um PDF por vendedor (.zip).

## Analítico de SKU

Página `paginas/4_Analítico_de_SKU.py`, para o gerente de operações (manter o estoque no mínimo sem faltar
para os clientes). Lê o cadastro dos produtos acabados (`dim_produto`, com a **Bobina Ideal** = campo
`CodRef` do E075PRO) e as saídas por SKU x cliente x mês (`fato_saida_sku`, vendas faturadas desde 1º de
janeiro de 2 anos atrás). Cálculos em `transforms/analitico_sku.py`.

- **Período das saídas** (mês inicial e final, padrão: últimos 12 meses fechados): média mensal = total ÷ nº de meses.
- **Farol de criticidade**: cobertura = estoque disponível ÷ média mensal. 🔴 menor que o prazo de reposição,
  🟡 menor que prazo + segurança, 🟢 ok, 🔵 acima do limite de excesso, ⚪ tem estoque e não saiu no período
  (fica para a gestão de slow moving). As regras (prazo, segurança, meses por compra, excesso e qual média usar)
  ficam na barra lateral. Sugestão de compra = (prazo + segurança + meses por compra) × média − estoque.
- **Saídas por cliente**: a tabela da planilha (ramo, produto, modelo, código, descrição, largura, fibra,
  espessura, bobina ideal, cliente e um mês por coluna), em quantidade ou m².
- **Compra por bobina ideal**: soma em m² da sugestão de compra de cada bobina.
- **Detalhe do SKU**: saída mês a mês com a média usada no farol.

## Gestão de estoque

Página `paginas/5_Gestão_de_Estoque.py`: o relatório que ficava na planilha "Dashboard Gestão de Estoque"
(abas Slow Dashboard, Consulta Clientes e Estoque Lista). Lê `fato_estoque_foto`: uma foto do estoque por
depósito x produto x lote a cada carga (todos os depósitos e origens), com o custo médio (CMC, `E075DER.PreMed`)
e as datas da última entrada e saída do lote (`E210MVP`). Depois de 60 dias fica só a última foto de cada semana.
Cálculos em `transforms/gestao_estoque.py`.

- **Reservado**: o que já está separado para pedidos (QtdRes do lote ou, se o lote não tiver, a reserva do
  produto no depósito distribuída pelos lotes mais antigos) não conta como parado: fica fora das faixas e do slow
  moving, mas soma no custo total.
- **Idade do estoque**: valor (quantidade x CMC) por faixa de dias sem movimentação (até 30, 31 a 60, 61 a 90 e
  acima de 90), por origem do produto e a evolução entre as fotos, com o % acima de 90 dias contra a meta (padrão 20%).
- **Diagnóstico**: textos gerados a partir das duas últimas fotos (na planilha eram escritos à mão).
- **Slow moving por SKU**: os SKUs parados há mais de N dias (padrão 90), gráfico valor x dias (tamanho = m²) e a
  evolução de cada SKU nas últimas 6 fotos (reduziu / aumentou / manteve).
- **Estoque x sob pedido**: pelo histórico de pedidos (`fato_cliente_produto`). Estoque = pedido por 2 ou mais
  clientes desde o ano passado; sob pedido = menos clientes; sem pedido de cliente = ninguém pediu (bobinas,
  matéria-prima ou item parado). As duas regras ficam na barra lateral.
- **Clientes para o slow**: quem já pediu o mesmo SKU parado e quem pediu SKUs do mesmo produto e tipo com medidas
  que cabem no item (similaridade).
- **Lista de estoque**: todos os lotes (ou só os parados há mais de N dias), com CSV.

Histórico da planilha: `carga/importar_historico_estoque.py` grava as fotos da aba db_slow (CSV) que ainda não
estão no banco.

## Vendedor da venda x vendedor atual

Duas visões (`data/vendedor_atual.py`):
- **Histórico** (Dados detalhados): o vendedor que fez cada venda (coluna "Vendedor da venda"), com o vendedor atual ao lado.
- **Análise de negócio** (filtro de vendedor, faturamento por vendedor, carteira de pedidos): o **vendedor atual** do cliente.
  Brasil: o do cadastro do cliente no Senior (pelo código; no histórico do SII, pelo nome).
  México: o da tabela `dim_cliente_mx` (cadastro de clientes do JetAccess, `rpt_clients_report`, que também liga o histórico do MxApp pelo RFC; `vendedores_clientes_mx` corrige); sem ela, o da nota mais recente.

## Modo de teste

Sem a seção `[database]` nos Secrets, o painel abre com **dados fictícios** e mostra um aviso amarelo. Sem `[auth]`, não pede login. O modelo dos Secrets está em `.streamlit/secrets.toml.example`.

## Rodar no seu computador

```bash
pip install -r requirements.txt
streamlit run Home.py
```
