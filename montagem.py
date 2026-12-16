"""Leitura da planilha, localização das imagens e montagem/validação do anúncio."""
import csv
from pathlib import Path

import regras

EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".webp"}

# Colunas fixas da planilha -> atributo do ML que elas preenchem.
COLUNA_ATRIBUTO = {"marca": "BRAND", "modelo": "MODEL", "gtin": "GTIN", "sku": "SELLER_SKU"}

COLUNAS = ["sku", "tipo", "nome_base", "semente", "categoria_id", "catalog_product_id", "preco",
           "estoque", "tipo_anuncio", "condicao", "marca", "modelo", "gtin", "pasta_imagens",
           "titulo", "descricao"]


# ---------- planilha ----------
def ler_planilha(caminho):
    bruto = Path(caminho).read_bytes()
    try:
        texto = bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        texto = bruto.decode("cp1252")  # CSV salvo pelo Excel em português
    delimitador = ";" if texto.splitlines()[0].count(";") >= texto.splitlines()[0].count(",") else ","
    linhas = list(csv.DictReader(texto.splitlines(), delimiter=delimitador))
    return [{(k or "").strip(): (v or "").strip() for k, v in l.items()} for l in linhas
            if any((v or "").strip() for v in l.values())]


def salvar_planilha(linhas, caminho):
    colunas = list(COLUNAS)
    for l in linhas:
        colunas += [k for k in l if k not in colunas]
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig: Excel abre com acentos
        w = csv.DictWriter(f, fieldnames=colunas, delimiter=";", extrasaction="ignore")
        w.writeheader()
        w.writerows(linhas)


def numero(valor):
    """'1.234,56' ou '1234.56' -> 1234.56"""
    v = str(valor).strip().replace("R$", "").strip()
    if "," in v:
        v = v.replace(".", "").replace(",", ".")
    return float(v)


def colunas_atributo(linha):
    """Colunas 'attr:COLOR' -> {'COLOR': 'Preto'}"""
    return {k.split(":", 1)[1].strip().upper(): v for k, v in linha.items()
            if k.lower().startswith("attr:") and v}


# ---------- imagens ----------
def pasta_imagens(linha, config):
    return Path(linha.get("pasta_imagens") or Path(config["pasta_imagens"]) / linha["sku"])


def listar_imagens(linha, config):
    pasta = pasta_imagens(linha, config)
    if not pasta.is_dir():
        return []
    arquivos = sorted(p for p in pasta.iterdir() if p.suffix.lower() in EXTENSOES_IMAGEM)
    return arquivos[: config["max_imagens"]]


# ---------- atributos ----------
def _atributo(id_, valor, meta, isentos):
    """Retorna (atributo_para_api, eh_texto_livre)."""
    valor = regras.normalizar(valor)
    for v in meta.get("values") or []:
        if regras.chave(v["name"]) == regras.chave(valor):
            return {"id": id_, "value_id": v["id"]}, False
    livre = meta.get("value_type") == "string" and id_ not in isentos
    return {"id": id_, "value_name": valor}, livre


def montar_atributos(linha, atributos_cat, isentos):
    """Retorna (atributos, campos_texto_livre, avisos)."""
    valores = {attr: linha.get(col) for col, attr in COLUNA_ATRIBUTO.items() if linha.get(col)}
    valores |= colunas_atributo(linha)
    atributos, livres, avisos = [], [], []
    for id_, valor in valores.items():
        meta = atributos_cat.get(id_)
        if meta is None:
            avisos.append(f"atributo {id_} não existe na categoria; ignorado")
            continue
        if (meta.get("tags") or {}).get("read_only"):
            continue  # preenchido pelo próprio ML (ex.: MODEL em algumas categorias)
        attr, livre = _atributo(id_, valor, meta, isentos)
        atributos.append(attr)
        if livre:
            livres.append((f"atributo {id_}", valor))
    return atributos, livres, avisos


# ---------- validação e payload ----------
def checar(linha, atributos_cat, categoria, config):
    """Confere as regras de texto e os dados mínimos. Retorna (erros, avisos)."""
    erros, avisos = [], []
    tipo = linha.get("tipo", "").lower()
    if tipo not in regras.TITULO:
        return [f"coluna tipo = '{linha.get('tipo')}': use 'lista' ou 'catalogo'"], []

    # Regra 1: título
    if e := regras.checar_titulo(linha.get("titulo"), tipo):
        erros.append(e)
    # Regra 2: todo texto livre fora o título
    _, livres, av = montar_atributos(linha, atributos_cat, set(config["atributos_isentos_regra_texto"]))
    avisos += av
    for rotulo, valor in [("descrição", linha.get("descricao"))] + livres:
        if e := regras.checar_texto_livre(rotulo, valor):
            erros.append(e)

    proibidas = [p for p in config["palavras_proibidas_titulo"]
                 if regras.chave(p) and regras.chave(p) in regras.chave(linha.get("titulo", "").replace(" ", ""))]
    if proibidas:
        erros.append(f"título contém termo proibido pelo ML: {', '.join(proibidas)}")

    maximo_ml = (categoria.get("settings") or {}).get("max_title_length")
    if maximo_ml and maximo_ml < regras.faixa_titulo(tipo)[0]:
        avisos.append(f"a categoria {categoria.get('id')} aceita títulos de até {maximo_ml} caracteres; "
                      f"o ML pode recusar ou cortar o título de {tipo}")

    if tipo == "catalogo" and not linha.get("catalog_product_id"):
        erros.append("anúncio de catálogo sem catalog_product_id (rode o comando seo para sugerir)")
    try:
        if numero(linha.get("preco")) <= 0:
            raise ValueError
    except ValueError:
        erros.append(f"preço inválido: '{linha.get('preco')}'")
    if not str(linha.get("estoque", "")).isdigit() or int(linha["estoque"]) < 1:
        erros.append(f"estoque inválido: '{linha.get('estoque')}'")
    if not listar_imagens(linha, config):
        erros.append(f"nenhuma imagem em {pasta_imagens(linha, config)}")
    return erros, avisos


def montar_payload(linha, atributos_cat, ids_imagens, config):
    tipo = linha["tipo"].lower()
    atributos, _, _ = montar_atributos(linha, atributos_cat, set(config["atributos_isentos_regra_texto"]))
    payload = {
        "title": regras.normalizar(linha["titulo"]),
        "category_id": linha["categoria_id"],
        "price": numero(linha["preco"]),
        "currency_id": config["moeda"],
        "available_quantity": int(linha["estoque"]),
        "buying_mode": "buy_it_now",
        "listing_type_id": linha.get("tipo_anuncio") or config["tipo_anuncio_padrao"],
        "condition": linha.get("condicao") or "new",
        "pictures": [{"id": i} for i in ids_imagens],
        "attributes": atributos,
    }
    if tipo == "catalogo":
        payload["catalog_product_id"] = linha["catalog_product_id"]
        payload["catalog_listing"] = True
    return payload
