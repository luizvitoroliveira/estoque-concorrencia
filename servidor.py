"""Servidor HTTP JSON (biblioteca padrão) com logs estruturados e token."""
import hmac, json, logging, os, time
from urllib.parse import urlsplit
from http.server import BaseHTTPRequestHandler, HTTPServer
from infra import LimitadorTaxa, Metricas

class JsonFormatter(logging.Formatter):
    def format(self, record):
        dados = {"nivel": record.levelname, "mensagem": record.getMessage(),
                 "logger": record.name}
        for campo in ("metodo", "rota", "status", "duracao_ms"):
            if hasattr(record, campo):
                dados[campo] = getattr(record, campo)
        return json.dumps(dados, ensure_ascii=False)

def configurar_logs(nome):
    logger = logging.getLogger(nome)
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False
    return logger

class HandlerBase(BaseHTTPRequestHandler):
    servico = None
    token = None
    metricas = Metricas()
    limitador = LimitadorTaxa()
    logger = configurar_logs("http")

    def log_message(self, *args):  # silencia log padrão; usamos o estruturado
        pass

    def _autorizado(self):
        # Fail-closed: sem API_TOKEN, nenhuma rota protegida abre.
        # (Antes: sem token = tudo liberado — revisão 2026-12-31.)
        if not self.token:
            return False
        enviado = self.headers.get("Authorization", "").removeprefix("Bearer ")
        return hmac.compare_digest(enviado.encode(), self.token.encode())

    def _responder(self, status, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)
        return status

    TAMANHO_MAX_CORPO = 65536  # 64 KiB: corpo maior é abuso, não uso

    def _corpo_json(self):
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
        except ValueError:
            raise ValueError("Content-Length inválido")
        if tamanho < 0 or tamanho > self.TAMANHO_MAX_CORPO:
            raise ValueError("corpo grande demais")
        bruto = self.rfile.read(tamanho) if tamanho else b"{}"
        dados = json.loads(bruto or b"{}")
        if not isinstance(dados, dict):
            raise ValueError("corpo deve ser um objeto JSON")
        return bruto, dados

    def _executar(self, metodo):
        self.path = urlsplit(self.path).path  # query não muda a rota
        inicio = time.perf_counter()
        try:
            if self.path != "/saude":
                # Chave é o IP: usar o header Authorization deixava
                # rotacionar o header e furar o limite (revisão 2026-12-31).
                chave = self.client_address[0]
                permitido, retry = self.limitador.permitir(chave)
                if not permitido:
                    status = self._responder(429, {"erro": "muitas requisições",
                                                   "retry_after_segundos": retry})
                    self.metricas.registrar(self.path, status)
                    return
            status = self.tratar(metodo)
        except (ValueError, KeyError, json.JSONDecodeError) as erro:
            status = self._responder(400, {"erro": str(erro)})
        except Exception:
            self.logger.exception("erro interno")
            status = self._responder(500, {"erro": "erro interno"})
        self.metricas.registrar(self.path, status)
        self.logger.info("requisicao", extra={
            "metodo": metodo, "rota": self.path, "status": status,
            "duracao_ms": round((time.perf_counter() - inicio) * 1000, 2)})

    def do_GET(self): self._executar("GET")
    def do_POST(self): self._executar("POST")

def servir(handler, porta=None):
    porta = porta if porta is not None else int(os.environ.get("PORT", "8000"))
    # HOST padrão só local; em container o compose define HOST=0.0.0.0
    # e publica a porta só em 127.0.0.1 do hospedeiro.
    host = os.environ.get("HOST", "127.0.0.1")
    servidor = HTTPServer((host, porta), handler)
    handler.logger.info(f"ouvindo em http://{host}:{porta}")
    return servidor

from estoque import Loja, EstoqueInsuficiente

class Handler(HandlerBase):
    logger = configurar_logs("estoque-concorrencia")

    def tratar(self, metodo):
        if metodo == "GET" and self.path == "/saude":
            return self._responder(200, {"status": "ok"})
        if metodo == "GET" and self.path == "/metricas":
            if not self._autorizado():
                return self._responder(401, {"erro": "token inválido"})
            return self._responder(200, self.metricas.snapshot())
        if metodo == "GET" and self.path.startswith("/produtos/"):
            produto_id = int(self.path.rsplit("/", 1)[1])
            try:
                return self._responder(200, {"produto_id": produto_id,
                                             "estoque": self.servico.estoque(produto_id)})
            except TypeError:
                return self._responder(404, {"erro": "produto não encontrado"})
        if not self._autorizado():
            return self._responder(401, {"erro": "token inválido"})
        if metodo == "POST" and self.path == "/produtos":
            _, dados = self._corpo_json()
            pid = self.servico.cadastrar(dados["nome"], dados["estoque"])
            return self._responder(201, {"produto_id": pid})
        if metodo == "POST" and self.path == "/compras":
            _, dados = self._corpo_json()
            try:
                pedido = self.servico.comprar(dados["produto_id"],
                                              dados.get("quantidade", 1))
            except EstoqueInsuficiente:
                return self._responder(409, {"erro": "estoque insuficiente"})
            return self._responder(201, {"pedido_id": pedido})
        return self._responder(404, {"erro": "rota não encontrada"})

def criar_servidor(porta=None, servico=None, token=None, limite_taxa=None):
    Handler.servico = servico or Loja(os.environ.get("DB_PATH", ":memory:"))
    Handler.token = token if token is not None else os.environ.get("API_TOKEN")
    Handler.metricas = Metricas()
    Handler.limitador = LimitadorTaxa(
        limite=limite_taxa if limite_taxa is not None
        else int(os.environ.get("RATE_LIMIT_POR_MINUTO", "60")))
    return servir(Handler, porta)

if __name__ == "__main__":
    criar_servidor().serve_forever()
