"""Testes das regras de tamanho. Rode: python -m unittest teste_regras -v"""
import unittest

import regras
import seo

PESQUISA = {
    "frases": ["pote hermetico de vidro com tampa", "pote vidro tampa bambu", "potes para mantimentos"],
    "palavras": [(p, 10) for p in ["pote", "hermético", "vidro", "tampa", "bambu", "mantimentos",
                                   "cozinha", "organizador", "conjunto", "transparente", "microondas",
                                   "freezer", "forno", "retangular", "redondo", "empilhável", "resistente",
                                   "borossilicato", "armazenar", "alimentos", "despensa", "livre", "bpa",
                                   "lava", "louças", "marmita", "fitness", "vedação", "silicone"]],
}


class TesteRegras(unittest.TestCase):
    def test_faixas(self):
        self.assertIsNone(regras.checar_titulo("x" * 50, "lista"))
        self.assertIsNone(regras.checar_titulo("x" * 60, "lista"))
        self.assertIsNotNone(regras.checar_titulo("x" * 49, "lista"))
        self.assertIsNotNone(regras.checar_titulo("x" * 61, "lista"))
        self.assertIsNone(regras.checar_titulo("x" * 150, "catalogo"))
        self.assertIsNotNone(regras.checar_titulo("x" * 201, "catalogo"))
        self.assertIsNone(regras.checar_texto_livre("d", "x" * 20))
        self.assertIsNotNone(regras.checar_texto_livre("d", "x" * 31))
        self.assertIsNotNone(regras.checar_texto_livre("d", ""))

    def test_espacos_nao_contam_em_duplicidade(self):
        self.assertIsNotNone(regras.checar_texto_livre("d", "  " + "a " * 10 + "   "))  # 19 após limpar
        self.assertEqual(len(regras.normalizar("  a   b  ")), 3)

    def test_titulo_lista(self):
        t, erro, _ = seo.montar_titulo("lista", "Kit 3 Potes Herméticos de Vidro", PESQUISA, ["Minha Marca"])
        self.assertIsNone(erro, erro)
        self.assertTrue(50 <= len(t) <= 60, (len(t), t))

    def test_titulo_catalogo(self):
        t, erro, _ = seo.montar_titulo("catalogo", "Kit 3 Potes Herméticos de Vidro", PESQUISA, ["Minha Marca"])
        self.assertIsNone(erro, erro)
        self.assertTrue(150 <= len(t) <= 200, (len(t), t))

    def test_texto_livre_curto_e_longo(self):
        for valor in ["Pote", "Kit de potes herméticos de vidro com tampa de bambu natural"]:
            t, erro = seo.montar_texto_livre(valor, PESQUISA)
            self.assertIsNone(erro, erro)
            self.assertTrue(20 <= len(t) <= 30, (len(t), t))

    def test_sem_palavras_suficientes_da_erro(self):
        t, erro, _ = seo.montar_titulo("catalogo", "Pote", {"frases": [], "palavras": [("vidro", 1)]})
        self.assertIsNone(t)
        self.assertIn("150-200", erro)


if __name__ == "__main__":
    unittest.main()
