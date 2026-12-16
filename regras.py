"""Regras fixas de tamanho de texto dos anúncios (sempre respeitadas).

1ª Título: anúncio de lista = 50 a 60 caracteres; anúncio novo de catálogo = 150 a 200.
2ª Qualquer outro campo preenchível com texto livre = 20 a 30 caracteres.

Contagem: len() do texto após remover espaços duplicados e das pontas.
"""
import re
import unicodedata

TITULO = {"lista": (50, 60), "catalogo": (150, 200)}
TEXTO_LIVRE = (20, 30)

MINUSCULAS = {"de", "da", "do", "das", "dos", "e", "em", "com", "para", "p/", "c/", "a", "o", "na", "no"}


def normalizar(texto):
    return re.sub(r"\s+", " ", str(texto or "")).strip()


def chave(palavra):
    """Forma comparável de uma palavra: minúscula, sem acento e sem pontuação."""
    sem_acento = unicodedata.normalize("NFKD", palavra.lower())
    sem_acento = "".join(c for c in sem_acento if not unicodedata.combining(c))
    return re.sub(r"[^\w]", "", sem_acento)


def raiz(palavra):
    """Chave sem plural simples, para não repetir 'pote'/'potes' no mesmo texto."""
    k = chave(palavra)
    return k[:-1] if len(k) > 3 and k.endswith("s") else k


def faixa_titulo(tipo):
    try:
        return TITULO[tipo]
    except KeyError:
        raise ValueError(f"tipo inválido '{tipo}': use 'lista' ou 'catalogo'") from None


def erro_tamanho(rotulo, texto, faixa):
    """Retorna a mensagem de erro, ou None se o texto está dentro da faixa."""
    texto = normalizar(texto)
    minimo, maximo = faixa
    if minimo <= len(texto) <= maximo:
        return None
    return f"{rotulo}: {len(texto)} caracteres (exigido {minimo}-{maximo}) -> '{texto}'"


def checar_titulo(titulo, tipo):
    return erro_tamanho(f"título ({tipo})", titulo, faixa_titulo(tipo))


def checar_texto_livre(campo, texto):
    return erro_tamanho(campo, texto, TEXTO_LIVRE)


def formatar_titulo(texto):
    """Primeira letra maiúscula em cada palavra, exceto preposições (padrão de título do ML)."""
    palavras = normalizar(texto).split(" ")
    saida = []
    for i, p in enumerate(palavras):
        if i > 0 and p.lower() in MINUSCULAS:
            saida.append(p.lower())
        elif p.isupper() and len(p) <= 4:
            saida.append(p)  # siglas: LED, USB, PVC, 3M
        else:
            saida.append(p[:1].upper() + p[1:])
    return " ".join(saida)


def _sem_preposicao_solta(palavras):
    """Tira preposições das pontas e as que vêm seguidas de outra preposição."""
    eh = [p.lower() in MINUSCULAS for p in palavras]
    saida = [p for i, p in enumerate(palavras) if not (eh[i] and (i + 1 == len(palavras) or eh[i + 1]))]
    while saida and saida[0].lower() in MINUSCULAS:
        saida.pop(0)
    return saida


def encaixar(partes, faixa, base=""):
    """Parte de `base` e acrescenta, na ordem, as palavras novas de cada item de `partes`
    enquanto couber no máximo da faixa. Retorna o texto se atingir o mínimo, senão None."""
    minimo, maximo = faixa
    texto = normalizar(base)
    if len(texto) > maximo:
        return None
    presentes = {raiz(p) for p in texto.split(" ") if p}
    for parte in partes:
        novas = []
        for p in normalizar(parte).split(" "):
            if p and raiz(p) and raiz(p) not in presentes and raiz(p) not in {raiz(n) for n in novas}:
                novas.append(p)
        novas = _sem_preposicao_solta(novas)
        if not novas:
            continue
        candidato = f"{texto} {' '.join(novas)}".strip()
        if len(candidato) <= maximo:
            texto = candidato
            presentes.update(raiz(p) for p in novas)
    return texto if len(texto) >= minimo else None


def cortar_palavras(texto, maximo):
    """Corta no limite de palavra para caber em `maximo` caracteres."""
    palavras = normalizar(texto).split(" ")
    while palavras and len(" ".join(palavras)) > maximo:
        palavras.pop()
    while palavras and palavras[-1].lower() in MINUSCULAS:  # não termina em "de", "com"...
        palavras.pop()
    return " ".join(palavras)


def ajustar_texto_livre(valor, complementos=()):
    """Encaixa um texto livre em 20-30 caracteres: corta se longo, completa com
    `complementos` (palavras-chave) se curto. Retorna None se não for possível."""
    base = cortar_palavras(valor, TEXTO_LIVRE[1])
    return encaixar(complementos, TEXTO_LIVRE, base=base)
