# Gestão de Estoque com Concorrência

Backend de estoque cuja regra central é concorrência: com 1 unidade e 2 compras simultâneas, só uma é aceita.

## Como resolve
Retirada atômica no banco (`UPDATE ... WHERE estoque >= quantidade`) dentro de transação que junta estoque e pedido — falhou, desfaz tudo.

## Tecnologias
Python 3.12 (biblioteca padrão), SQLite, unittest, Docker Compose, GitHub Actions.

## Como executar
```bash
python3 -m unittest -v   # inclui o teste de compras simultâneas
docker compose up         # sobe e roda os testes com um comando
```

## Limitações conhecidas
Lock em processo único; em produção com vários servidores, o controle fica só na transação do banco (a retirada atômica já está preparada para isso).

## Arquitetura
`estoque.py` (regra + transação SQLite) ← `servidor.py` (HTTP JSON, token nas escritas, logs estruturados). Leitura de estoque é pública; escrita exige `Authorization: Bearer <API_TOKEN>`.

## Endpoints
- `GET /saude` · `GET /produtos/{id}`
- `POST /produtos` — `{"nome": "...", "estoque": 1}`
- `POST /compras` — `{"produto_id": 1, "quantidade": 1}` → `409` se faltar estoque

```bash
API_TOKEN=segredo python3 servidor.py
```

## ADR-001 — Concorrência resolvida no banco, não na aplicação
**Decisão:** a retirada é um único `UPDATE ... WHERE estoque >= quantidade` dentro da transação do pedido. **Consequência:** mesmo com vários processos, só quem enxerga estoque retira; o lock em memória é só proteção extra do processo único, não a garantia.

## Infraestrutura (migrações, métricas, rate limit)
- `migrations/*.sql` versionadas e idempotentes: aplicadas em ordem na
  inicialização, registradas em `schema_migrations`, nunca reaplicadas.
- `GET /metricas` (com token): total de requisições, contadores por status
  e por rota, em memória.
- Rate limit por token/IP (janela deslizante, `RATE_LIMIT_POR_MINUTO`,
  padrão 60/min): excesso recebe `429` com `retry_after_segundos`.
  `/saude` fica fora do limite para health check não ser bloqueado.

## ADR-002 — Infra simples e provada antes de ferramenta pesada
**Decisão:** migrações SQL versionadas, métricas em memória e rate limit de
janela deslizante na biblioteca padrão, antes de adotar framework/ORM/fila.
**Consequência:** o comportamento fica demonstrável em teste sem dependência;
em troca, métricas somem no restart e o limite é por processo — trocar por
Prometheus/Redis só quando houver mais de uma instância.
