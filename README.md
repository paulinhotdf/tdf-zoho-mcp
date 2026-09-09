# TDF MCP Server

Servidor MCP unificado da Tudo de Filtro, rodando no Railway com transporte
Streamable HTTP.

Módulos:

| Módulo | O que faz |
| --- | --- |
| Zoho CRM | buscar, criar e atualizar registros |
| Zoho Cliq | enviar mensagens, listar canais |
| Zoho Analytics | workspaces, views, SQL |
| Google Ads | verba por campanha, grupo de anúncios e asset group |
| Meta Ads | verba por campanha e conjunto de anúncios |

Os módulos de mídia só são registrados quando as credenciais estão presentes.
Sem elas, o servidor sobe normalmente apenas com o Zoho — nada quebra.
O endpoint `/health` mostra o que carregou de fato.

## Variáveis de ambiente

### Zoho (obrigatórias)

| Variável | Descrição |
| --- | --- |
| `ZOHO_CLIENT_ID` | Client ID do OAuth2 |
| `ZOHO_CLIENT_SECRET` | Client secret do OAuth2 |
| `ZOHO_REFRESH_TOKEN` | Refresh token (escopos de CRM + Analytics) |
| `ZOHO_CLIQ_REFRESH_TOKEN` | Refresh token do Cliq (opcional) |
| `ZOHO_ANALYTICS_ORG_ID` | Org do Analytics (opcional, detectada sozinha) |
| `PORT` | Porta — o Railway fornece |

### Google Ads (opcionais)

| Variável | Descrição |
| --- | --- |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | Developer token da API, em API Center |
| `GOOGLE_ADS_CLIENT_ID` | Client ID OAuth2 do Google Cloud |
| `GOOGLE_ADS_CLIENT_SECRET` | Client secret OAuth2 |
| `GOOGLE_ADS_REFRESH_TOKEN` | Refresh token com escopo `adwords` |
| `GOOGLE_ADS_CUSTOMER_ID` | Conta de anúncios padrão (só dígitos) |
| `GOOGLE_ADS_LOGIN_CUSTOMER_ID` | Conta MCC/gerente, se a conta estiver sob uma |
| `GOOGLE_ADS_API_VERSION` | Versão da API (padrão `v21`) |

O `GOOGLE_ADS_LOGIN_CUSTOMER_ID` é o que costuma faltar: se a conta está
dentro de um MCC, sem ele a API responde erro de permissão.

### Meta Ads (opcionais)

| Variável | Descrição |
| --- | --- |
| `META_ACCESS_TOKEN` | Token de longa duração ou de system user |
| `META_AD_ACCOUNT_ID` | Conta de anúncios padrão (`act_123` ou só os dígitos) |
| `META_API_VERSION` | Versão da Graph API (padrão `v21.0`) |

O token precisa da permissão `ads_read`. Token de system user não expira e é o
recomendado para servidor.

## Como a verba por produto é calculada

Verba de um produto raramente mora só em campanha com o nome dele. Boa parte
vive em grupo de anúncios dentro de campanha de nome genérico — no Google
principalmente. As ferramentas `google_ads_spend_by_term` e
`meta_ads_spend_by_term` resolvem isso em três níveis:

1. Nome da **campanha** casa com o termo → a campanha inteira conta.
2. Se não casou, nome do **grupo de anúncios** / **conjunto** casa → só aqueles
   grupos contam.
3. Se não casou, nome do **asset group** casa (Performance Max) → só aqueles.

Campanha que já casou pelo nome nunca é recontada no nível de grupo, então o
total não conta duas vezes. O casamento ignora acento e caixa, e aceita vários
termos separados por vírgula.

### `match_mode`: `any` ou `all`

Com vários termos, `any` (padrão) conta o que casar com **pelo menos um** —
serve para "bebedouro,purificador", que são produtos irmãos.

Já para cruzar produto **com** praça, `any` infla o número nos dois sentidos:
soma toda campanha da praça, inclusive de outros produtos, e todo o produto de
outras praças. Para isso existe `all`, que exige **todos** os termos e, no
nível de grupo, testa nome da campanha e nome do grupo **juntos**. Assim um
grupo "Bebedouro" dentro de uma campanha "Mococa" casa, sem arrastar a praça
inteira.

Com a mesma conta de exemplo, `bebedouro,mococa` dá R$ 3.700 em `all` e
R$ 7.700 em `any` — mais que o dobro.

A resposta separa quanto veio de campanha e quanto veio de grupo dentro de
campanha genérica, traz o total da conta no período para comparação, e lista em
`uninspected_campaigns` as campanhas com verba que não expuseram grupos para
inspeção — se alguma delas anuncia o produto, a verba dela **não** está no
total.

Exemplo — bebedouro em agosto:

```
# todo bebedouro, em qualquer praça
google_ads_spend_by_term(start_date="2026-08-01",
                         end_date="2026-08-31",
                         terms="bebedouro")

# só bebedouro de Mococa
google_ads_spend_by_term(start_date="2026-08-01",
                         end_date="2026-08-31",
                         terms="bebedouro,mococa",
                         match_mode="all")
```

## Rodando local

```bash
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
PORT=8000 python server.py
curl localhost:8000/health
```

> O `mcp` está travado em `<2` de propósito. A versão 2.x renomeou
> `FastMCP` para `MCPServer` e quebra o import do `server.py`. Só suba o teto
> junto com a migração da API.
