# Dashboard Dugraf (Brasil + México)

Painel comercial único em Streamlit. Uma coluna `origem` separa Brasil e México, e cada pessoa vê só as origens que tem liberadas.

## Onde fica cada coisa

| Pasta / arquivo | Para que serve |
|---|---|
| `Home.py` | Ponto de entrada: monta o menu de páginas no topo |
| `pages/` | As páginas do painel (`0_Visão_Geral.py` é a inicial). Página nova: criar aqui e incluir na lista do `Home.py` |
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

Página `pages/2_Analítico_de_Carteira.py`: um cliente por linha (cadastro do Senior, tabela `dim_cliente`),
sem os clientes do representante 1 ("própria empresa", o `K <> '1'` da planilha), com as vendas do ano
mês a mês e o total. Filtros por vendedor, região, UF, cidade, segmento, país, cliente e compra no ano.
Baixa a tabela filtrada em PDF (ou um PDF por vendedor, num .zip), com a data da extração e a da
última carga de vendas.

## Estoque por vendedor

Página `pages/3_Estoque_por_Vendedor.py`: o relatório que ficava na planilha (aba Estoque Produzido + `db_pedidos`).
Para cada item de pedido em aberto, mostra quanto do produto há **disponível para faturar** (estoque - reserva - bloqueio)
nos depósitos 1-100 e 1-200, origens 001, 011, 021, 050 e 051 (mesma seleção do F211 no Senior). Só aparecem os
produtos com disponível maior que zero, um por cliente x vendedor x produto, ordenados por vendedor e maior estoque.
Diferente da planilha (que pegava o primeiro depósito achado), soma os depósitos e mostra cada um em uma coluna.
Filtros por vendedor, família, depósito, cliente e produto; baixa a tabela em CSV, em PDF ou um PDF por vendedor (.zip).

## Modo de teste

Sem a seção `[database]` nos Secrets, o painel abre com **dados fictícios** e mostra um aviso amarelo. Sem `[auth]`, não pede login. O modelo dos Secrets está em `.streamlit/secrets.toml.example`.

## Rodar no seu computador

```bash
pip install -r requirements.txt
streamlit run Home.py
```
