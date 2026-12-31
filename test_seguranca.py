"""Regressões da revisão de segurança de 2026-12-31 (prova antes, teste depois)."""
import json, threading, unittest, urllib.error, urllib.request

def chamar(porta, metodo, rota, dados=None, headers=None, bruto=None):
    req = urllib.request.Request(f"http://127.0.0.1:{porta}{rota}", method=metodo,
        data=bruto if bruto is not None else (json.dumps(dados).encode() if dados is not None else None),
        headers={"Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=5) as r: return r.status
    except urllib.error.HTTPError as e: return e.code

class Servidor:
    def __init__(self, srv):
        self.srv = srv; self.porta = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    def fechar(self): self.srv.shutdown(); self.srv.server_close()

from estoque import Loja
from servidor import criar_servidor

class TestSeguranca(unittest.TestCase):
    def test_quantidade_negativa_nao_cria_estoque(self):
        loja = Loja(); pid = loja.cadastrar("item", 1)
        with self.assertRaises(ValueError): loja.comprar(pid, -5)
        with self.assertRaises(ValueError): loja.comprar(pid, 0)
        with self.assertRaises(ValueError): loja.cadastrar("x", -1)
        self.assertEqual(loja.estoque(pid), 1)
    def test_sem_api_token_nao_abre_e_corpo_gigante_400(self):
        s = Servidor(criar_servidor(porta=0, servico=Loja(), token=""))
        try: self.assertEqual(chamar(s.porta, "POST", "/produtos", {"nome": "x", "estoque": 1}), 401)
        finally: s.fechar()
        s = Servidor(criar_servidor(porta=0, servico=Loja(), token="t"))
        try: self.assertEqual(chamar(s.porta, "POST", "/produtos", bruto=b"x" * 70000,
                                     headers={"Authorization": "Bearer t"}), 400)
        finally: s.fechar()
    def test_rate_limit_nao_fura_rotacionando_header(self):
        s = Servidor(criar_servidor(porta=0, servico=Loja(), token="t", limite_taxa=2))
        try:
            codigos = [chamar(s.porta, "GET", "/metricas",
                              headers={"Authorization": f"Bearer rot{i}"}) for i in range(4)]
            self.assertIn(429, codigos)
        finally: s.fechar()

if __name__ == "__main__": unittest.main()
