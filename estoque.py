"""Estoque com controle de concorrência.

Regra de negócio: com 1 unidade e 2 compras simultâneas, só uma consegue.
A retirada é atômica no banco (UPDATE ... WHERE estoque >= qtd) e a
transação junta estoque + pedido: se algo falhar, desfaz tudo.
"""
import sqlite3, threading

class EstoqueInsuficiente(Exception): pass

class Loja:
    def __init__(self, db=":memory:"):
        self.db=sqlite3.connect(db, check_same_thread=False)
        self.lock=threading.Lock()
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS produtos(id INTEGER PRIMARY KEY, nome TEXT, estoque INTEGER);
        CREATE TABLE IF NOT EXISTS pedidos(id INTEGER PRIMARY KEY, produto_id INTEGER, quantidade INTEGER);
        """)
    def cadastrar(self, nome, estoque):
        cur=self.db.execute("INSERT INTO produtos(nome,estoque) VALUES(?,?)",(nome,estoque))
        self.db.commit(); return cur.lastrowid
    def comprar(self, produto_id, quantidade=1):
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
