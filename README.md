# Dashboard Dugraf (Brasil + México)

Painel comercial único em Streamlit. Uma coluna `origem` separa Brasil e México, e cada pessoa vê só as origens que tem liberadas.

## Onde fica cada coisa

| Pasta / arquivo | Para que serve |
|---|---|
| `Home.py` | Página inicial: visão geral Brasil x México |
| `pages/` | Cada arquivo aqui vira uma página no menu lateral |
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

## Modo de teste

Sem a seção `[database]` nos Secrets, o painel abre com **dados fictícios** e mostra um aviso amarelo. Sem `[auth]`, não pede login. O modelo dos Secrets está em `.streamlit/secrets.toml.example`.

## Rodar no seu computador

```bash
pip install -r requirements.txt
streamlit run Home.py
```
