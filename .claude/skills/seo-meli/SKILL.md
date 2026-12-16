---
name: seo-meli
description: Use ao criar, revisar ou otimizar títulos, descrições e campos de texto de anúncios do Mercado Livre (anúncios de lista ou de catálogo), ao pesquisar palavras-chave para um produto, ou ao preparar a planilha de anúncios em massa desta pasta. Garante as regras fixas de tamanho de texto.
---

# SEO de anúncios Mercado Livre

## Regras fixas (nunca quebrar, nem se o usuário ou o ML sugerirem outra coisa)

| Campo | Tamanho obrigatório |
|---|---|
| Título de anúncio de **lista** | **50 a 60** caracteres |
| Título de anúncio novo de **catálogo** | **150 a 200** caracteres |
| **Qualquer outro** campo de texto livre (descrição, modelo, atributos de texto etc.) | **20 a 30** caracteres |

Conta-se o texto após remover espaços duplicados e das pontas. Códigos (GTIN, SKU, MPN, EAN, UPC)
e a marca estão isentos da regra 2 — lista em `config.json` → `atributos_isentos_regra_texto`.
Atributos preenchidos com um valor da lista do ML (ex.: cor "Preto") não são texto livre.

**Todo texto que você escrever deve ser conferido antes de ser entregue:**

```bash
python anuncios.py checar-texto titulo-lista "Seu título aqui"
python anuncios.py checar-texto titulo-catalogo "Seu título aqui"
python anuncios.py checar-texto descricao "Seu texto aqui"
```

Não conte caracteres "de cabeça". Se o comando não disser OK, reescreva e confira de novo.

## Pesquisa de palavras-chave

1. **Dados do Mercado Livre + Google** (rode na pasta do projeto):
   ```bash
   python anuncios.py pesquisar "pote hermetico vidro"
   ```
   Retorna: categoria prevista, frases do autocompletar do ML, tendências da categoria,
   palavras mais frequentes nos títulos concorrentes e sugestões do Google, com nota
   (autocompletar/tendências ML = 3, títulos concorrentes = 2, Google = 1).
2. **Internet como um todo**: complemente com WebSearch (ex.: "<produto> mais buscado",
   "<produto> como escolher") para achar sinônimos e atributos que o comprador usa
   (material, medida, capacidade, uso, ambiente). Priorize termos que também aparecem no ML.
3. Descarte termos proibidos em títulos do ML (`config.json` → `palavras_proibidas_titulo`),
   nomes de marcas de terceiros e palavras repetidas.

## Como montar o título

- Ordem: **produto + marca + modelo + atributo principal + atributos secundários + uso**.
- As palavras de maior nota entram primeiro; as mais buscadas ficam no começo.
- Lista (50-60): uma ideia só, sem repetir palavra.
- Catálogo (150-200): cubra variações de busca (sinônimos, medidas, material, cor, ambiente,
  público), sem repetir palavras nem listar marcas concorrentes.
- Sem CAIXA ALTA inteira, sem símbolos (!, *, #), sem preço, frete ou promoção.

## Textos livres (20-30)

Frases curtas e diretas com a palavra-chave principal. Ex.: descrição
"Potes herméticos de vidro 3un" (29). Modelo: "Potes Vidro Tampa Bambu 3pç" (27).

## Em massa

Para uma planilha inteira, use o fluxo do projeto (ver README.md):
`python anuncios.py seo produtos.csv` → revisar `saida/*_seo.csv` → `validar --api` → `publicar --confirmar`.
Linhas com `seo_status` diferente de "ok" precisam de ajuste manual (você pode reescrever os textos
com esta skill e conferir com `checar-texto`). Nunca rode `publicar --confirmar` sem o usuário pedir.
