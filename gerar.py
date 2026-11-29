#!/usr/bin/env python3
"""Gera imagens/mapa.svg: o "mapa de fases" em pixel art do README do perfil.

Cada projeto é uma ilha, na cor dele:
  - o tamanho da ilha cresce com os commits (pela raiz quadrada, para o
    projeto com mais commits não engolir o mapa; o número exato vai escrito);
  - cada casinha acesa é um dia de trabalho;
  - a trilha pontilhada liga as ilhas na ordem em que cada projeto começou;
  - a bandeira fica na "fase atual", o projeto do último commit.
As marolas do mar são só enfeite.

Os dados vêm do `git log` das pastas locais (não da API do GitHub), porque o
calendário público do GitHub não conta os repositórios privados. Só saem daqui
datas e contagens: nenhuma mensagem de commit vai para a imagem.

Tudo é desenhado com quadradinhos numa grade, inclusive as letras: o README do
GitHub não deixa carregar fonte de fora nem rodar JavaScript, então a fonte
pixel mora aqui e o movimento é só CSS. A animação só faz as coisas SURGIREM
(fill "backwards"): se o navegador não animar, o mapa aparece pronto. Nada
pode depender da animação para sumir (a cidade antiga tinha uma "cortina" que
ficava preta por cima quando a animação não rodava).

Uso:  python3 gerar.py     (depois: commit + push da pasta imagens/)
"""

import base64
import math
import random
import re
import subprocess
import unicodedata
from collections import Counter
from datetime import date
from html import escape
from pathlib import Path

MONOREPO = Path.home() / "Documents/VScode"
ATALAIA = MONOREPO / "namtech-agents/atalaia"
SAIDA = Path(__file__).parent / "imagens/mapa.svg"

# No monorepo, o começo da mensagem do commit diz de qual projeto ele é
# ("Collynha: …", "Landing: …"). A ordem importa: vale a primeira que casar.
PROJETOS = [
    ("Collynha", r"^Collynha"),
    ("Valência", r"Val[eê]ncia"),
    ("Euler", r"Euler"),
    ("Sagan", r"Sagan|Observat"),
    ("NAM Tech", r"^(NAM|Landing)"),
]
AUTORA = "Nicolly"  # o Atalaia tem colaborador: conto só os commits dela
CORES = {
    "Collynha": "#ff7a9c", "Valência": "#3fd9c2", "Euler": "#ff9a52",
    "Sagan": "#ffd166", "NAM Tech": "#5aa2ff", "Atalaia": "#b9ee5a",
}
CLARO, FRACO, FUNDO = "#ece8d8", "#7684a8", "#0b1020"
LUA, PREDIO, MOLDURA = "#ffe9a8", "#1b2545", "#2b3a67"
OCEANO, RASO, ONDA = "#0d1d3a", "#14294d", "#2a4a7a"

MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()

# P é o lado de um "pixel" do desenho, em unidades do viewBox. As posições
# das peças são contadas em pixels desses (células).
P = 4
LARGURA, ALTURA = 880, 648
BORDA_E, BORDA_D = 54, LARGURA - 54  # onde os textos começam e terminam
INICIO, DURACAO = 1.0, 5.0  # quando a primeira ilha surge e quanto tempo a viagem leva
MARGEM = 30  # células: espaço para o texto das ilhas das pontas
LINHAS_DAS_ILHAS = (50, 102)  # altura (em células) das ilhas de cima e das de baixo
# Bandeira em dois quadros que se revezam: parece tremular. m = mastro, b = pano.
BANDEIRA = (["mbbb", "mbb.", "mb..", "m...", "m...", "m..."],
            ["mbb.", "mbbb", "mb..", "m...", "m...", "m..."])

# Fonte pixel de 5 linhas (largura variável). "#" é pixel aceso.
LETRAS = {
    "A": ".#./#.#/###/#.#/#.#", "B": "##./#.#/##./#.#/##.", "C": ".##/#../#../#../.##",
    "D": "##./#.#/#.#/#.#/##.", "E": "###/#../##./#../###", "F": "###/#../##./#../#..",
    "G": ".##/#../#.#/#.#/.##", "H": "#.#/#.#/###/#.#/#.#", "I": "###/.#./.#./.#./###",
    "J": "..#/..#/..#/#.#/.#.", "K": "#.#/#.#/##./#.#/#.#", "L": "#../#../#../#../###",
    "M": "#...#/##.##/#.#.#/#...#/#...#", "N": "#..#/##.#/#.##/#..#/#..#",
    "O": ".#./#.#/#.#/#.#/.#.", "P": "##./#.#/##./#../#..", "Q": ".#./#.#/#.#/###/.##",
    "R": "##./#.#/##./#.#/#.#", "S": ".##/#../.#./..#/##.", "T": "###/.#./.#./.#./.#.",
    "U": "#.#/#.#/#.#/#.#/###", "V": "#.#/#.#/#.#/#.#/.#.", "W": "#...#/#...#/#.#.#/##.##/#...#",
    "X": "#.#/#.#/.#./#.#/#.#", "Y": "#.#/#.#/.#./.#./.#.", "Z": "###/..#/.#./#../###",
    "0": "###/#.#/#.#/#.#/###", "1": ".#./##./.#./.#./###", "2": "##./..#/.#./#../###",
    "3": "##./..#/.#./..#/##.", "4": "#.#/#.#/###/..#/..#", "5": "###/#../##./..#/##.",
    "6": ".##/#../###/#.#/###", "7": "###/..#/.#./.#./.#.", "8": "###/#.#/###/#.#/###",
    "9": "###/#.#/###/..#/##.", " ": "../../../../..", "·": "././#/./.", ":": "./#/./#/.",
    "=": ".../###/.../###/...", ",": "../../../.#/#.", "●": ".../###/###/###/...",
    "♥": ".#.#./#####/#####/.###./..#..", ".": "././././#", ">": "#../.#./..#/.#./#..", "-": ".../.../###/.../...",
}
# Acentos ficam duas linhas acima da letra (sobra uma linha de respiro).
ACENTOS = {"́": "..#/.#.", "̂": ".#./#.#"}  # agudo e circunflexo



# ── Dados ────────────────────────────────────────────────────────────────

def commits(pasta, *filtros):
    """Devolve [(data, mensagem)] do ramo atual da pasta."""
    saida = subprocess.run(
        ["git", "-C", str(pasta), "log", "--date=short", "--format=%ad%x09%s", *filtros],
        capture_output=True, text=True, check=True,
    ).stdout
    return [linha.split("\t", 1) for linha in saida.splitlines() if "\t" in linha]


def contar_por_projeto():
    """{projeto: Counter({data: commits})}, na ordem em que os projetos aparecem."""
    dados = {nome: Counter() for nome, _ in PROJETOS}
    for dia, mensagem in commits(MONOREPO):
        for nome, padrao in PROJETOS:
            if re.search(padrao, mensagem):
                dados[nome][dia] += 1
                break
    dados["Atalaia"] = Counter(dia for dia, _ in commits(ATALAIA, f"--author={AUTORA}"))
    return {nome: dias for nome, dias in dados.items() if dias}


def data_curta(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {MESES[d.month - 1]}"


# ── Desenho em pixels ────────────────────────────────────────────────────

def mistura(cor, base, quanto):
    """Puxa `base` um pouco na direção de `cor` (quanto = 0 a 1). Serve para
    cada ilha ter um leve tom do projeto dele sem deixar de ser escura."""
    canais = [(int(cor[i:i + 2], 16), int(base[i:i + 2], 16)) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(b + (c - b) * quanto):02x}" for c, b in canais)


def quadrados(celulas, lado=P):
    """Transforma [(x, y)] em um único caminho SVG de quadradinhos de `lado`."""
    return "".join(f"M{x},{y}h{lado}v{lado}h-{lado}z" for x, y in celulas)


def bloco(x, y, largura, altura, cor, extra=""):
    """Retângulo cheio, com posição e tamanho em células."""
    return f'<path fill="{cor}" d="M{x * P},{y * P}h{largura * P}v{altura * P}h-{largura * P}z"{extra}/>'


def figura(linhas, cores, x, y):
    """Desenha um boneco descrito por letras (uma cor por letra), a partir da célula (x, y)."""
    return "".join(
        f'<path fill="{cor}" d="' + quadrados(
            [((x + i) * P, (y + j) * P) for j, linha in enumerate(linhas)
             for i, sinal in enumerate(linha) if sinal == letra]) + '"/>'
        for letra, cor in cores.items()
    )


def letras_em_pixels(frase):
    """Devolve (uma lista de pixels acesos por letra, largura total em pixels da fonte)."""
    letras, cursor = [], 0
    # NFD separa letra e acento ("É" vira "E" + acento agudo).
    for sinal in unicodedata.normalize("NFD", frase.upper()):
        if sinal in ACENTOS:
            linhas, topo, esquerda = ACENTOS[sinal].split("/"), -3, cursor - largura_anterior - 1
        else:
            linhas, topo, esquerda = LETRAS[sinal].split("/"), 0, cursor
            largura_anterior = len(linhas[0])
            cursor += largura_anterior + 1
            letras.append([])  # o acento não abre letra nova: entra na anterior
        for j, linha in enumerate(linhas):
            letras[-1] += [(esquerda + i, topo + j) for i, pixel in enumerate(linha) if pixel == "#"]
    return letras, cursor - 1


def texto(frase, x, y, cor, escala=2, a_direita=False, digita=None, classe="d"):
    """Escreve `frase` com a fonte pixel. (x, y) é o canto de cima da letra;
    com a_direita=True, x passa a ser onde o texto termina. Com digita=segundo,
    as letras aparecem uma a uma a partir daquele segundo, como num terminal
    (a `classe` escolhe a animação: "d" digita uma vez, "dl" digita em repetição)."""
    letras, largura = letras_em_pixels(frase)
    if a_direita:
        x -= largura * escala

    def caminho(pixels):
        return quadrados([(x + i * escala, y + j * escala) for i, j in pixels], escala)

    if digita is None:
        return f'<path fill="{cor}" d="{caminho(sum(letras, []))}"/>'
    return "".join(
        f'<path class="{classe}" fill="{cor}" d="{caminho(pixels)}" style="animation-delay:{digita + n * 0.06:.2f}s"/>'
        for n, pixels in enumerate(letras) if pixels
    )


def painel(largura, altura, titulo, corpo, estilo="", descricao="", fundo=FUNDO, borda=None):
    """Monta o SVG de uma peça: fundo com os cantos "mordidos" em um pixel (no
    lugar de canto arredondado), o CSS que todas usam e o corpo da peça."""
    forma = (f"M{P},0H{largura - P}V{P}H{largura}V{altura - P}H{largura - P}V{altura}"
             f"H{P}V{altura - P}H0V{P}H{P}Z")
    desc = f"<desc>{escape(descricao)}</desc>" if descricao else ""
    moldura = ""
    if borda:  # moldura de um pixel, com os quatro cantos na cor `borda`
        l, a = largura - 4 * P, altura - 4 * P
        linhas = (f"M{2 * P},{P}h{l}v{P}h-{l}z" f"M{2 * P},{altura - 2 * P}h{l}v{P}h-{l}z"
                  f"M{P},{2 * P}h{P}v{a}h-{P}z" f"M{largura - 2 * P},{2 * P}h{P}v{a}h-{P}z")
        cantos = quadrados([(x, y) for y in (P, altura - 2 * P) for x in (P, largura - 2 * P)])
        moldura = f'<path fill="{MOLDURA}" d="{linhas}"/><path fill="{borda}" d="{cantos}"/>'
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {largura} {altura}" role="img" aria-label="{escape(titulo)}" shape-rendering="crispEdges">
<title>{escape(titulo)}</title>{desc}
<style>
/* steps() faz a entrada em degraus, como animação de jogo antigo. */
.d{{animation:acende .01s steps(1,end) backwards}}
.t{{animation:acende .4s steps(3,end) backwards}}
@keyframes acende{{from{{opacity:0}}}}
@keyframes pisca{{50%{{opacity:.3}}}}
{estilo}
/* Quem pediu menos movimento vê a peça pronta e parada. */
@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}
</style>
<path d="{forma}" fill="{fundo}"/>{moldura}
{corpo}
</svg>
"""


def linha_pontilhada(a, b):
    """Células entre os pontos a e b (algoritmo de Bresenham), uma sim, uma não."""
    (x, y), (xb, yb) = a, b
    dx, dy = abs(xb - x), -abs(yb - y)
    sx, sy = (1 if x < xb else -1), (1 if y < yb else -1)
    erro, caminho = dx + dy, []
    while (x, y) != (xb, yb):
        caminho.append((x, y))
        dobro = 2 * erro  # guardado antes, porque o erro muda no meio do passo
        if dobro >= dy:
            erro, x = erro + dy, x + sx
        if dobro <= dx:
            erro, y = erro + dx, y + sy
    # Deixa um vão de 3 células em cada ponta para não encostar no que liga.
    return caminho[3:-2:2]


# ── O mapa ───────────────────────────────────────────────────────────────

def forma_da_ilha(cx, cy, raio, sorte):
    """Células da ilha: um círculo com a borda ondulada (duas senoides sorteadas),
    para cada ilha ter um contorno próprio. Devolve terra, praia e água rasa."""
    f1, f2 = sorte.uniform(0, 6.3), sorte.uniform(0, 6.3)
    terra, raso = set(), set()
    for dy in range(-raio - 3, raio + 4):
        for dx in range(-raio - 3, raio + 4):
            angulo = math.atan2(dy, dx)
            borda = raio * (1 + 0.16 * math.sin(3 * angulo + f1) + 0.09 * math.sin(5 * angulo + f2))
            d = math.hypot(dx, dy)
            if d <= borda:
                terra.add((cx + dx, cy + dy))
            elif d <= borda + 2.5:
                raso.add((cx + dx, cy + dy))
    # Praia = terra que encosta na água por algum lado.
    praia = {(x, y) for x, y in terra if {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} - terra}
    return terra, praia, raso


def celulas(conjunto):
    return quadrados([(x * P, y * P) for x, y in conjunto])


def ilha(nome, dias, cx, cy, raio, aparece, atraso):
    """A ilha de um projeto. Devolve (peças, células ocupadas, ponto do topo)."""
    cor = CORES[nome]
    sorte = random.Random(nome)  # semente = nome: a ilha sai igual a cada geração
    terra, praia, raso = forma_da_ilha(cx, cy, raio, sorte)
    miolo = terra - praia
    # Vagas de casinha: grade de 3 em 3 células, só onde a casa (2x2) e a
    # volta dela cabem no miolo da ilha, longe da praia.
    vagas = [(x, y) for x, y in sorted(terra)
             if (x - cx) % 3 == 0 and (y - cy) % 3 == 0
             and all((x + i, y + j) in miolo for i in range(-1, 3) for j in range(-1, 3))]
    casas = sorte.sample(vagas, len(dias))  # falha se a ilha for pequena demais para os dias

    pecas = [f'<g class="t" style="animation-delay:{aparece:.2f}s">',
             f'<path fill="{RASO}" d="{celulas(raso)}"/>',
             f'<path fill="{mistura(cor, PREDIO, 0.28)}" d="{celulas(miolo)}"/>',
             f'<path fill="{mistura(cor, PREDIO, 0.7)}" d="{celulas(praia)}"/>',
             "".join(bloco(x, y, 2, 2, mistura(cor, PREDIO, 0.12)) for x, y in vagas), "</g>"]
    # Casas acendem de cima para baixo, na ordem dos dias.
    for (x, y), dia in zip(sorted(casas, key=lambda c: (c[1], c[0])), sorted(dias)):
        pecas.append(bloco(x, y, 2, 2, cor, f' class="e" style="animation-delay:{atraso(dia):.2f}s"'))

    # Nome e números embaixo da ilha, centralizados.
    base = (max(y for _, y in terra) + 4) * P
    n_dias = len(dias)
    linhas = [(nome, cor), (f"{sum(dias.values())} commits · {n_dias} {'dia' if n_dias == 1 else 'dias'}", FRACO)]
    letreiro = set()  # células do texto: trilha e marolas não passam por cima
    pecas.append(f'<g class="t" style="animation-delay:{aparece + 0.3:.2f}s">')
    for k, (frase, tom) in enumerate(linhas):
        largura = letras_em_pixels(frase)[1] * 2
        pecas.append(texto(frase, cx * P - largura // 2, base + k * 16, tom))
        letreiro |= {(x, base // P + k * 4 + y)
                     for x in range(cx - largura // 8 - 2, cx + largura // 8 + 3) for y in range(-1, 4)}
    pecas.append("</g>")
    return pecas, terra | raso | letreiro, (cx, min(y for _, y in terra))


def ondas(ocupado):
    """Marolas espalhadas pelo mar, piscando devagar em três levas (só enfeite)."""
    sorte = random.Random("ondas")
    marolas = [(sorte.randrange(4, LARGURA // P - 6), sorte.randrange(16, 140)) for _ in range(90)]
    marolas = [(x, y) for x, y in marolas if not {(x, y), (x + 2, y)} & ocupado]
    return [f'<path class="onda" fill="{ONDA}" d="{celulas([(x + i, y) for x, y in marolas[leva::3] for i in (0, 2)])}" '
            f'style="animation-delay:{leva * 1.3:.1f}s"/>' for leva in range(3)]


def mapa(dados):
    ordem = sorted(dados, key=lambda nome: min(dados[nome]))  # pela data do 1º commit
    todos_os_dias = sorted({dia for dias in dados.values() for dia in dias})
    primeiro, ultimo_dia = date.fromisoformat(todos_os_dias[0]), todos_os_dias[-1]
    intervalo = max((date.fromisoformat(ultimo_dia) - primeiro).days, 1)
    total = sum(sum(d.values()) for d in dados.values())
    maior = max(sum(d.values()) for d in dados.values())

    def atraso(iso):
        # O mapa acende na ordem do calendário: dia mais antigo primeiro.
        return INICIO + DURACAO * (date.fromisoformat(iso) - primeiro).days / intervalo

    # Ilhas em zigue-zague, como num mapa de mundo de jogo: uma em cima, outra embaixo.
    passo = (LARGURA // P - 2 * MARGEM) / max(len(ordem) - 1, 1)
    ilhas, ocupado, paradas, topos = [], set(), [], {}
    for k, nome in enumerate(ordem):
        dias = dados[nome]
        raio = round(6 + 9 * math.sqrt(sum(dias.values()) / maior))
        cx, cy = round(MARGEM + k * passo), LINHAS_DAS_ILHAS[k % 2]
        aparece = atraso(min(dias)) - 0.3
        pecas, ocupadas, topos[nome] = ilha(nome, dias, cx, cy, raio, aparece, atraso)
        ilhas += pecas
        ocupado |= ocupadas
        paradas.append(((cx, cy), aparece))

    fundo = ondas(ocupado)
    # Trilha pontilhada de uma ilha à outra, acendendo ponto a ponto até a
    # próxima ilha surgir. Some onde passaria por cima de ilha ou de texto.
    for (a, _), (b, chega) in zip(paradas, paradas[1:]):
        pontos = [c for c in linha_pontilhada(a, b) if c not in ocupado]
        for n, (x, y) in enumerate(pontos):
            espera = max(chega - (len(pontos) - n) * 0.04, 0)
            fundo.append(bloco(x, y, 1, 1, CLARO, f' class="l" style="animation-delay:{espera:.2f}s"'))

    # Bandeira na fase atual, em cima da ilha, quando a viagem termina.
    fase = next(nome for nome, dias in dados.items() if ultimo_dia in dias)
    bx, by = topos[fase]
    fim = INICIO + DURACAO + 0.4
    bandeira = [f'<g class="b{q}" style="animation-delay:{fim:.1f}s">'
                f'{figura(quadro, {"m": CLARO, "b": CORES[fase]}, bx, by - 6)}</g>'
                for q, quadro in enumerate(BANDEIRA)]

    cabecalho = f"{total} commits em {len(todos_os_dias)} dias, desde {data_curta(todos_os_dias[0])} de {primeiro.year}"
    legenda = "ilha = projeto · maior = mais commits · casa acesa = dia de trabalho"
    descricao = (f"Mapa de fases de Nicolly Adler: {total} commits em {len(todos_os_dias)} dias, "
                 f"de {data_curta(todos_os_dias[0])} a {data_curta(ultimo_dia)}. "
                 + " ".join(f"{n}: {sum(dados[n].values())} commits em {len(dados[n])} dias." for n in ordem)
                 + f" Fase atual: {fase}.")
    estilo = """
.e{animation:acende .3s steps(3,end) backwards}
.l{opacity:.5;animation:acende .1s steps(1,end) backwards}
.onda{animation:pisca 4s steps(1,end) infinite}
/* Os dois quadros da bandeira se revezam (o segundo começa meio ciclo depois). */
.b0{animation:acende .01s steps(1,end) backwards,quadro 1s steps(1,end) infinite}
.b1{animation:acende .01s steps(1,end) backwards,quadro 1s steps(1,end) -.5s infinite}
@keyframes quadro{50%{opacity:0}}
@media (prefers-reduced-motion:reduce){.b1{display:none}}"""
    corpo = "\n".join([
        texto("Mapa de fases", BORDA_E, 24, CLARO, escala=3, digita=0.1),
        f'<g class="t" style="animation-delay:.8s">{texto(cabecalho, BORDA_D, 27, FRACO, a_direita=True)}</g>',
        *fundo, *ilhas, *bandeira,
        f'<g class="t" style="animation-delay:{fim:.2f}s">',
        texto(legenda, BORDA_E, ALTURA - 30, FRACO),
        texto(f"● fase atual: {fase}", BORDA_D, ALTURA - 30, CORES[fase], a_direita=True),
        "</g>",
    ])
    return painel(LARGURA, ALTURA, "Mapa de fases", corpo, estilo, descricao, fundo=OCEANO, borda=LUA)


# ── Peças menores do README ──────────────────────────────────────────────

# nome do arquivo → texto. As cores seguem a ordem das cores dos projetos.
TITULOS = {
    "construi": "Fases concluídas", "trabalho": "Como eu jogo", "ferramentas": "Inventário",
    "projetos": "Galeria", "contato": "Modo cooperativo", "lista": "Lista de fases",
}
FERRAMENTAS = ["Design", "Front-end", "HTML", "CSS", "JavaScript", "Three.js", "WebGL", "Python", "Java", "Firebase",
               "Cloudflare", "Git", "Claude Code", "Agentes de IA"]
BOTOES = {
    "namtech": "namtech.com.br", "sagan": "Observatório Sagan", "nilberto": "Site do Nilberto",
    "github-namtech": "NAM Tech no GitHub",
}


def titulo_de_secao(frase, cor):
    """Faixa de título: a frase é digitada, fica um tempo e recomeça. Repete
    porque a seção fica lá embaixo: a entrada única passaria sem ninguém ver."""
    _, largura = letras_em_pixels(frase)
    fim_do_texto = 44 + largura * 3
    # Linha pontilhada do fim do texto até a borda, como a trilha do mapa.
    pontilhado = quadrados([(x, 20) for x in range(fim_do_texto + 16, LARGURA - 24, 2 * P)])
    corpo = (texto(">", 22, 13, cor, escala=3)
             + texto(frase, 44, 13, CLARO, escala=3, digita=0.3, classe="dl")
             + f'<path fill="{cor}" opacity=".45" d="{pontilhado}"/>')
    estilo = (".dl{animation:digita 12s steps(1,end) backwards infinite}\n"
              "@keyframes digita{0%{opacity:0}1%,92%{opacity:1}93%,100%{opacity:0}}")
    return painel(LARGURA, 44, frase, corpo, estilo, borda=cor)


def faixa_de_ferramentas():
    """Um selo por ferramenta, cada um com uma "janela" colorida que pisca de
    vez em quando, uma depois da outra, como as casinhas do mapa."""
    cores, pecas = list(CORES.values()), []
    x, y, altura_do_selo = 22, 18, 28
    for k, nome in enumerate(FERRAMENTAS):
        cor = cores[k % len(cores)]
        largura = 12 + 34 + letras_em_pixels(nome)[1] * 2
        if x + largura > LARGURA - 22:  # não coube: desce para a linha de baixo
            x, y = 22, y + altura_do_selo + 10
        pecas.append(
            f'<path fill="{mistura(cor, PREDIO, 0.25)}" d="M{x},{y}h{largura}v{altura_do_selo}h-{largura}z"/>'
            f'<path class="j" fill="{cor}" d="M{x + 8},{y + 8}h12v12h-12z" style="animation-delay:{k * 0.4:.1f}s"/>'
            + texto(nome, x + 28, y + 9, CLARO)
        )
        x += largura + 10
    estilo = ".j{animation:janela 5s steps(1,end) infinite}\n@keyframes janela{0%,88%{opacity:1}92%{opacity:.25}}"
    return painel(LARGURA, y + altura_do_selo + 18, "Ferramentas: " + ", ".join(FERRAMENTAS), "\n".join(pecas), estilo, borda=CLARO)


def botao(frase, cor):
    """Botão de link: fundo na cor, texto escuro e uma seta que dá um passinho."""
    largura = 18 + letras_em_pixels(frase)[1] * 2 + 34
    corpo = (texto(frase, 18, 15, FUNDO)
             + f'<g class="seta">{texto(">", largura - 24, 15, FUNDO)}</g>')
    estilo = ".seta{animation:vai .9s steps(2,end) infinite alternate}\n@keyframes vai{to{transform:translateX(4px)}}"
    return painel(largura, 40, frase, corpo, estilo, fundo=cor)


def botao_start():
    """Botão START só de enfeite (não clica): pisca como o "press start" de um fliperama."""
    largura, altura = 232, 64
    corpo = (bloco(1, altura // P - 2, largura // P - 2, 2, "#c98f2e")  # faixa de baixo: dá volume de botão
             + f'<g class="pisca">{texto("> START", 64, 18, FUNDO, escala=4)}</g>')
    return painel(largura, altura, "Aperte start", corpo, ".pisca{animation:pisca 1.1s steps(1,end) infinite}",
                  fundo="#ffc56b")


# arquivo da foto em imagens/ → (nome na carta, cor da moldura)
CARTAS = {
    "sagan": ("Sagan", CORES["Sagan"]), "collynha": ("Collynha", CORES["Collynha"]),
    "valencia": ("Valência", CORES["Valência"]), "fisica": ("Euler", CORES["Euler"]),
    "nanquim": ("Nanquim", CLARO), "whisky": ("Meridiem", CORES["Euler"]),
    "nilberto": ("Nilberto", "#ff5a5a"), "manhattan": ("Manhattan", CORES["Sagan"]),
    "hospedagem": ("Hospedagem", CORES["NAM Tech"]), "ms": ("Financeiro", CORES["Sagan"]),
}


def carta(arquivo, nome, cor):
    """Uma capa da galeria como carta de jogo: a foto dentro de uma moldura em
    pixel, com o nome embaixo. A foto vai embutida no SVG (em base64), porque
    um SVG usado como imagem no GitHub não pode carregar outro arquivo."""
    foto = base64.b64encode((SAIDA.parent / f"{arquivo}-capa.jpg").read_bytes()).decode()
    corpo = (f'<image x="12" y="12" width="240" height="428" preserveAspectRatio="xMidYMid slice" '
             f'href="data:image/jpeg;base64,{foto}"/>' + texto(nome, 14, 448, cor, escala=4))
    return painel(264, 484, nome, corpo, borda=cor)


def barra_do_jogo(dados):
    """Barra do topo, como o placar de um jogo: três vidas, a jogadora e a
    "fase atual", que é o projeto que recebeu o último commit."""
    ultimo_dia = max(dia for dias in dados.values() for dia in dias)
    fase = next(nome for nome, dias in dados.items() if ultimo_dia in dias)
    corpo = (f'<g class="vida">{texto("♥♥♥", 22, 13, "#ff5a5a", escala=3)}</g>'
             + texto("jogadora 1", 100, 16, CLARO)
             + texto(f"fase atual: {fase}", LARGURA - 22, 16, CORES[fase], a_direita=True))
    estilo = ".vida{animation:vida 3s steps(1,end) infinite}\n@keyframes vida{0%,90%{opacity:1}95%{opacity:.4}}"
    return painel(LARGURA, 44, f"Jogadora 1, fase atual: {fase}", corpo, estilo, borda="#ff5a5a")


def rodape():
    """Faixa de despedida, digitada em repetição como os títulos."""
    frase = "continua no próximo commit"
    largura = letras_em_pixels(frase)[1] * 3
    corpo = texto(frase, (LARGURA - largura) // 2, 13, CLARO, escala=3, digita=0.3, classe="dl")
    estilo = (".dl{animation:digita 12s steps(1,end) backwards infinite}\n"
              "@keyframes digita{0%{opacity:0}1%,92%{opacity:1}93%,100%{opacity:0}}")
    return painel(LARGURA, 44, "Continua no próximo commit", corpo, estilo, borda=LUA)


# bloco de texto do README → cor dos cantos da caixa em volta dele
CAIXAS = {"bio": LUA, "construi": CORES["Collynha"], "trabalho": CORES["Valência"]}


def tampa_de_caixa(cor, em_cima):
    """Metade de uma moldura (a de cima ou a de baixo) para pôr antes e depois
    de um texto de verdade no README. O GitHub não deixa pôr borda em texto,
    então a caixa fica aberta dos lados: só as duas tampas são imagem. O fundo
    é transparente, para funcionar no tema claro e no escuro."""
    y_linha, y_perna = (P, 2 * P) if em_cima else (2 * P, 0)
    l = LARGURA - 4 * P
    linhas = (f"M{2 * P},{y_linha}h{l}v{P}h-{l}z"
              f"M{P},{y_perna}h{P}v{2 * P}h-{P}z" f"M{LARGURA - 2 * P},{y_perna}h{P}v{2 * P}h-{P}z")
    cantos = quadrados([(P, y_linha), (LARGURA - 2 * P, y_linha)])
    corpo = f'<path fill="{MOLDURA}" d="{linhas}"/><path fill="{cor}" d="{cantos}"/>'
    return painel(LARGURA, 4 * P, "", corpo, fundo="none")


def pecas_menores():
    """{nome do arquivo: SVG} de tudo que não depende dos commits."""
    cores = list(CORES.values())
    pecas = {"ferramentas": faixa_de_ferramentas(), "start": botao_start(), "rodape": rodape()}
    for nome, cor in CAIXAS.items():
        pecas[f"caixa-{nome}-topo"] = tampa_de_caixa(cor, em_cima=True)
        pecas[f"caixa-{nome}-base"] = tampa_de_caixa(cor, em_cima=False)
    for arquivo, (nome, cor) in CARTAS.items():
        pecas[f"carta-{arquivo}"] = carta(arquivo, nome, cor)
    for k, (nome, frase) in enumerate(TITULOS.items()):
        pecas[f"titulo-{nome}"] = titulo_de_secao(frase, cores[k % len(cores)])
    for k, (nome, frase) in enumerate(BOTOES.items()):
        pecas[f"botao-{nome}"] = botao(frase, cores[k % len(cores)])
    return pecas

if __name__ == "__main__":
    dados = contar_por_projeto()
    for nome, dias in dados.items():
        print(f"{nome}: {len(dias)} dias, {sum(dias.values())} commits")
    SAIDA.write_text(mapa(dados), encoding="utf-8")
    print(f"gravado {SAIDA.name} ({SAIDA.stat().st_size // 1024} KB)")
    menores = pecas_menores() | {"barra": barra_do_jogo(dados)}
    for nome, svg in menores.items():
        SAIDA.with_name(f"{nome}.svg").write_text(svg, encoding="utf-8")
    print(f"gravadas {len(menores)} peças menores (títulos, inventário, botões, cartas, barra e rodapé)")
