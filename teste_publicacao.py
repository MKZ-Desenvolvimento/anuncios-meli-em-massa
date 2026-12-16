"""Testes do fluxo de publicação com uma API falsa (sem internet).
Rode: python -m unittest teste_publicacao -v"""
import argparse
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import anuncios
import montagem
from meli_api import ErroAPI


class APIFalsa:
    def __init__(self, descricao_falha=False):
        self.descricao_falha = descricao_falha
        self.criados = []

    def atributos_categoria(self, categoria_id):
        return {}

    def categoria(self, categoria_id):
        return {"id": categoria_id}

    def enviar_imagem(self, caminho):
        return "IMG1"

    def criar_item(self, payload):
        self.criados.append(payload)
        return {"id": "MLB1", "permalink": "https://exemplo.com.br/MLB1"}

    def criar_descricao(self, item_id, texto):
        if self.descricao_falha:
            raise ErroAPI(400, "falha simulada", "/description")


class TestePublicacao(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pasta = Path(tmp.name)
        imagens = self.pasta / "imagens" / "SKU-1"
        imagens.mkdir(parents=True)
        (imagens / "01.jpg").write_bytes(b"x")
        config = json.loads((anuncios.PASTA / "config.json").read_text(encoding="utf-8"))
        self.config = config | {"pasta_imagens": str(self.pasta / "imagens")}
        saida = self.pasta / "saida"
        for nome, valor in {"SAIDA": saida, "PUBLICADOS": saida / "publicados.csv",
                            "CACHE_IMAGENS": saida / "imagens_enviadas.json"}.items():
            p = mock.patch.object(anuncios, nome, valor)
            p.start()
            self.addCleanup(p.stop)

    def publicar(self, api, confirmar=True, **campos):
        linha = {"sku": "SKU-1", "tipo": "lista", "categoria_id": "MLB0", "preco": "89,90",
                 "estoque": "5", "titulo": "x" * 55, "descricao": "d" * 25} | campos
        planilha = self.pasta / "produtos.csv"
        montagem.salvar_planilha([linha], planilha)
        args = argparse.Namespace(planilha=planilha, confirmar=confirmar)
        with contextlib.redirect_stdout(io.StringIO()):
            anuncios.cmd_publicar(args, api, self.config)

    def registros(self):
        with open(anuncios.PUBLICADOS, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f, delimiter=";"))

    def test_sem_confirmar_nao_publica(self):
        api = APIFalsa()
        with self.assertRaises(SystemExit):
            self.publicar(api, confirmar=False)
        self.assertEqual(api.criados, [])

    def test_linha_fora_da_regra_e_bloqueada(self):
        api = APIFalsa()
        self.publicar(api, titulo="curto")
        self.assertEqual(api.criados, [])
        self.assertIn("bloqueado", self.registros()[0]["status"])

    def test_sku_publicado_nao_repete(self):
        api = APIFalsa()
        self.publicar(api)
        self.publicar(api)
        self.assertEqual(len(api.criados), 1)
        self.assertEqual(api.criados[0]["price"], 89.9)

    def test_falha_na_descricao_nao_duplica_anuncio(self):
        api = APIFalsa(descricao_falha=True)
        self.publicar(api)
        self.publicar(api)
        self.assertEqual(len(api.criados), 1)
        self.assertEqual(self.registros()[0]["item_id"], "MLB1")


if __name__ == "__main__":
    unittest.main()
