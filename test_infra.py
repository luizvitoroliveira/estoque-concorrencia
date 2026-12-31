import json, threading, unittest, urllib.request, urllib.error
from infra import LimitadorTaxa, Metricas, aplicar_migracoes
import os, sqlite3

class TestInfra(unittest.TestCase):
    def test_migracoes_idempotentes_e_versionadas(self):
        db = sqlite3.connect(":memory:")
        pasta = os.path.join(os.path.dirname(__file__), "migrations")
        primeiras = aplicar_migracoes(db, pasta)
        self.assertEqual(primeiras, sorted(primeiras))
        self.assertGreaterEqual(len(primeiras), 2)
        self.assertEqual(aplicar_migracoes(db, pasta), [])  # 2a vez: nada reaplica
        versoes = [l[0] for l in db.execute("SELECT versao FROM schema_migrations ORDER BY versao")]
        self.assertEqual(versoes, primeiras)

    def test_limitador_janela_deslizante(self):
        lim = LimitadorTaxa(limite=2, janela_segundos=60)
        self.assertTrue(lim.permitir("a", agora=0)[0])
        self.assertTrue(lim.permitir("a", agora=1)[0])
        permitido, retry = lim.permitir("a", agora=2)
        self.assertFalse(permitido); self.assertGreater(retry, 0)
        self.assertTrue(lim.permitir("b", agora=2)[0])      # outra chave não bloqueia
        self.assertTrue(lim.permitir("a", agora=61)[0])     # janela passou

    def test_metricas_contadores(self):
        m = Metricas(); m.registrar("/saude", 200); m.registrar("/saude", 200); m.registrar("/x", 404)
        snap = m.snapshot()
        self.assertEqual(snap["total_requisicoes"], 3)
        self.assertEqual(snap["por_status"], {"200": 2, "404": 1})
        self.assertEqual(snap["por_rota"]["/saude"], 2)
class TestMetricasERateLimitHTTP(unittest.TestCase):
    def _subir(self, limite):
        from servidor import criar_servidor
        from estoque import Loja
        srv = criar_servidor(porta=0, servico=Loja(), token="segredo", limite_taxa=limite)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, srv.server_address[1]
    def _get(self, porta, rota, token="segredo"):
        req = urllib.request.Request(f"http://127.0.0.1:{porta}{rota}",
                                     headers={"Authorization": f"Bearer {token}"})
        try:
            with urllib.request.urlopen(req) as r: return r.status, json.load(r)
        except urllib.error.HTTPError as e: return e.code, json.load(e)
    def test_metricas_exige_token_e_conta(self):
        srv, porta = self._subir(60)
        try:
            self.assertEqual(self._get(porta, "/metricas", token="errado")[0], 401)
            status, dados = self._get(porta, "/metricas")
            self.assertEqual(status, 200)
            self.assertGreaterEqual(dados["total_requisicoes"], 1)
            self.assertIn("401", dados["por_status"])
        finally: srv.shutdown()
    def test_rate_limit_429(self):
        srv, porta = self._subir(2)
        try:
            codigos = [self._get(porta, "/metricas")[0] for _ in range(3)]
            self.assertEqual(codigos, [200, 200, 429])
        finally: srv.shutdown()
