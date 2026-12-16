# Anúncios em massa no Mercado Livre

Ferramenta de linha de comando, em Python, que cria anúncios no Mercado Livre a partir de uma planilha. Ela pesquisa palavras-chave, sugere títulos, confere cada linha e só publica com confirmação.

Nasceu na operação de um e-commerce, para substituir o cadastro manual. Desenvolvida com assistência de IA (Claude Code).

## O que faz

- Pesquisa termos no Mercado Livre e no Google e dá uma nota a cada palavra.
- Monta títulos e textos curtos, e avisa quando uma palavra precisa ser confirmada.
- Bloqueia linhas com texto fora do tamanho, preço inválido, estoque inválido ou sem imagem.
- Permite que o Mercado Livre valide o anúncio antes da publicação.
- Registra o que foi publicado e pula esses SKUs na execução seguinte.

Usa só a biblioteca padrão do Python, versão 3.9 ou superior.

## Configuração

1. Crie um app em <https://developers.mercadolivre.com.br/devcenter> e defina uma URI de redirect.
2. Copie `credenciais.exemplo.env` para a pasta `.anuncios_meli` do seu usuário, com o nome `credenciais.env`, e preencha os três campos. Para usar outra pasta, defina `ANUNCIOS_MELI_SEGREDOS`.
3. Autorize a conta:

```
python anuncios.py autorizar
python anuncios.py autorizar --codigo TG-...
python anuncios.py conta
```

As credenciais ficam fora do projeto de propósito, para não irem ao repositório. Ajuste marca, marcas bloqueadas e pasta de imagens em `config.json`.

## Imagens

Crie uma pasta por SKU. A ordem alfabética define a ordem no anúncio:

```
imagens/SKU-0001/01.jpg
imagens/SKU-0001/02.jpg
```

## Uso

Copie `produtos_modelo.csv` para `produtos.csv`, preencha e rode:

```
python anuncios.py seo produtos.csv
python anuncios.py validar saida/produtos_seo.csv
python anuncios.py validar saida/produtos_seo.csv --api
python anuncios.py publicar saida/produtos_seo.csv --confirmar
```

| Comando | O que acontece |
|---|---|
| `seo` | Preenche textos e categoria. Revise a planilha: só `seo_status = ok` está pronto |
| `validar` | Confere as regras e as imagens. Consulta a categoria na API |
| `validar --api` | Envia as imagens e pede ao Mercado Livre que valide o anúncio, sem publicar |
| `publicar --confirmar` | Cria os anúncios de verdade |

Outros comandos: `pesquisar "termo"` e `checar-texto titulo-lista "texto"`.

### Colunas principais

| Coluna | Uso |
|---|---|
| `tipo` | `lista` ou `catalogo` |
| `nome_base` | Núcleo do título, com dados reais do produto |
| `semente` | Termo da pesquisa; vazio usa `nome_base` |
| `catalog_product_id` | Obrigatório em catálogo. O `seo` sugere e você confirma |
| `tipo_anuncio` | `gold_special` (Clássico) ou `gold_pro` (Premium) |
| `attr:XXXX` | Qualquer atributo da categoria, como `attr:COLOR` |

## Regras de tamanho

| Campo | Caracteres |
|---|---|
| Título de lista | 50 a 60 |
| Título de catálogo | 150 a 200 |
| Outros textos livres, inclusive descrição | 20 a 30 |

São regras da operação que deu origem à ferramenta, não exigências do Mercado Livre. Para mudar, edite `TITULO` e `TEXTO_LIVRE` em `regras.py`.

## Limitações

- Muitas categorias aceitam títulos de até 60 caracteres. A ferramenta avisa, mas o Mercado Livre pode recusar títulos longos de catálogo.
- As sugestões de busca do Mercado Livre e do Google vêm de endereços sem documentação oficial, que podem mudar ou parar de responder. O erro aparece no resultado e a pesquisa segue com as outras fontes.
- O token fica em arquivo de texto na pasta do usuário, sem criptografia.

## Testes

```
python -m unittest teste_regras teste_publicacao -v
```

Cobrem as regras de texto e o fluxo de publicação com uma API falsa. Não acessam a internet.

## Arquivos

| Arquivo | Função |
|---|---|
| `anuncios.py` | Comandos e fluxo |
| `regras.py` | Regras de tamanho |
| `seo.py` | Pesquisa e montagem dos textos |
| `montagem.py` | Planilha, imagens, atributos e dados do anúncio |
| `meli_api.py` | Acesso à API e renovação do token |
| `.claude/skills/seo-meli` | Instruções para o Claude Code redigir títulos |
