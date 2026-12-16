"""Criação de anúncios em massa no Mercado Livre.

Fluxo:  seo  ->  (revisar planilha)  ->  validar [--api]  ->  publicar --confirmar
Rode  python anuncios.py -h  para ver todos os comandos.
"""
import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import montagem
import regras
import seo
from meli_api import ARQ_CREDENCIAIS, ErroAPI, MeliAPI

PASTA = Path(__file__).resolve().parent
SAIDA = PASTA / "saida"
CACHE_IMAGENS = SAIDA / "imagens_enviadas.json"
PUBLICADOS = SAIDA / "publicados.csv"

sys.stdout.reconfigure(encoding="utf-8")


def carregar_config():
    return json.loads((PASTA / "config.json").read_text(encoding="utf-8"))


def novo_pesquisador(api, config):
    return seo.PesquisaSEO(api, config["palavras_proibidas_titulo"],
                           config.get("marcas_bloqueadas", []), config.get("marca_propria", ""))


# ---------- autorizar / conta ----------
def cmd_autorizar(args, api, config):
    if not args.codigo:
        print("1) Abra este link logado na conta do vendedor e autorize o app:\n")
        print("   " + api.url_autorizacao() + "\n")
        print("2) Você será redirecionado para uma URL com ?code=TG-...")
        print("3) Rode:  python anuncios.py autorizar --codigo TG-...")
        return
    api.trocar_codigo(args.codigo)
    print("Token salvo. Conta:", api.usuario().get("nickname"))


def cmd_conta(args, api, config):
    u = api.usuario()
    print(f"{u['nickname']} (id {u['id']}) - {u.get('site_id')}")


# ---------- pesquisa de palavras-chave ----------
def cmd_pesquisar(args, api, config):
    r = novo_pesquisador(api, config).pesquisar(args.termo, args.categoria)
    r["palavras"] = [f"{p} ({n})" for p, n in r["palavras"]]
    print(json.dumps(r, ensure_ascii=False, indent=2))


def cmd_checar_texto(args, api, config):
    campo = {"titulo-lista": ("lista", None), "titulo-catalogo": ("catalogo", None)}.get(args.campo)
    erro = regras.checar_titulo(args.texto, campo[0]) if campo else regras.checar_texto_livre(args.campo, args.texto)
    print(f"{len(regras.normalizar(args.texto))} caracteres -> {'OK' if not erro else erro}")
    sys.exit(1 if erro else 0)


# ---------- SEO em massa ----------
def cmd_seo(args, api, config):
    linhas = montagem.ler_planilha(args.planilha)
    pesquisador = novo_pesquisador(api, config)
    isentos = set(config["atributos_isentos_regra_texto"])
    relatorio, pesquisas = {}, {}

    for n, l in enumerate(linhas, 1):
        problemas = []
        tipo = l.get("tipo", "").lower()
        semente = l.get("semente") or l.get("nome_base")
        print(f"[{n}/{len(linhas)}] {l.get('sku')} - {semente}")
        if tipo not in regras.TITULO:
            l["seo_status"] = "coluna tipo deve ser 'lista' ou 'catalogo'"
            continue

        if not l.get("categoria_id"):
            prev = api.prever_categoria(semente)
            l["categoria_id"] = prev["category_id"] if prev else ""
        chave_p = (semente, l["categoria_id"])
        if chave_p not in pesquisas:
            pesquisas[chave_p] = pesquisador.pesquisar(semente, l["categoria_id"] or None)
        p = relatorio[l.get("sku") or f"linha{n}"] = pesquisas[chave_p]

        # Regra 1 - título
        if regras.checar_titulo(l.get("titulo"), tipo):
            extras = [l.get("marca", ""), l.get("modelo", "")] + list(montagem.colunas_atributo(l).values())
            titulo, erro, revisar = seo.montar_titulo(tipo, l.get("nome_base", ""), p, extras)
            if erro:
                problemas.append("título: " + erro)
            else:
                l["titulo"] = titulo
                if revisar:
                    problemas.append("confirme se o produto tem/é: " + ", ".join(revisar))

        # Regra 2 - descrição e atributos de texto livre
        if regras.checar_texto_livre("descrição", l.get("descricao")):
            texto, erro = seo.montar_texto_livre(l.get("descricao") or l.get("nome_base", ""), p)
            if erro:
                problemas.append("descrição: " + erro)
            else:
                l["descricao"] = texto
        if l["categoria_id"]:
            attrs_cat = api.atributos_categoria(l["categoria_id"])
            colunas = {c: a for c, a in montagem.COLUNA_ATRIBUTO.items() if l.get(c)}
            colunas |= {k: k.split(":", 1)[1].strip().upper() for k in l if k.lower().startswith("attr:") and l[k]}
            for col, attr_id in colunas.items():
                meta = attrs_cat.get(attr_id)
                if not meta or (meta.get("tags") or {}).get("read_only"):
                    continue
                _, livre = montagem._atributo(attr_id, l[col], meta, isentos)
                # Atributo é um dado do produto: não se completa com palavra-chave, só se aponta.
                if livre and (erro := regras.checar_texto_livre(col, l[col])):
                    opcoes = [v["name"] for v in meta.get("values") or []][:8]
                    dica = f" ou use um valor da lista do ML: {', '.join(opcoes)}..." if opcoes else ""
                    problemas.append(f"{erro}: reescreva com 20-30 caracteres{dica}")

        # Catálogo: sugere produtos, mas quem confirma o catalog_product_id é você
        if tipo == "catalogo" and not l.get("catalog_product_id"):
            try:
                achados = api.buscar_produto_catalogo(l.get("gtin") or semente)[:3]
                l["catalogo_sugestoes"] = " | ".join(f"{a['id']} - {a['nome']}" for a in achados)
            except ErroAPI as e:
                l["catalogo_sugestoes"] = f"erro na busca: {e.status}"
            problemas.append("confirme o catalog_product_id (veja catalogo_sugestoes)")

        l["seo_status"] = "ok" if not problemas else " / ".join(problemas)

    saida = Path(args.saida or SAIDA / f"{Path(args.planilha).stem}_seo.csv")
    montagem.salvar_planilha(linhas, saida)
    (SAIDA / "seo_palavras_chave.json").write_text(
        json.dumps(relatorio, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = sum(l.get("seo_status") == "ok" for l in linhas)
    print(f"\n{ok}/{len(linhas)} linhas prontas. Planilha: {saida}")
    print(f"Palavras-chave por SKU: {SAIDA / 'seo_palavras_chave.json'}")


# ---------- validar / publicar ----------
def _enviar_imagens(api, arquivos):
    cache = json.loads(CACHE_IMAGENS.read_text(encoding="utf-8")) if CACHE_IMAGENS.exists() else {}
    ids = []
    for arq in arquivos:
        st = arq.stat()
        chave = f"{arq}|{st.st_size}|{int(st.st_mtime)}"
        if chave not in cache:
            cache[chave] = api.enviar_imagem(arq)
            SAIDA.mkdir(exist_ok=True)
            CACHE_IMAGENS.write_text(json.dumps(cache, indent=1, ensure_ascii=False), encoding="utf-8")
        ids.append(cache[chave])
    return ids


def _ja_publicados():
    if not PUBLICADOS.exists():
        return set()
    with open(PUBLICADOS, encoding="utf-8-sig") as f:
        return {r["sku"] for r in csv.DictReader(f, delimiter=";") if r.get("item_id")}


def _registrar(sku, item_id="", link="", status=""):
    SAIDA.mkdir(exist_ok=True)
    novo = not PUBLICADOS.exists()
    with open(PUBLICADOS, "a", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter=";")
        if novo:
            w.writerow(["data", "sku", "item_id", "link", "status"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), sku, item_id, link, status])


def _processar(args, api, config, publicar):
    linhas = montagem.ler_planilha(args.planilha)
    feitos = _ja_publicados() if publicar else set()
    total_ok = 0
    for n, l in enumerate(linhas, 1):
        sku = l.get("sku", f"linha{n}")
        if sku in feitos:
            print(f"[{n}] {sku}: já publicado, pulando")
            continue
        if not l.get("categoria_id"):
            print(f"[{n}] {sku}: ERRO sem categoria_id (rode o comando seo)")
            continue
        attrs_cat = api.atributos_categoria(l["categoria_id"])
        erros, avisos = montagem.checar(l, attrs_cat, api.categoria(l["categoria_id"]), config)
        for a in avisos:
            print(f"[{n}] {sku}: aviso - {a}")
        if erros:
            print(f"[{n}] {sku}: BLOQUEADO\n      - " + "\n      - ".join(erros))
            if publicar:
                _registrar(sku, status="bloqueado: " + " / ".join(erros))
            continue
        if not (publicar or args.api):
            print(f"[{n}] {sku}: ok nas regras locais")
            total_ok += 1
            continue
        try:
            ids = _enviar_imagens(api, montagem.listar_imagens(l, config))
            payload = montagem.montar_payload(l, attrs_cat, ids, config)
            if not publicar:
                api.validar_item(payload)
                print(f"[{n}] {sku}: ok (validado pelo Mercado Livre, nada publicado)")
            else:
                item = api.criar_item(payload)
                # O item já existe no ML: registra o id mesmo se a descrição falhar,
                # senão a próxima execução publicaria o mesmo SKU outra vez.
                status = "publicado"
                try:
                    api.criar_descricao(item["id"], regras.normalizar(l["descricao"]))
                except (ErroAPI, OSError) as e:
                    status = f"publicado sem descrição: {e}"
                _registrar(sku, item["id"], item.get("permalink", ""), status)
                print(f"[{n}] {sku}: {status.upper() if status == 'publicado' else status} "
                      f"{item['id']} {item.get('permalink', '')}")
            total_ok += 1
        except ErroAPI as e:
            print(f"[{n}] {sku}: recusado pelo ML - {json.dumps(e.corpo, ensure_ascii=False)}")
            if publicar:
                _registrar(sku, status=f"erro ML {e.status}: {json.dumps(e.corpo, ensure_ascii=False)}")
    print(f"\n{total_ok}/{len(linhas)} ok.")


def cmd_validar(args, api, config):
    _processar(args, api, config, publicar=False)


def cmd_publicar(args, api, config):
    if not args.confirmar:
        sys.exit("Publicação cria anúncios reais. Revise com 'validar --api' e rode de novo com --confirmar.")
    _processar(args, api, config, publicar=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("autorizar", help="conecta a conta do Mercado Livre (OAuth)")
    s.add_argument("--codigo")
    s.set_defaults(f=cmd_autorizar)
    sub.add_parser("conta", help="mostra a conta conectada").set_defaults(f=cmd_conta)

    s = sub.add_parser("pesquisar", help="palavras-chave de um termo (ML + Google)")
    s.add_argument("termo")
    s.add_argument("--categoria")
    s.set_defaults(f=cmd_pesquisar)

    s = sub.add_parser("checar-texto", help="confere um texto contra as regras de tamanho")
    s.add_argument("campo", help="titulo-lista | titulo-catalogo | qualquer outro nome (texto livre 20-30)")
    s.add_argument("texto")
    s.set_defaults(f=cmd_checar_texto)

    s = sub.add_parser("seo", help="preenche títulos, descrições e textos livres da planilha")
    s.add_argument("planilha")
    s.add_argument("--saida")
    s.set_defaults(f=cmd_seo)

    s = sub.add_parser("validar", help="confere regras, imagens e dados (--api: valida no ML sem publicar)")
    s.add_argument("planilha")
    s.add_argument("--api", action="store_true")
    s.set_defaults(f=cmd_validar)

    s = sub.add_parser("publicar", help="publica os anúncios aprovados")
    s.add_argument("planilha")
    s.add_argument("--confirmar", action="store_true")
    s.set_defaults(f=cmd_publicar)

    args = ap.parse_args()
    api = MeliAPI()
    if args.cmd in ("validar", "publicar", "conta") and (args.cmd != "validar" or args.api) and not api.autenticado:
        sys.exit(f"Conta não conectada. Preencha {ARQ_CREDENCIAIS} e rode: python anuncios.py autorizar")
    try:
        args.f(args, api, carregar_config())
    except ErroAPI as e:
        sys.exit(f"Erro da API do Mercado Livre: {e}")


if __name__ == "__main__":
    main()
