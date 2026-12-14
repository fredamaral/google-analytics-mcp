# Fork: Google Analytics MCP + Search Console (só leitura)

Este fork é o servidor oficial `googleanalytics/google-analytics-mcp` com quatro ferramentas a mais, todas só de leitura, que usam o mesmo login Google do conector:

| Ferramenta | O que faz | API |
| --- | --- | --- |
| `list_search_console_sites` | Lista as propriedades do Search Console que a conta vê | `GET webmasters/v3/sites` |
| `run_search_analytics_query` | Buscas, páginas, países e aparelhos com cliques, impressões, CTR e posição média | `POST webmasters/v3/sites/{site}/searchAnalytics/query` |
| `list_search_console_sitemaps` | Sitemaps enviados, com erros e avisos | `GET webmasters/v3/sites/{site}/sitemaps` |
| `inspect_search_console_url` | Como o Google vê uma URL (indexada, noindex, canônica, último rastreio). Não pede indexação | `POST v1/urlInspection/index:inspect` |

- Escopo extra pedido ao Google: `https://www.googleapis.com/auth/webmasters.readonly`.
- Liga com `ANALYTICS_MCP_SEARCH_CONSOLE=true` (o Dockerfile já liga). Com `false`, o servidor volta a ser igual ao oficial.
- O escopo do Search Console é opcional no login: se ele ficar desmarcado na tela do Google, as ferramentas do Analytics continuam funcionando e só as do Search Console dão erro.
- Arquivos mudados: `analytics_mcp/tools/search_console.py` (novo), `analytics_mcp/tools/client.py`, `analytics_mcp/coordinator.py`, `analytics_mcp/oauth.py`, `Dockerfile`, `tests/search_console_test.py` (novo).

Para puxar versões novas do oficial: `git fetch upstream && git merge upstream/main`. Os conflitos, se houver, ficam nesses poucos arquivos.
