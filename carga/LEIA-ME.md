# Carga automática: Senior → banco do painel

Este programa roda **no seu PC** (Windows), com **o seu usuário do Oracle**, às 11h50 e às 17h30.
Ele lê as vendas no Senior e copia para o banco do painel (Neon). O Streamlit só lê o Neon.

Suas senhas ficam no arquivo `C:\dugraf_carga\.env`, que **não sai do seu PC**.

---

## 1. Instalar o Python (uma vez)

1. Baixe o Python 3.12 em <https://www.python.org/downloads/windows/>.
2. Na primeira tela do instalador, **marque "Add python.exe to PATH"** e clique em *Install Now*.

## 2. Copiar os arquivos (uma vez)

1. Baixe o ZIP: <https://github.com/msengia-tech/dash_dugraf_com/archive/refs/heads/painel-unificado.zip>
2. Abra o ZIP, entre na pasta `carga` e copie **todo o conteúdo** para `C:\dugraf_carga`.

## 3. Preparar o programa (uma vez)

Abra o **Prompt de Comando** (tecla Windows, digite `cmd`, Enter) e rode, uma linha por vez:

```
cd C:\dugraf_carga
py -m venv venv
venv\Scripts\pip install -r requirements-carga.txt
```

## 4. Preencher as senhas (uma vez)

1. Em `C:\dugraf_carga`, copie `.env.exemplo` e renomeie a cópia para `.env`.
2. Abra o `.env` no Bloco de Notas e preencha:
   - `ORACLE_USUARIO`, `ORACLE_SENHA`: seu usuário do Senior.
   - `ORACLE_DSN`: o mesmo servidor/serviço que você usa no DBeaver (ex.: `192.168.0.10:1521/SENIOR`).
   - `PAINEL_URL`: no Neon, botão **Connect**, copie a *connection string* (começa com `postgresql://`).
3. Salve e feche.

## 5. Testar sem gravar nada

```
cd C:\dugraf_carga
rodar_carga.bat --teste
```

Isso cria um arquivo `teste_carga_AAAAMMDD.csv`. Abra no Excel e confira com o que você conhece:
faturamento do mês, NFs, famílias, clientes de fora como LATAM.

## 6. Criar as tabelas no banco do painel (uma vez)

1. No Neon, abra **SQL Editor**.
2. Abra `criar_tabelas.sql` no Bloco de Notas, **troque `TROQUE_ESTA_SENHA`** por uma senha nova, copie tudo, cole no SQL Editor e clique em **Run**.
3. Essa senha nova (do `painel_leitura`) é a que vai nos Secrets do Streamlit, e não a sua.

## 7. Primeira carga completa (uma vez)

```
rodar_carga.bat --desde 2025-01-01
```

Depois disso, cada carga relê só os últimos 60 dias.

## 8. Agendar a carga de hora em hora (uma vez)

1. Dê dois cliques em `agendar_carga.bat` (em `C:\dugraf_carga`). Ele cria a tarefa **"Dugraf Carga horaria"**,
   que roda de hora em hora, das 8h às 18h, de segunda a sexta.
2. Se você já tinha os agendamentos antigos, apague-os para não rodar em dobro: no Prompt de Comando,
   ```
   schtasks /Delete /TN "Dugraf Carga 11h50" /F
   schtasks /Delete /TN "Dugraf Carga 17h30" /F
   ```

O painel relê o banco em até 1 minuto depois de cada carga.

Para conferir: abra o **Agendador de Tarefas** do Windows, procure "Dugraf Carga horaria" e veja
"Resultado da última execução" (0x0 = deu certo). O detalhe de cada rodada fica no `carga.log`.
O PC precisa estar ligado, com você conectado e a VPN ativa.

## 9. Ligar o painel no banco

**Antes**, feche a porta: o link do Streamlit é aberto para qualquer pessoa. Ative o login Google (bloco `[auth]` e `[acesso]` dos Secrets) ou, em **Settings → Sharing**, deixe o app só para e-mails convidados. Só depois coloque os dados reais.

No Streamlit Cloud: app → **⋮ → Settings → Secrets**. Cole o bloco `[database]` de
`.streamlit/secrets.toml.example`, com o host do Neon e a senha do `painel_leitura`. Salve.
O aviso amarelo de "dados fictícios" some e o painel passa a mostrar os números reais.

---

**Se algo der errado**, abra `C:\dugraf_carga\carga.log`. A última linha diz o que falhou.

---

## Histórico do SII (2020 a 19/12/2025), uma vez só

1. Coloque em `C:\dugraf_carga` os dois arquivos: o CSV da aba **sii_db_vendas** e o **de_para_codpro_senior_sii.csv**.
2. Com a VPN ligada, confira primeiro (não grava nada):
   ```
   cd C:\dugraf_carga
   rodar_historico.bat --teste
   ```
   Ele mostra o total por ano e cria `teste_historico.csv`.
3. Se os totais estiverem certos, grave de verdade:
   ```
   rodar_historico.bat
   ```
   Pode rodar de novo quando quiser: ele sempre troca o histórico SII inteiro.

---

## México (JetAccess), enquanto não há API

1. Instale os leitores de Excel (uma vez): `venv\Scripts\pip install -r requirements-carga.txt`
2. Crie a pasta `C:\dugraf_carga\mexico`.
3. Sempre que quiser atualizar o México, exporte do JetAccess **sem abrir nem converter** e salve nessa pasta:
   - o relatório **Facturación por Producto** (`rpt_invoice_by_product`), com o período que quiser atualizar;
   - quando houver produto novo, também os catálogos (`rpt_product_catalog_produzidos` e `rpt_product_catalog_comprados`).
   - uma vez só: `historico_mx_mxapp.csv` (MxApp, jan/2025 a set/2026) e `de_para_mxapp_jetaccess*.csv`.
4. A carga das 11h50 e 17h30 lê sempre o arquivo mais novo. Ela troca, no banco, só as faturas do período
   (Desde/Hasta) do relatório.

Para conferir sem gravar: `venv\Scripts\python carga_mexico.py --teste`

**Só o México (sem o Senior do Brasil):** dê duplo clique em `rodar_mexico.bat`. Ele não tenta acessar o
Senior, então serve quando o servidor da matriz estiver desligado (ex.: férias coletivas) e não espera as
3 tentativas de 10 minutos do `rodar_carga.bat`. Para conferir sem gravar: `rodar_mexico.bat --teste`.

---

## Analítico de Carteira (cadastro de clientes), a partir de dez/2026

A carga do Senior agora também lê o **cadastro de clientes** (`senior_clientes.sql`) e grava o código do
cliente em cada venda. Não precisa agendar nada novo: vem junto na carga das 11h50 e 17h30.

1. Copie de novo para `C:\dugraf_carga` os arquivos da pasta `carga` do ZIP:
   `carga_senior.py`, `senior_clientes.sql`, `senior_vendas.sql` e `senior_devolucoes.sql`.
2. Confira sem gravar: `rodar_carga.bat --teste`. Ele cria também `teste_clientes_AAAAMMDD.csv`
   (um cliente por linha, já sem os clientes do representante 1 "própria empresa").
   Se o `carga.log` disser que não conseguiu ler o cadastro, rode
   `venv\Scripts\python carga_senior.py --colunas E085CLI,E085HCL` e mande o resultado.
3. Grave de verdade, refazendo o ano para todas as vendas ganharem o código do cliente:
   `rodar_carga.bat --desde 2026-01-01`

Se o cadastro falhar, as vendas são gravadas normalmente; só o Analítico de Carteira fica com a foto anterior.

---

## Estoque por vendedor, a partir de dez/2026

A carga do Senior agora também lê o **estoque disponível** (`senior_estoque.sql`, tabela E210EST) e grava o
código do produto e do cliente em cada item de pedido. Vem junto na carga de hora em hora; não precisa agendar nada.

1. Copie de novo para `C:\dugraf_carga` os arquivos da pasta `carga` do ZIP:
   `carga_senior.py`, `senior_estoque.sql` e `senior_pedidos.sql`.
2. Confira sem gravar: `rodar_carga.bat --teste`. Ele cria também `teste_estoque_AAAAMMDD.csv`
   (um produto por depósito, com estoque, reserva, bloqueio e disponível). Compare com o F211
   (Empresa 1, Filial 1,2, Depósito "1-100","1-200", Origem "001","011","021","051","050", C/ Estoque):
   o total de **Disp. Fat.** do F211 deve bater com a soma da coluna `disponivel`.
   Se o `carga.log` disser que não conseguiu ler o estoque, rode
   `venv\Scripts\python carga_senior.py --colunas E210EST` e mande o resultado.
3. Grave de verdade: `rodar_carga.bat`.

Se o estoque falhar, as vendas e os pedidos são gravados normalmente; só a aba Estoque por vendedor fica com a foto anterior.

### Atualização (16/12/2026): clientes que já pediram cada SKU

A aba passou a mostrar, para cada SKU em estoque, todos os clientes que **já pediram** esse SKU (não só os pedidos
em aberto). Para isso há uma consulta nova, `senior_cliente_produto.sql` (pedidos desde 2020, menos cancelados).

1. Copie para `C:\dugraf_carga`: `carga_senior.py` e `senior_cliente_produto.sql`.
2. `rodar_carga.bat --teste` cria também `teste_cliente_produto_AAAAMMDD.csv` (cliente x produto x ano).
3. `rodar_carga.bat` para gravar.

---

## Analítico de SKU (Bobina Ideal e saídas por mês), a partir de dez/2026

A carga do Senior agora também lê o **cadastro dos produtos acabados** (`senior_produtos.sql`, com a
Bobina Ideal, que fica no campo `CodRef` do cadastro de produtos) e as **saídas por SKU x cliente x mês**
(`senior_saidas_sku.sql`, desde 1º de janeiro de 2 anos atrás). Não precisa agendar nada novo.

1. Copie de novo para `C:\dugraf_carga`: `carga_senior.py`, `senior_produtos.sql` e `senior_saidas_sku.sql`.
2. Confira sem gravar: `rodar_carga.bat --teste`. Ele cria também `teste_produtos_AAAAMMDD.csv`
   (confira as colunas largura, comprimento = fibra, espessura = AltPro e bobina_ideal) e `teste_saidas_sku_AAAAMMDD.csv`.
   Se o `carga.log` disser que não conseguiu ler, rode `venv\Scripts\python carga_senior.py --colunas E075PRO`
   e mande o resultado.
3. Rode a carga normal (`rodar_carga.bat`). As tabelas novas são criadas sozinhas.

Se essa leitura falhar, as vendas são gravadas normalmente; só a aba Analítico de SKU fica com a foto anterior.

### Analítico de SKU do México

A `carga_mexico.py` também grava as saídas do México por SKU x cliente x mês (histórico do MxApp, ligado
ao código do JetAccess pelo de-para, + todos os relatórios do JetAccess já gravados) e o cadastro dos SKUs
(medidas e espessura tiradas da descrição do catálogo). Na aba, escolha **País: México**.

1. Copie de novo para `C:\dugraf_carga` só o `carga_mexico.py`.
2. Exporte uma vez o **Facturación por Producto** desde o 1º dia de uso do JetAccess até hoje (as faturas
   gravadas antes desta versão não têm o código do produto) e rode `rodar_carga.bat`.

Sem estoque do México no banco, a aba mostra só as saídas (sem farol e sem compra por bobina).
Modelo e Bobina Ideal ficam em branco: não existem no JetAccess.

---

## México: histórico (MxApp) e atual (JetAccess) juntos, a partir de 18/12/2026

O mesmo cliente tem nomes diferentes nos dois sistemas (razão social no MxApp, nome curto no JetAccess), e
isso separava o histórico do atual no Analítico de SKU. A `carga_mexico.py` agora troca o nome do MxApp pelo
do JetAccess quando só um nome do JetAccess cabe nele, e escreve no `carga.log` cada troca que fez.

- Se alguma troca estiver errada, ou faltar alguma, crie `de_para_clientes_mx.csv` na pasta `mexico`, com duas
  colunas: nome no MxApp; nome no JetAccess. Ele manda mais que a regra automática.
- Códigos do MxApp sem de-para para o JetAccess ficam num SKU separado (MXAPP-...). A carga lista esses
  códigos em `mexico_sem_de_para.csv`: complete o `de_para_mxapp_jetaccess.csv` com eles.

Basta copiar a `carga_mexico.py` nova para `C:\dugraf_carga` e rodar a carga do México.

---

## México: cadastro de clientes (vendedor atual e RFC)

Nas análises de negócio, a venda aparece para o vendedor ATUAL do cliente (no histórico continua quem vendeu).

1. Exporte do JetAccess o relatório de clientes e salve na pasta `mexico` (o nome tem que conter
   `clients_report`, ex.: `rpt_clients_report.xlsx`). A carga usa as colunas **Cliente**, **Compañía**,
   **Vendedor** e **RFC**.
2. Rode a carga do México. Ela:
   - grava o vendedor de cada cliente em `dim_cliente_mx` (cliente sem vendedor, ou com "actualizar vendedor",
     fica com o vendedor da nota mais recente);
   - troca o nome dos clientes do histórico do MxApp pelo nome do JetAccess **pelo RFC** (razão social no
     MxApp, nome curto no JetAccess). RFC genérico de estrangeiro (`XEXX...`/`XAXX...`) não serve: esses ficam
     pela comparação de nomes.
3. Para corrigir um vendedor sem mexer no JetAccess: `vendedores_clientes_mx.csv` (ou `.xlsx`) na pasta
   `mexico`, com **cliente** e **vendedor**; ele manda mais que o relatório.

Sem nenhum dos dois arquivos, o vendedor atual é o da nota mais recente do cliente.

### Corrigir o vendedor do histórico do MxApp

Quando o MxApp gravou a venda no vendedor errado (o cliente sempre foi de outra pessoa), crie na pasta `mexico`
o arquivo `correcao_vendedor_historico_mx.csv` com **cliente** (nome como no JetAccess) e **vendedor** (o certo).
Todas as vendas do MxApp desse cliente passam para esse vendedor; o JetAccess não é mexido. O `carga.log` lista
o que foi trocado e avisa se algum nome do arquivo não existe no histórico.
