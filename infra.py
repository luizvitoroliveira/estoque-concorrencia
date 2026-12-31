"""Infraestrutura compartilhada: migrações versionadas, métricas, rate limit.

Somente biblioteca padrão. Cada repositório carrega a própria cópia para
continuar executável sozinho (sem pacote compartilhado entre projetos).
"""
import os, threading, time
from collections import Counter, defaultdict, deque

def aplicar_migracoes(db, pasta):
    """Aplica migrations/*.sql em ordem, uma vez cada (tabela schema_migrations).

    Idempotente: rodar de novo não reaplica nem quebra banco existente.
    Retorna a lista de versões aplicadas nesta chamada.
    """
    db.execute("""CREATE TABLE IF NOT EXISTS schema_migrations(
        versao TEXT PRIMARY KEY, aplicada_em TEXT DEFAULT CURRENT_TIMESTAMP)""")
    aplicadas = {linha[0] for linha in db.execute("SELECT versao FROM schema_migrations")}
    novas = []
    if os.path.isdir(pasta):
        for nome in sorted(os.listdir(pasta)):
            if not nome.endswith(".sql") or nome in aplicadas:
                continue
            with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
                db.executescript(arquivo.read())
            db.execute("INSERT INTO schema_migrations(versao) VALUES(?)", (nome,))
            novas.append(nome)
    db.commit()
    return novas

class Metricas:
    """Contadores em memória: total, por status e por rota."""
    def __init__(self):
        self._lock = threading.Lock()
        self.total = 0
        self.por_status = Counter()
        self.por_rota = Counter()
    def registrar(self, rota, status):
        with self._lock:
            self.total += 1
            self.por_status[str(status)] += 1
            # Teto de rotas distintas: path inventado não infla a memória.
            if rota not in self.por_rota and len(self.por_rota) >= 100:
                rota = "outras"
            self.por_rota[rota] += 1
    def snapshot(self):
        with self._lock:
            return {"total_requisicoes": self.total,
                    "por_status": dict(self.por_status),
                    "por_rota": dict(self.por_rota)}

class LimitadorTaxa:
    """Janela deslizante por chave (token ou IP): no máximo `limite`
    requisições em `janela_segundos`. Retorna (permitido, retry_after)."""
    def __init__(self, limite=60, janela_segundos=60):
        self.limite = limite
        self.janela = janela_segundos
        self._lock = threading.Lock()
        self._historico = defaultdict(deque)
    def permitir(self, chave, agora=None):
        agora = time.monotonic() if agora is None else agora
        with self._lock:
            if len(self._historico) > 1000:  # limpa chaves expiradas
                for k in [k for k, f in self._historico.items()
                          if not f or agora - f[-1] >= self.janela]:
                    del self._historico[k]
            fila = self._historico[chave]
            while fila and agora - fila[0] >= self.janela:
                fila.popleft()
            if len(fila) >= self.limite:
                return False, max(1, int(self.janela - (agora - fila[0])) + 1)
            fila.append(agora)
            return True, 0
