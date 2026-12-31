"""Estoque com controle de concorrência.

Regra de negócio: com 1 unidade e 2 compras simultâneas, só uma consegue.
A retirada é atômica no banco (UPDATE ... WHERE estoque >= qtd) e a
transação junta estoque + pedido: se algo falhar, desfaz tudo.
"""
import os, sqlite3, threading
from infra import aplicar_migracoes

class EstoqueInsuficiente(Exception): pass

class Loja:
    def __init__(self, db=":memory:"):
        self.db=sqlite3.connect(db, check_same_thread=False)
        self.lock=threading.Lock()
        aplicar_migracoes(self.db, os.path.join(os.path.dirname(__file__), "migrations"))
    def cadastrar(self, nome, estoque):
        if not isinstance(nome, str) or not nome.strip():
            raise ValueError("nome obrigatório")
        if isinstance(estoque, bool) or not isinstance(estoque, int) or estoque < 0:
            raise ValueError("estoque deve ser inteiro >= 0")
        cur=self.db.execute("INSERT INTO produtos(nome,estoque) VALUES(?,?)",(nome,estoque))
        self.db.commit(); return cur.lastrowid
    def comprar(self, produto_id, quantidade=1):
        # Quantidade negativa "comprava" e aumentava o estoque
        # (UPDATE estoque=estoque-(-5)) — revisão 2026-12-31.
        if isinstance(quantidade, bool) or not isinstance(quantidade, int) or quantidade <= 0:
            raise ValueError("quantidade deve ser inteiro > 0")
        if isinstance(produto_id, bool) or not isinstance(produto_id, int) or produto_id <= 0:
            raise ValueError("produto_id inválido")
        with self.lock:
            try:
                cur=self.db.execute(
                    "UPDATE produtos SET estoque=estoque-? WHERE id=? AND estoque>=?",
                    (quantidade, produto_id, quantidade))
                if cur.rowcount==0:
                    raise EstoqueInsuficiente("sem estoque suficiente")
                cur=self.db.execute("INSERT INTO pedidos(produto_id,quantidade) VALUES(?,?)",
                                    (produto_id, quantidade))
                self.db.commit()
                return cur.lastrowid
            except Exception:
                self.db.rollback(); raise
    def estoque(self, produto_id):
        return self.db.execute("SELECT estoque FROM produtos WHERE id=?",(produto_id,)).fetchone()[0]
