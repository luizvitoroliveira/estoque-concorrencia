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
