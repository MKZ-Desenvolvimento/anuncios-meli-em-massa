"""Pesquisa de palavras-chave (Mercado Livre + internet) e montagem de textos
respeitando as regras de tamanho de regras.py."""
import json
import re
import urllib.parse
import urllib.request
from collections import Counter

import regras
from meli_api import ErroAPI

STOPWORDS = {
    "a", "o", "as", "os", "de", "da", "do", "das", "dos", "e", "em", "com", "para", "por", "p", "c",
    "um", "uma", "no", "na", "nos", "nas", "ao", "que", "se", "ou", "novo", "nova", "mercado",
    "livre", "mercadolivre", "comprar", "onde", "preco", "barato", "barata", "melhor", "loja",
}

# Peso de cada fonte na nota de uma palavra.
PESOS = {"ml_autosuggest": 3, "ml_tendencias": 3, "ml_titulos": 2, "google": 1}


def palavras(texto):
    return [p for p in re.findall(r"[\wÀ-ÿ/]+", texto.lower()) if len(p) > 1 or p.isdigit()]


def google_suggest(termo):
    url = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode(
        {"client": "firefox", "hl": "pt-BR", "gl": "br", "ie": "utf-8", "oe": "utf-8", "q": termo})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode("utf-8", errors="replace"))[1]


class PesquisaSEO:
    def __init__(self, api, proibidas=(), marcas_bloqueadas=(), marca_propria=""):
        self.api = api
        self.proibidas = {regras.chave(p) for termo in proibidas for p in termo.split()}
        self.marcas_bloqueadas = {regras.chave(m) for m in marcas_bloqueadas}
        self.marca_propria = {regras.chave(p) for p in marca_propria.split()}

    def _marcas_da_categoria(self, categoria_id):
        """Marcas de uma palavra só listadas no atributo BRAND da categoria (concorrentes)."""
        try:
            valores = self.api.atributos_categoria(categoria_id).get("BRAND", {}).get("values") or []
        except (ErroAPI, OSError):
            return set()
        return {regras.chave(v["name"]) for v in valores if " " not in v["name"].strip()}

    def _util(self, palavra):
        """Palavra aproveitável em título automático: sem medidas (podem não ser do seu
        produto), sem marca de concorrente, sem stopword ou termo proibido."""
        k = regras.chave(palavra)
        if not k or k in STOPWORDS or k in self.proibidas or any(c.isdigit() for c in k):
            return False
        return k in self.marca_propria or k not in self.marcas_bloqueadas

    def _frase_util(self, frase):
        ps = palavras(frase)
        return all(self._util(p) or regras.chave(p) in STOPWORDS for p in ps)

    def pesquisar(self, semente, categoria_id=None):
        fontes, erros = {}, []

        def coletar(nome, func):
            try:
                fontes[nome] = func() or []
            except (ErroAPI, OSError, ValueError, KeyError) as e:
                fontes[nome] = []
                erros.append(f"{nome}: {e}")

        coletar("ml_autosuggest", lambda: self.api.autosuggest(semente))
        coletar("google", lambda: list(dict.fromkeys(
            s for sufixo in ("", " para", " de") for s in google_suggest(semente + sufixo))))
        if not categoria_id:
            try:
                prev = self.api.prever_categoria(semente)
                categoria_id = prev and prev["category_id"]
            except (ErroAPI, OSError) as e:
                erros.append(f"categoria: {e}")
        if categoria_id:
            self.marcas_bloqueadas |= self._marcas_da_categoria(categoria_id)
            base = {regras.chave(p) for p in palavras(semente)}
            coletar("ml_tendencias", lambda: [t for t in self.api.tendencias(categoria_id)
                                              if base & {regras.chave(p) for p in palavras(t)}])
        coletar("ml_titulos", lambda: self.api.titulos_concorrentes(semente))

        nota = Counter()
        forma = {}  # grafia mais comum de cada palavra (com acento)
        for fonte, textos in fontes.items():
            for texto in textos:
                for p in set(palavras(texto)):
                    if self._util(p):
                        k = regras.chave(p)
                        nota[k] += PESOS[fonte]
                        forma.setdefault(k, Counter())[p] += 1

        def nota_frase(f):
            ps = [regras.chave(p) for p in palavras(f) if self._util(p)]
            return sum(nota[p] for p in ps) / (len(ps) or 1)

        frases = list(dict.fromkeys(f.lower() for f in
                                    fontes["ml_autosuggest"] + fontes.get("ml_tendencias", []) + fontes["google"]))
        frases = [f for f in frases if self._frase_util(f)]
        frases.sort(key=nota_frase, reverse=True)
        return {
            "semente": semente,
            "categoria_id": categoria_id,
            "frases": frases[:30],
            "palavras": [(forma[k].most_common(1)[0][0], n) for k, n in nota.most_common(60)],
            "qtd_por_fonte": {k: len(v) for k, v in fontes.items()},
            "erros": erros,
        }


NOTA_MINIMA = 2  # palavra precisa de 2+ pontos (fonte do ML ou 2+ buscas no Google)


def montar_titulo(tipo, nome_base, pesquisa, extras=()):
    """Título com os dados do produto (nome_base, extras) + palavras-chave de maior nota,
    até caber na faixa do tipo.

    Retorna (titulo, erro, revisar): `revisar` lista as palavras vindas só da pesquisa,
    que alguém precisa confirmar que valem para o produto (ex.: 'indução', 'cerâmica')."""
    faixa = regras.faixa_titulo(tipo)
    nota = {regras.raiz(p): n for p, n in pesquisa["palavras"]}
    fatos = {regras.raiz(p) for t in [nome_base, *extras] for p in regras.normalizar(t).split(" ")}
    aceita = lambda p: regras.raiz(p) in fatos or nota.get(regras.raiz(p), 0) >= NOTA_MINIMA
    tokens = [p for p, n in pesquisa["palavras"] if n >= NOTA_MINIMA]
    frases = [f for f in pesquisa["frases"]
              if all(aceita(p) or p.lower() in regras.MINUSCULAS for p in f.split())]
    if tipo == "lista":
        partes = list(extras) + tokens
    else:  # catálogo: título longo, usa dados do produto e frases inteiras de busca
        partes = list(extras) + frases + tokens
    texto = regras.encaixar(partes, faixa, base=nome_base)
    if texto is None:
        parcial = regras.encaixar(partes, (0, faixa[1]), base=nome_base) or nome_base
        return None, (f"palavras-chave insuficientes para {faixa[0]}-{faixa[1]} caracteres "
                      f"(chegou a {len(parcial)}): '{parcial}'. Acrescente atributos (attr:...) "
                      f"ou escreva o título com a skill seo-meli."), []
    revisar = [p for p in texto.split(" ")
               if p.lower() not in regras.MINUSCULAS and regras.raiz(p) not in fatos]
    return regras.formatar_titulo(texto), None, revisar


def montar_texto_livre(valor, pesquisa):
    """Encaixa um campo de texto livre em 20-30 caracteres. Retorna (texto, erro)."""
    complementos = [p for p, n in pesquisa["palavras"] if n >= NOTA_MINIMA]
    texto = regras.ajustar_texto_livre(valor, complementos)
    if texto is None:
        return None, f"não foi possível encaixar '{valor}' em 20-30 caracteres"
    return texto[:1].upper() + texto[1:], None
