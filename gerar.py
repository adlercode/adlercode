#!/usr/bin/env python3
"""Gera imagens/noite.svg: a "noite de commits" em pixel art do README do perfil.

Cada projeto tem uma cor, uma constelação no céu e um prédio na cidade:
  - cada estrela é um dia de commits (maior = mais commits naquele dia);
  - a altura do prédio são os commits do projeto (um andar a cada 4);
  - cada janela acesa é um dia de trabalho.
Carro, estrela cadente, luz das antenas, poeira de estrelas e prédios ao fundo
são só enfeite: não representam dado nenhum.

Os dados vêm do `git log` das pastas locais (não da API do GitHub), porque o
calendário público do GitHub não conta os repositórios privados. Só saem daqui
datas e contagens: nenhuma mensagem de commit vai para a imagem.

Tudo é desenhado com quadradinhos numa grade, inclusive as letras: o README do
GitHub não deixa carregar fonte de fora nem rodar JavaScript, então a fonte
pixel mora aqui e o movimento é só CSS.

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
SAIDA = Path(__file__).parent / "imagens/noite.svg"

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
# O céu clareia em faixas até o horizonte, do azul-noite ao azul-petróleo.
FAIXAS_DO_CEU = ["#0d1630", "#10203d", "#142c4a", "#183a56"]
LUA, LUZ_DO_POSTE = "#ffe9a8", "#ffd98a"
LUA_FORMA = ["..mmm..", ".mmm...", "mmm....", "mm.....", "mmm....", ".mmm...", "..mmm.."]
PREDIO, JANELA_APAGADA, PREDIO_AO_FUNDO, POEIRA = "#1b2545", "#121a33", "#10182f", "#3a4670"
MOLDURA = "#2b3a67"

MESES = "jan fev mar abr mai jun jul ago set out nov dez".split()

# P é o lado de um "pixel" do desenho, em unidades do viewBox. As posições
# das peças são contadas em pixels desses (células).
P = 4
LARGURA, ALTURA = 880, 648
BORDA_E, BORDA_D = 54, LARGURA - 54  # onde os textos começam e terminam
CEU_TOPO, CEU_ALTURA = 84, 158  # faixa onde ficam as constelações
CHAO = 135  # linha da rua, em células
# A entrada tem três atos: o título é digitado e os prédios sobem do chão;
# depois as luzes acendem na ordem do calendário; por fim entram os enfeites.
INICIO_DAS_LUZES = 2.4  # segundo em que a primeira estrela acende
DURACAO = 4.5  # segundos que as luzes levam para acender todas
SUBIDA = 0.6  # segundos que um prédio leva para subir
PASSO_LINHA = 0.035  # segundos entre um ponto e o seguinte da linha
COMMITS_POR_ANDAR = 4
JANELAS_POR_ANDAR = 4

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

# Formato da estrela conforme o tamanho: ponto, cruz e cruz grande.
PONTO = [(0, 0)]
CRUZ = PONTO + [(1, 0), (-1, 0), (0, 1), (0, -1)]
CRUZ_GRANDE = CRUZ + [(2, 0), (-2, 0), (0, 2), (0, -2)]

# O carro, visto de lado: c = lataria, v = vidro, f = farol, r = roda.
CARRO = ["...cccc...", ".ccvvcvc..", "cccccccccf", ".r.....r.."]
CORES_DO_CARRO = {"c": "#ff5a5a", "v": "#9fd8ff", "f": "#fff6da", "r": "#ece8d8"}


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
    cada prédio ter um leve tom do projeto dele sem deixar de ser escuro."""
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
    """Células entre as estrelas a e b (algoritmo de Bresenham), uma sim, uma não."""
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
    # Deixa um vão de 3 células em cada ponta para não encostar nas estrelas.
    return caminho[3:-2:2]


# ── As partes da cena ────────────────────────────────────────────────────

def enfeites_do_fundo():
    """Poeira de estrelas e prédios distantes. Parados, só para dar profundidade."""
    sorte = random.Random("fundo")  # semente fixa: o fundo não muda a cada geração
    poeira = [(sorte.randrange(12, LARGURA - 12, 2), sorte.randrange(52, CHAO * P - 80, 2)) for _ in range(90)]
    # Faixas do céu: cada uma cobre daqui até a rua, a mais clara por último.
    pecas = [bloco(2, CHAO - (len(FAIXAS_DO_CEU) - k) * 13, LARGURA // P - 4, (len(FAIXAS_DO_CEU) - k) * 13, cor)
             for k, cor in enumerate(FAIXAS_DO_CEU)]
    pecas.append(f'<g class="t" style="animation-delay:.8s">{figura(LUA_FORMA, {"m": LUA}, 205, 13)}</g>')
    # A poeira aparece em três levas, e a última fica cintilando devagar.
    pecas += [
        f'<path class="{classe}" fill="{POEIRA}" d="{quadrados(poeira[leva::3], 2)}" style="animation-delay:{0.2 + leva * 0.5:.1f}s"/>'
        for leva, classe in enumerate(["t", "t", "cintila"])
    ]
    pecas.append('<g class="sobe">')
    x = 4
    while x < LARGURA // P - 4:
        largura = sorte.randint(6, 12)
        altura = sorte.randint(10, 34)
        pecas.append(bloco(x, CHAO - altura, largura, altura, PREDIO_AO_FUNDO))
        x += largura + sorte.randint(0, 2)
    pecas.append("</g>")
    return pecas


def constelacao(nome, dias, centro, atraso, ultimo_dia):
    """As estrelas de um projeto, ligadas na ordem do tempo, acima do prédio dele."""
    cor = CORES[nome]
    # A semente é o nome do projeto: a constelação fica igual a cada geração.
    sorte = random.Random(nome)
    ordenados = sorted(dias)
    largura = 104
    passo = largura / len(ordenados)
    estrelas = []  # (coluna, linha, dia) na grade de pixels
    for i, dia in enumerate(ordenados):
        x = centro - largura / 2 + (i + 0.5) * passo + sorte.uniform(-0.3, 0.3) * passo
        y = CEU_TOPO + sorte.random() * CEU_ALTURA
        estrelas.append((round(x / P), round(y / P), dia))

    pecas = []
    # Linhas primeiro, para as estrelas ficarem por cima. Cada ponto acende
    # um depois do outro e o último chega junto com a estrela de destino.
    for (xa, ya, _), (xb, yb, dia) in zip(estrelas, estrelas[1:]):
        pontos = linha_pontilhada((xa, ya), (xb, yb))
        for k, (cx, cy) in enumerate(pontos):
            espera = max(atraso(dia) - (len(pontos) - k) * PASSO_LINHA, 0)
            pecas.append(bloco(cx, cy, 1, 1, cor, f' class="l" style="animation-delay:{espera:.2f}s"'))
    for cx, cy, dia in estrelas:
        forma = PONTO if dias[dia] <= 2 else CRUZ if dias[dia] <= 6 else CRUZ_GRANDE
        classe = "u" if dia == ultimo_dia else "e"
        caminho = quadrados([((cx + i) * P, (cy + j) * P) for i, j in forma])
        pecas.append(f'<path class="{classe}" fill="{cor}" d="{caminho}" style="animation-delay:{atraso(dia):.2f}s"/>')
    return pecas


def predio(nome, dias, centro, indice, atraso, ultimo_dia):
    """O prédio de um projeto: altura = commits, janela acesa = dia de trabalho."""
    cor = CORES[nome]
    n_commits = sum(dias.values())
    andares = math.ceil(n_commits / COMMITS_POR_ANDAR)
    largura = 2 + JANELAS_POR_ANDAR * 5  # janela de 3 células + 2 de parede
    altura = andares * 5 + 2
    x = round(centro / P) - largura // 2
    topo = CHAO - altura

    # O prédio inteiro (parede, telhado e janelas apagadas) sobe do chão, um
    # depois do outro, da esquerda para a direita.
    subida = 0.5 + indice * 0.2
    parede = mistura(cor, PREDIO, 0.2)
    pecas = [f'<g class="sobe" style="animation-delay:{subida:.1f}s">', bloco(x, topo, largura, altura, parede)]
    # Um detalhe de telhado diferente a cada prédio, para a silhueta não
    # parecer gráfico de barras: antena, andar recuado ou caixa-d'água.
    telhado = [(x + 10, topo - 5, 1, 5), (x + 3, topo - 3, 16, 3), (x + 13, topo - 4, 5, 4)][indice % 3]
    pecas.append(bloco(*telhado, parede))
    if indice % 3 == 0:  # luz vermelha no alto da antena, como em prédio de verdade
        pecas.append(bloco(x + 10, topo - 6, 1, 1, "#ff5a5a", ' class="farol"'))

    vagas = [(x + 2 + coluna * 5, topo + 2 + andar * 5)
             for andar in range(andares) for coluna in range(JANELAS_POR_ANDAR)]
    pecas += [bloco(jx, jy, 3, 3, mistura(cor, JANELA_APAGADA, 0.1)) for jx, jy in vagas]
    pecas.append("</g>")
    # Cada dia de commits acende uma janela, sorteada com a semente do nome.
    acesas = random.Random(nome).sample(vagas, len(dias))
    for (jx, jy), dia in zip(acesas, sorted(dias)):
        classe = "u" if dia == ultimo_dia else "e"
        pecas.append(bloco(jx, jy, 3, 3, cor, f' class="{classe}" style="animation-delay:{atraso(dia):.2f}s"'))

    base = CHAO * P + 14
    # O nome é digitado assim que o prédio termina de subir.
    pecas.append(
        texto(nome, x * P, base, cor, digita=subida + SUBIDA)
        + f'<g class="t" style="animation-delay:{subida + SUBIDA + 0.5:.1f}s">'
        + texto(f"{n_commits} commits", x * P, base + 16, FRACO)
        + texto(f'{len(dias)} {"dia" if len(dias) == 1 else "dias"}', x * P, base + 32, FRACO)
        + "</g>"
    )
    return pecas


def enfeites_animados():
    """Carro que atravessa a rua e estrela cadente. Entram depois que a cena acendeu."""
    espera = INICIO_DAS_LUZES + DURACAO + 1
    rastro = "".join(bloco(175 + 2 * k, 20 - k, 1, 1, CLARO, f' opacity="{1 - k * 0.3:.1f}"') for k in range(4))
    return [
        f'<g class="cadente" style="animation-delay:{espera:.1f}s">{rastro}</g>',
        f'<g class="carro" style="animation-delay:{espera:.1f}s">{figura(CARRO, CORES_DO_CARRO, 140, CHAO - 4)}</g>',
    ]


def cortina():
    """Blocos escuros que cobrem a cena e somem em ordem sorteada: a tela
    "dissolve" ao abrir a página e a cidade aparece por baixo, já subindo."""
    sorte = random.Random("cortina")
    lado = 8  # em células
    return [bloco(x, y, lado, lado, FUNDO, f' class="c" style="animation-delay:{sorte.uniform(0.1, 1.3):.2f}s"')
            for y in range(0, ALTURA // P, lado) for x in range(0, LARGURA // P, lado)]


# ── A cena inteira ───────────────────────────────────────────────────────

def noite(dados):
    todos_os_dias = sorted({dia for dias in dados.values() for dia in dias})
    primeiro, ultimo_dia = date.fromisoformat(todos_os_dias[0]), todos_os_dias[-1]
    intervalo = max((date.fromisoformat(ultimo_dia) - primeiro).days, 1)
    total = sum(sum(dias.values()) for dias in dados.values())

    def atraso(iso):
        # A cena acende na ordem do calendário: dia mais antigo primeiro.
        return INICIO_DAS_LUZES + DURACAO * (date.fromisoformat(iso) - primeiro).days / intervalo

    vaga = (LARGURA - 56) / len(dados)  # largura da coluna de cada projeto
    pecas = enfeites_do_fundo()
    for indice, (nome, dias) in enumerate(dados.items()):
        centro = 28 + (indice + 0.5) * vaga
        pecas += constelacao(nome, dias, centro, atraso, ultimo_dia)
        pecas += predio(nome, dias, centro, indice, atraso, ultimo_dia)
    # Postes de luz nos vãos entre os prédios, acesos depois que eles sobem.
    pecas.append('<g class="t" style="animation-delay:2s">')
    for vao in range(1, len(dados)):
        x = round((28 + vao * vaga) / P)
        pecas += [bloco(x, CHAO - 7, 1, 7, "#2b3a67"), bloco(x - 1, CHAO - 8, 3, 1, LUZ_DO_POSTE)]
    pecas.append("</g>")
    pecas.append(bloco(7, CHAO, LARGURA // P - 14, 1, "#4f5f8f", ' class="t"'))  # a rua
    pecas += enfeites_animados()

    # Cor do rodapé = cor do projeto que recebeu o último commit.
    cor_do_ultimo = next(CORES[nome] for nome, dias in dados.items() if ultimo_dia in dias)
    cabecalho = f"{total} commits em {len(todos_os_dias)} dias, desde {data_curta(todos_os_dias[0])} de {primeiro.year}"
    legenda = f"estrela e janela acesa = um dia de trabalho · andar = {COMMITS_POR_ANDAR} commits"
    descricao = (
        f"Noite de commits de Nicolly Adler: {total} commits em {len(todos_os_dias)} dias, "
        f"de {data_curta(todos_os_dias[0])} a {data_curta(ultimo_dia)}. "
        + " ".join(f"{nome}: {sum(d.values())} commits em {len(d)} dias." for nome, d in dados.items())
    )
    estilo = f"""
.e{{animation:acende .3s steps(3,end) backwards}}
.l{{opacity:.45;animation:acende .1s steps(1,end) backwards}}
/* Estrela e janela do último commit piscam: é o "estou aqui agora" da cena. */
.u{{animation:acende .3s steps(3,end) backwards,pisca 1.4s steps(1,end) infinite}}
.farol{{animation:pisca 2s steps(1,end) infinite}}
.cintila{{animation:acende .4s steps(3,end) backwards,pisca 5s steps(1,end) infinite}}
/* Prédio sobe do chão: cresce de baixo para cima, em degraus. */
.sobe{{transform-box:fill-box;transform-origin:50% 100%;animation:sobe {SUBIDA}s steps(8,end) backwards}}
/* O carro e a estrela cadente passam e somem; o resto do ciclo é espera. */
.carro{{animation:passa 18s steps(150,end) backwards infinite}}
.cadente{{opacity:0;animation:cai 13s linear infinite}}
@keyframes sobe{{from{{transform:scaleY(0)}}}}
@keyframes passa{{0%{{transform:translateX(-640px)}}50%,100%{{transform:translateX(340px)}}}}
@keyframes cai{{0%{{opacity:0;transform:translate(0,0)}}1%{{opacity:1}}7%,100%{{opacity:0;transform:translate(-260px,130px)}}}}
/* A cortina some bloco por bloco; sem movimento, ela nem aparece. */
.c{{animation:some .01s steps(1,end) forwards}}
@keyframes some{{to{{opacity:0}}}}
@media (prefers-reduced-motion:reduce){{.c{{display:none}}}}"""
    corpo = "\n".join([
        texto("Noite de commits", BORDA_E, 24, CLARO, escala=3, digita=0.1),
        f'<g class="t" style="animation-delay:1.2s">{texto(cabecalho, BORDA_D, 27, FRACO, a_direita=True)}</g>',
        *pecas,
        f'<g class="t" style="animation-delay:{INICIO_DAS_LUZES + DURACAO + 0.5:.2f}s">',
        texto(legenda, BORDA_E, ALTURA - 30, FRACO),
        texto(f"● último commit: {data_curta(ultimo_dia)}", BORDA_D, ALTURA - 30, cor_do_ultimo, a_direita=True),
        "</g>",
        *cortina(),
    ])
    return painel(LARGURA, ALTURA, "Noite de commits", corpo, estilo, descricao, borda=LUA)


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
    # Linha pontilhada do fim do texto até a borda, como as das constelações.
    pontilhado = quadrados([(x, 20) for x in range(fim_do_texto + 16, LARGURA - 24, 2 * P)])
    corpo = (texto(">", 22, 13, cor, escala=3)
             + texto(frase, 44, 13, CLARO, escala=3, digita=0.3, classe="dl")
             + f'<path fill="{cor}" opacity=".45" d="{pontilhado}"/>')
    estilo = (".dl{animation:digita 12s steps(1,end) backwards infinite}\n"
              "@keyframes digita{0%{opacity:0}1%,92%{opacity:1}93%,100%{opacity:0}}")
    return painel(LARGURA, 44, frase, corpo, estilo, borda=cor)


def faixa_de_ferramentas():
    """Um selo por ferramenta, cada um com uma "janela" colorida que pisca de
    vez em quando, uma depois da outra, como as janelas da cidade."""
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
    SAIDA.write_text(noite(dados), encoding="utf-8")
    print(f"gravado {SAIDA.name} ({SAIDA.stat().st_size // 1024} KB)")
    menores = pecas_menores() | {"barra": barra_do_jogo(dados)}
    for nome, svg in menores.items():
        SAIDA.with_name(f"{nome}.svg").write_text(svg, encoding="utf-8")
    print(f"gravadas {len(menores)} peças menores (títulos, inventário, botões, cartas, barra e rodapé)")
