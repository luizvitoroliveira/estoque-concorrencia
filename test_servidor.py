import json, threading, unittest, urllib.request, urllib.error
from servidor import criar_servidor

class TestServidorEstoque(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servidor = criar_servidor(porta=0, token="segredo-teste")
        cls.porta = cls.servidor.server_address[1]
        threading.Thread(target=cls.servidor.serve_forever, daemon=True).start()
    @classmethod
    def tearDownClass(cls): cls.servidor.shutdown()

    def chamar(self, metodo, rota, dados=None, token="segredo-teste"):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.porta}{rota}", method=metodo,
            data=json.dumps(dados).encode() if dados is not None else None,
            headers={"Content-Type": "application/json",
                     **({"Authorization": f"Bearer {token}"} if token else {})})
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_fluxo_compra_e_conflito(self):
        status, dados = self.chamar("POST", "/produtos", {"nome": "iPhone", "estoque": 1})
        self.assertEqual(status, 201)
        pid = dados["produto_id"]
        status, _ = self.chamar("POST", "/compras", {"produto_id": pid})
        self.assertEqual(status, 201)
        status, dados = self.chamar("POST", "/compras", {"produto_id": pid})
        self.assertEqual((status, dados["erro"]), (409, "estoque insuficiente"))
        status, dados = self.chamar("GET", f"/produtos/{pid}", token=None)
        self.assertEqual((status, dados["estoque"]), (200, 0))
    def test_escrita_sem_token_rejeita(self):
        status, _ = self.chamar("POST", "/produtos", {"nome": "x", "estoque": 1}, token=None)
        self.assertEqual(status, 401)
if __name__ == "__main__": unittest.main()
