"""Cliente mínimo da API do Mercado Livre (só biblioteca padrão do Python).

Credenciais e token ficam FORA do Google Drive, em %USERPROFILE%\\.anuncios_meli\\
(ou na pasta indicada pela variável ANUNCIOS_MELI_SEGREDOS), para não sincronizar segredos.
"""
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API = "https://api.mercadolibre.com"
AUTH = "https://auth.mercadolivre.com.br/authorization"
AUTOSUGGEST = "https://http2.mlstatic.com/resources/sites/MLB/autosuggest"
SITE = "MLB"
UA = "anuncios-meli-em-massa/1.0"

PASTA_SEGREDOS = Path(os.environ.get("ANUNCIOS_MELI_SEGREDOS", Path.home() / ".anuncios_meli"))
ARQ_CREDENCIAIS = PASTA_SEGREDOS / "credenciais.env"
ARQ_TOKEN = PASTA_SEGREDOS / "token.json"


class ErroAPI(Exception):
    def __init__(self, status, corpo, url):
        self.status, self.corpo, self.url = status, corpo, url
        super().__init__(f"HTTP {status} em {url}: {corpo}")


def _ler_env(caminho):
    valores = {}
    if caminho.exists():
        for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
            linha = linha.strip()
            if linha and not linha.startswith("#") and "=" in linha:
                k, v = linha.split("=", 1)
                valores[k.strip()] = v.strip().strip('"')
    return valores


class MeliAPI:
    def __init__(self):
        self.cred = _ler_env(ARQ_CREDENCIAIS)
        for k in ("ML_CLIENT_ID", "ML_CLIENT_SECRET", "ML_REDIRECT_URI"):
            if os.environ.get(k):
                self.cred[k] = os.environ[k]
        self._token = json.loads(ARQ_TOKEN.read_text(encoding="utf-8")) if ARQ_TOKEN.exists() else None
        self._cache = {}

    # ---------- autenticação ----------
    @property
    def autenticado(self):
        return bool(self._token)

    def _credencial(self, nome):
        if not self.cred.get(nome):
            raise SystemExit(f"Falta {nome} em {ARQ_CREDENCIAIS} (veja o README).")
        return self.cred[nome]

    def url_autorizacao(self):
        q = urllib.parse.urlencode({
            "response_type": "code",
            "client_id": self._credencial("ML_CLIENT_ID"),
            "redirect_uri": self._credencial("ML_REDIRECT_URI"),
        })
        return f"{AUTH}?{q}"

    def trocar_codigo(self, codigo):
        self._pedir_token({
            "grant_type": "authorization_code",
            "code": codigo,
            "redirect_uri": self._credencial("ML_REDIRECT_URI"),
        })

    def _renovar(self):
        self._pedir_token({"grant_type": "refresh_token", "refresh_token": self._token["refresh_token"]})

    def _pedir_token(self, campos):
        campos |= {"client_id": self._credencial("ML_CLIENT_ID"),
                   "client_secret": self._credencial("ML_CLIENT_SECRET")}
        dados = self._http("POST", f"{API}/oauth/token", urllib.parse.urlencode(campos).encode(),
                           {"Content-Type": "application/x-www-form-urlencoded"})
        dados["expira_em"] = time.time() + dados.get("expires_in", 21600) - 300
        PASTA_SEGREDOS.mkdir(parents=True, exist_ok=True)
        ARQ_TOKEN.write_text(json.dumps(dados, indent=2), encoding="utf-8")
        self._token = dados

    def _cabecalho_auth(self):
        if not self._token:
            return {}
        if time.time() > self._token.get("expira_em", 0):
            self._renovar()
        return {"Authorization": f"Bearer {self._token['access_token']}"}

    # ---------- HTTP ----------
    def _http(self, metodo, url, corpo=None, cabecalhos=None, tentativas=4):
        cabecalhos = {"User-Agent": UA, "Accept": "application/json", **(cabecalhos or {})}
        for tentativa in range(tentativas):
            req = urllib.request.Request(url, data=corpo, headers=cabecalhos, method=metodo)
            try:
                with urllib.request.urlopen(req, timeout=40) as resp:
                    texto = resp.read().decode("utf-8", errors="replace")
                    return json.loads(texto) if texto.strip() else None
            except urllib.error.HTTPError as e:
                texto = e.read().decode("utf-8", errors="replace")
                if e.code in (429, 500, 502, 503, 504) and tentativa < tentativas - 1:
                    time.sleep(2 ** tentativa)
                    continue
                try:
                    texto = json.loads(texto)
                except ValueError:
                    pass
                raise ErroAPI(e.code, texto, url) from None
            except urllib.error.URLError:
                if tentativa == tentativas - 1:
                    raise
                time.sleep(2 ** tentativa)

    def requisitar(self, metodo, caminho, json_corpo=None, corpo=None, cabecalhos=None, auth=True):
        url = caminho if caminho.startswith("http") else API + caminho
        cab = dict(cabecalhos or {})
        if json_corpo is not None:
            corpo = json.dumps(json_corpo, ensure_ascii=False).encode("utf-8")
            cab["Content-Type"] = "application/json"
        if auth:
            cab |= self._cabecalho_auth()
        try:
            return self._http(metodo, url, corpo, cab)
        except ErroAPI as e:
            if e.status == 401 and auth and self._token:
                self._renovar()
                cab |= self._cabecalho_auth()
                return self._http(metodo, url, corpo, cab)
            raise

    def get(self, caminho, **params):
        if params:
            caminho += ("&" if "?" in caminho else "?") + urllib.parse.urlencode(params)
        return self.requisitar("GET", caminho)

    def _cacheado(self, chave, func):
        if chave not in self._cache:
            self._cache[chave] = func()
        return self._cache[chave]

    # ---------- consultas ----------
    def usuario(self):
        return self.get("/users/me")

    def prever_categoria(self, termo):
        r = self.get(f"/sites/{SITE}/domain_discovery/search", q=termo, limit=1)
        return r[0] if r else None

    def categoria(self, categoria_id):
        return self._cacheado(("cat", categoria_id), lambda: self.get(f"/categories/{categoria_id}"))

    def atributos_categoria(self, categoria_id):
        return self._cacheado(("attr", categoria_id),
                              lambda: {a["id"]: a for a in self.get(f"/categories/{categoria_id}/attributes")})

    def tendencias(self, categoria_id):
        return [t["keyword"] for t in self.get(f"/trends/{SITE}/{categoria_id}") or []]

    def autosuggest(self, termo):
        r = self.requisitar("GET", AUTOSUGGEST + "?" + urllib.parse.urlencode(
            {"showFilters": "true", "limit": 10, "api_version": 2, "q": termo}), auth=False,
            cabecalhos={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/140.0 Safari/537.36",
                        "Origin": "https://www.mercadolivre.com.br",
                        "Referer": "https://www.mercadolivre.com.br/"})
        return [s["q"] for s in (r or {}).get("suggested_queries", [])]

    def titulos_concorrentes(self, termo, limite=50):
        r = self.get(f"/sites/{SITE}/search", q=termo, limit=limite)
        return [x["title"] for x in (r or {}).get("results", [])]

    def buscar_produto_catalogo(self, termo):
        r = self.get("/products/search", status="active", site_id=SITE, q=termo)
        return [{"id": p["id"], "nome": p.get("name")} for p in (r or {}).get("results", [])]

    # ---------- escrita ----------
    def enviar_imagem(self, caminho):
        caminho = Path(caminho)
        limite = uuid.uuid4().hex
        mime = mimetypes.guess_type(caminho.name)[0] or "image/jpeg"
        corpo = (f'--{limite}\r\nContent-Disposition: form-data; name="file"; '
                 f'filename="imagem{caminho.suffix.lower()}"\r\nContent-Type: {mime}\r\n\r\n').encode()
        corpo += caminho.read_bytes() + f"\r\n--{limite}--\r\n".encode()
        r = self.requisitar("POST", "/pictures/items/upload", corpo=corpo,
                            cabecalhos={"Content-Type": f"multipart/form-data; boundary={limite}"})
        return r["id"]

    def validar_item(self, payload):
        """POST /items/validate: confere o anúncio no ML sem publicar (204 = ok)."""
        return self.requisitar("POST", "/items/validate", json_corpo=payload)

    def criar_item(self, payload):
        return self.requisitar("POST", "/items", json_corpo=payload)

    def criar_descricao(self, item_id, texto):
        return self.requisitar("POST", f"/items/{item_id}/description", json_corpo={"plain_text": texto})
