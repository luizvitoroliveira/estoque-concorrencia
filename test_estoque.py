import threading, unittest
from estoque import Loja, EstoqueInsuficiente

class TestEstoque(unittest.TestCase):
    def test_duas_compras_simultaneas_uma_unidade(self):
        loja=Loja(); pid=loja.cadastrar("iPhone",1)
        resultados=[]
        def tentar():
            try: loja.comprar(pid); resultados.append("ok")
            except EstoqueInsuficiente: resultados.append("sem estoque")
        threads=[threading.Thread(target=tentar) for _ in range(2)]
        [t.start() for t in threads]; [t.join() for t in threads]
        self.assertEqual(sorted(resultados),["ok","sem estoque"])
        self.assertEqual(loja.estoque(pid),0)
    def test_compra_sem_estoque_nao_cria_pedido(self):
        loja=Loja(); pid=loja.cadastrar("iPhone",0)
        with self.assertRaises(EstoqueInsuficiente): loja.comprar(pid)
if __name__=="__main__": unittest.main()
