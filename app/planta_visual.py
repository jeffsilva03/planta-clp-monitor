"""
Gemeo digital da planta didatica (4 estacoes) em vista isometrica.

A animacao e dirigida pela variavel `sequencia` do CLP (passos 0 a 41):
cada passo define a posicao alvo de cada atuador, e a cena se move
suavemente ate ela. Funciona com o CLP real e com o modo --simular.

Somente biblioteca padrao (tkinter) -> roda no Windows 7 com Python 3.8.
"""
import math
import time

try:
    import tkinter as tk
except ImportError:  # permite testar a logica sem interface grafica
    tk = None

# ------------------------------------------------------------------ cores
FUNDO = "#1e1f26"
BANCADA = "#c3c8cf"
ALUMINIO = "#b9bfc8"
ESCURO = "#34383f"
AZUL = "#2b6fd6"
VIDRO = "#d7e9f2"
CORES_PECA = ["#d9dde3", "#d8343b", "#2c2c31"]   # prateada, vermelha, preta
DESTAQUE = "#3fb950"


def _rgb(c):
    return int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)


def tom(c, f):
    """f > 1 clareia, f < 1 escurece."""
    r, g, b = _rgb(c)
    if f >= 1:
        r, g, b = [v + (255 - v) * (f - 1) for v in (r, g, b)]
    else:
        r, g, b = [v * f for v in (r, g, b)]
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v))) for v in (r, g, b))


def _lerp(a, b, t):
    return a + (b - a) * t


def _casco(pts):
    """Envoltoria convexa (monotone chain)."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts

    def cruz(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    baixo, cima = [], []
    for p in pts:
        while len(baixo) >= 2 and cruz(baixo[-2], baixo[-1], p) <= 0:
            baixo.pop()
        baixo.append(p)
    for p in reversed(pts):
        while len(cima) >= 2 and cruz(cima[-2], cima[-1], p) <= 0:
            cima.pop()
        cima.append(p)
    return baixo[:-1] + cima[:-1]


# ------------------------------------------------------------------ cena 3D
class Cena:
    """Projecao 3D -> 2D e primitivas (caixa, cilindro, barra, rampa)."""

    # mundo: x = ao longo da linha (estacao 1 -> 4), y = para frente, z = para cima
    LIMITES = [(0, -12, -12), (440, -12, -12), (0, 72, -12), (440, 72, -12),
               (0, -12, 64), (440, -12, 64), (0, 72, 64), (440, 72, 64)]

    def __init__(self, largura, altura):
        self.largura, self.altura = largura, altura
        self.S, self.OX, self.OY = 1.0, 0.0, 0.0
        xs = [self._bruto(*p)[0] for p in self.LIMITES]
        ys = [self._bruto(*p)[1] for p in self.LIMITES]
        self.S = min((largura - 24) / (max(xs) - min(xs)), (altura - 34) / (max(ys) - min(ys)))
        self.OX = (largura - (max(xs) - min(xs)) * self.S) / 2 - min(xs) * self.S
        self.OY = 26 + (altura - 30 - (max(ys) - min(ys)) * self.S) / 2 - min(ys) * self.S
        self.itens = []

    @staticmethod
    def _bruto(x, y, z):
        return 0.9 * x - 0.55 * y, 0.12 * x + 0.42 * y - 0.95 * z

    def p(self, x, y, z):
        sx, sy = self._bruto(x, y, z)
        return (self.OX + sx * self.S, self.OY + sy * self.S)

    @staticmethod
    def prof(x, y, z):
        """Profundidade: maior = mais perto do observador."""
        return 0.611 * x + y + 0.519 * z

    # ---------------------------------------------------------- primitivas
    def item(self, chave, ops):
        self.itens.append((chave, len(self.itens), ops))

    def caixa(self, x0, y0, z0, dx, dy, dz, cor, chave=None, contorno=True):
        x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
        p = self.p
        lin = tom(cor, 0.72) if contorno else None
        ops = [
            ("poly", [p(x1, y0, z0), p(x1, y1, z0), p(x1, y1, z1), p(x1, y0, z1)], tom(cor, 0.78), lin),
            ("poly", [p(x0, y1, z0), p(x1, y1, z0), p(x1, y1, z1), p(x0, y1, z1)], cor, lin),
            ("poly", [p(x0, y0, z1), p(x1, y0, z1), p(x1, y1, z1), p(x0, y1, z1)], tom(cor, 1.18), lin),
        ]
        if chave is None:
            chave = self.prof(x0 + dx / 2, y0 + dy / 2, z0 + dz / 2)
        self.item(chave, ops)

    def _anel(self, cx, cy, z, r, n=22):
        return [self.p(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n), z)
                for i in range(n)]

    def cilindro(self, cx, cy, z0, h, r, cor, chave=None, vidro=False, extra=None):
        base, topo = self._anel(cx, cy, z0, r), self._anel(cx, cy, z0 + h, r)
        lado = _casco(base + topo)
        if vidro:
            ops = [("poly", lado, cor, tom(cor, 0.6))]
        else:
            ops = [("poly", lado, tom(cor, 0.8), tom(cor, 0.6)),
                   ("poly", topo, tom(cor, 1.15), tom(cor, 0.65))]
        if extra:
            ops += extra
        if chave is None:
            chave = self.prof(cx, cy, z0 + h / 2)
        self.item(chave, ops)

    def contorno_vidro(self, cx, cy, z0, h, r, chave):
        base, topo = self._anel(cx, cy, z0, r), self._anel(cx, cy, z0 + h, r)
        lado = _casco(base + topo)
        self.item(chave, [("line", lado + [lado[0]], "#8fb7c9", 1),
                          ("line", topo + [topo[0]], "#8fb7c9", 1)])

    def barra(self, a, b, z, larg, esp, cor, chave=None):
        """Barra horizontal de a=(x,y) ate b=(x,y)."""
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = math.hypot(dx, dy) or 1
        ox, oy = -dy / n * larg / 2, dx / n * larg / 2
        cant = [(a[0] + ox, a[1] + oy), (b[0] + ox, b[1] + oy), (b[0] - ox, b[1] - oy), (a[0] - ox, a[1] - oy)]
        sup = [self.p(x, y, z + esp) for x, y in cant]
        inf = [self.p(x, y, z) for x, y in cant]
        lado = _casco(sup + inf)
        ops = [("poly", lado, tom(cor, 0.75), tom(cor, 0.6)), ("poly", sup, tom(cor, 1.12), tom(cor, 0.65))]
        if chave is None:
            chave = self.prof((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, z)
        self.item(chave, ops)

    def peca(self, x, y, z, cor, chave=None):
        furo = self._anel(x, y, z + 6.01, 1.6, 10)
        self.cilindro(x, y, z, 6, 5, cor, chave=chave, extra=[("poly", furo, tom(cor, 0.55), None)])

    def render(self):
        ops = []
        for _, _, o in sorted(self.itens, key=lambda i: (i[0], i[1])):
            ops.extend(o)
        self.itens = []
        return ops


# ------------------------------------------------------------------ logica
# alvo de cada atuador por passo da sequencia (0 a 41)
def alvos(seq):
    return {
        "empurra": 1.0 if seq in (2, 3, 4) else 0.0,                 # Y1 magazine
        "braco1": 1.0 if seq in (1, 2, 6, 7) else 0.0,               # Y4/Y5 rotativo
        "elevador": 1.0 if seq in (10, 11, 12, 13) else 0.0,         # Y31/Y32
        "expulsor": 1.0 if seq == 12 else 0.0,                       # Y33
        "rampa": 1.0 if 13 <= seq <= 15 else 0.0,                    # deslizamento
        "furadeira": 1.0 if seq == 18 else 0.0,                      # E3_Y31/Y32
        "verificador": 1.0 if seq == 24 else 0.0,                    # E3_Y33
        "braco3": 1.0 if seq in (28, 29) else 0.0,                   # E3_Y37
        "eixo": 0.0 if 33 <= seq <= 36 else 1.0,                     # E4 motor (entrada/rampa 3)
        "desce4": 1.0 if seq in (34, 35, 38, 39) else 0.0,           # E4_Y41
    }


VELOCIDADE = {"empurra": 2.5, "braco1": 1.5, "elevador": 1.2, "expulsor": 3.0, "rampa": 1.4,
              "furadeira": 1.6, "verificador": 2.2, "braco3": 1.0, "eixo": 0.9, "desce4": 2.2}


def giros_no_ciclo(seq):
    if seq < 16:
        return 0
    if seq < 22:
        return 1
    if seq < 26:
        return 2
    return 3


class Planta:
    def __init__(self):
        self.seq = 0
        self.ligado = False
        self.conectado = True
        self.pecas = 0
        self.base_giros = 0
        self.ciclo = 0
        self.atu = {k: 0.0 for k in VELOCIDADE}
        self.atu["eixo"] = 1.0
        self.mesa = 0.0                 # angulo atual da mesa (graus)
        self.relogio = 0.0

    def atualizar(self, seq, ligado, pecas):
        seq, pecas = int(seq), int(pecas)
        if self.seq >= 26 and seq < 16:      # ciclo completou (mesmo se algum passo foi pulado)
            self.base_giros += 3
            self.ciclo += 1
        self.seq, self.ligado, self.pecas = seq, bool(ligado), pecas
        self.conectado = True

    def passo(self, dt):
        self.relogio += dt
        alvo = alvos(self.seq)
        for k, v in alvo.items():
            atual = self.atu[k]
            if k == "rampa" and v == 0:
                self.atu[k] = 0.0
                continue
            d = VELOCIDADE[k] * dt
            self.atu[k] = min(v, atual + d) if v > atual else max(v, atual - d)
        alvo_mesa = (self.base_giros + giros_no_ciclo(self.seq)) * 90.0
        d = 120.0 * dt
        self.mesa = min(alvo_mesa, self.mesa + d) if alvo_mesa > self.mesa else max(alvo_mesa, self.mesa - d)

    # ---------------------------------------------------------- desenho
    def desenhar(self, c):
        a = self.atu
        seq = self.seq
        cor_atual = CORES_PECA[self.ciclo % 3]
        P = c.prof

        # bancadas
        nomes = [("E1  Distribuicao", 0, 105), ("E2  Elevador", 110, 105),
                 ("E3  Processamento", 220, 105), ("E4  Manipulacao", 330, 110)]
        ativa = 0 if seq <= 9 else 1 if seq <= 15 else 2 if seq <= 32 else 3
        if seq == 0:
            ativa = -1
        for i, (nome, x0, dx) in enumerate(nomes):
            c.caixa(x0, 0, -10, dx, 70, 10, BANCADA, chave=-1000 + i)
            linhas = [("line", [c.p(x0 + 2, y, 0.05), c.p(x0 + dx - 2, y, 0.05)], tom(BANCADA, 0.86), 1)
                      for y in (12, 24, 36, 48, 60)]
            c.item(-900 + i, linhas)
            c.item(5000, [("text", c.p(x0 + dx / 2, 70, -5), nome, DESTAQUE if i == ativa else ESCURO, 9, True)])

        # ---------------- E1: torre de sinalizacao
        pisca = int(self.relogio * 2.5) % 2 == 0
        verm = amar = verde = False
        if not self.conectado:
            verm = True
        elif self.ligado and seq != 0:
            verde = True
        elif self.ligado and seq == 0:
            amar = pisca
        elif seq != 0:
            verde = pisca
        c.cilindro(8, 8, 0, 40, 1.4, ALUMINIO, chave=P(8, 8, 0))
        for j, (cor, aceso) in enumerate([("#e5484d", verm), ("#f0a020", amar), ("#3fb950", verde)]):
            c.cilindro(8, 8, 40 + j * 6, 6, 3.2, cor if aceso else tom(cor, 0.38), chave=P(8, 8, 1) + j * 0.01)

        # E1: unidade de conservacao (regulador azul)
        c.caixa(44, 3, 0, 7, 6, 16, ALUMINIO)
        c.cilindro(47.5, 6, 16, 6, 2.8, AZUL)

        # E1: magazine
        c.caixa(10, 29, 0, 36, 12, 2, ESCURO, chave=P(10, 29, 0))
        e = a["empurra"]
        c.caixa(6 + e * 13, 32, 2, 13, 6, 5, "#55595f", chave=P(12 + e * 13, 32, 2))
        dono = self._dono()
        c.cilindro(25, 35, 2, 46, 6.5, VIDRO, chave=P(25, 35, 0), vidro=True)
        for j in range(4):
            c.peca(25, 35, 8 + 6 * j, CORES_PECA[(self.ciclo + 1 + j) % 3], chave=P(25, 35, 1) + j * 0.01)
        c.contorno_vidro(25, 35, 2, 46, 6.5, chave=P(25, 35, 2))

        # E1: braco rotativo com ventosa
        ang = math.radians(180 + a["braco1"] * 180)
        px, py = 81, 35
        tx, ty = px + 43 * math.cos(ang), py + 43 * math.sin(ang)
        c.cilindro(px, py, 0, 14, 4.5, ESCURO, chave=P(px, py, 0))
        c.barra((px, py), (tx, ty), 14, 5, 3, ALUMINIO, chave=P(min(px, tx), min(py, ty), 14) + 30)
        c.cilindro(tx, ty, 8, 6, 2.8, ESCURO, chave=P(tx, ty, 8) + 30.5)

        # ---------------- E2: elevador
        zl = 2 + a["elevador"] * 38
        c.caixa(119, 21, 0, 10, 5, 62, ALUMINIO, chave=P(119, 21, 0))
        c.caixa(131, 21, 0, 4, 5, 50, "#222222", chave=P(131, 21, 0))          # esteira porta-cabos
        c.caixa(116, 26, zl - 3, 16, 17, 3, ESCURO, chave=P(116, 26, zl))
        c.caixa(108, 33, 0, 4, 4, 41, ALUMINIO, chave=P(108, 33, 0))
        c.caixa(104, 31, 41, 10, 8, 6, ALUMINIO, chave=P(104, 31, 44))
        ponta = 114 + a["expulsor"] * 18
        c.caixa(114, 34, 43, ponta - 114 + 0.01, 2, 2, "#8a9099", chave=P(114, 34, 44) + 0.1)
        c.caixa(ponta, 32, 41, 2, 6, 6, ESCURO, chave=P(ponta, 32, 44) + 0.2)

        # E2: rampa com colchao de ar ate a mesa
        def z_rampa(x):
            return _lerp(39, 11, (x - 139) / (243 - 139))
        c.caixa(176, 33, 0, 4, 4, z_rampa(178) - 1, ALUMINIO, chave=P(176, 33, 0))
        c.caixa(214, 33, 0, 4, 4, z_rampa(216) - 1, ALUMINIO, chave=P(214, 33, 0))
        sup = [c.p(139, 29, 39), c.p(243, 29, 11), c.p(243, 41, 11), c.p(139, 41, 39)]
        frente = [c.p(139, 41, 39), c.p(243, 41, 11), c.p(243, 41, 9), c.p(139, 41, 37)]
        ops = [("poly", frente, tom(ALUMINIO, 0.8), tom(ALUMINIO, 0.6)),
               ("poly", sup, tom(ALUMINIO, 1.1), tom(ALUMINIO, 0.6))]
        if 11 <= seq <= 14:
            for k in range(8):
                xx = 145 + k * 12
                ops.append(("poly", c._anel(xx, 35, z_rampa(xx) + 0.3, 1.2, 8), "#7fd4ff", None))
        c.item(P(139, 29, 11), ops)

        # ---------------- E3: mesa giratoria
        cx, cy = 265, 35
        c.cilindro(cx, cy, 0, 7, 8, ESCURO, chave=P(cx, cy - 30, 0))
        ninhos = []
        for i in range(4):
            g = math.radians(180 + self.mesa + i * 90)
            ninhos.append(("poly", c._anel(cx + 18 * math.cos(g), cy + 18 * math.sin(g), 10.02, 5.6, 16),
                           tom(ALUMINIO, 0.72), tom(ALUMINIO, 0.5)))
        c.cilindro(cx, cy, 7, 3, 28, ALUMINIO, chave=P(cx, cy - 28, 7), extra=ninhos)

        # E3: furadeira (fundo da mesa)
        hz = 30 - a["furadeira"] * 14
        c.caixa(262, 0, 0, 6, 4, 58, ALUMINIO, chave=P(262, 0, 0))
        c.caixa(262, 0, 50, 6, 20, 4, ALUMINIO, chave=P(265, 6, 52))
        c.caixa(260, 12, hz, 10, 10, 12, "#8a9099", chave=P(265, 17, hz + 6))
        motor_on = seq in (18, 19)
        cor_motor = "#f0a020" if motor_on and pisca else AZUL
        c.caixa(261.5, 13.5, hz + 12, 7, 7, 8, cor_motor, chave=P(265, 17, hz + 16))
        c.item(P(265, 17, hz - 3), [("line", [c.p(265, 17, hz), c.p(265, 17, hz - 6)], "#444", 3)])

        # E3: verificador de furo
        vz = 28 - a["verificador"] * 10
        c.caixa(305, 33, 0, 4, 4, 42, ALUMINIO, chave=P(305, 33, 0))
        c.caixa(280, 33, 38, 29, 4, 4, ALUMINIO, chave=P(295, 35, 40))
        c.cilindro(283, 35, vz, 12, 2.4, "#8a9099", chave=P(283, 35, vz + 6))

        # E3: transferidor (trilho + carro com ventosa)
        bx = _lerp(350, 265, a["braco3"])
        c.caixa(232, 51, 0, 4, 4, 32, ALUMINIO, chave=P(232, 51, 0))
        c.caixa(358, 51, 0, 4, 4, 32, ALUMINIO, chave=P(358, 51, 0))
        trilho = P(297, 53, 33)
        c.caixa(232, 51, 32, 130, 4, 3, ALUMINIO, chave=trilho)
        c.caixa(bx - 5, 50, 25, 10, 6, 10, "#8a9099", chave=trilho + 1)
        c.cilindro(bx, 53, 16, 9, 2.6, ESCURO, chave=trilho + 1.1)

        # ---------------- E4: entrada, rampas e eixo linear
        c.caixa(343, 46, 0, 14, 14, 10, ESCURO, chave=P(343, 46, 0))

        def z4(x):
            return _lerp(10, 3, (x - 345) / (432 - 345))
        c.caixa(425, 8, 0, 7, 40, 3, ALUMINIO, chave=P(425, 8, 0))
        for yy in (40, 28, 16):
            sup = [c.p(345, yy - 5, 10), c.p(432, yy - 5, 3), c.p(432, yy + 5, 3), c.p(345, yy + 5, 10)]
            fr = [c.p(345, yy + 5, 10), c.p(432, yy + 5, 3), c.p(432, yy + 5, 1), c.p(345, yy + 5, 8)]
            c.item(P(345, yy - 5, 3), [("poly", fr, tom(ALUMINIO, 0.78), tom(ALUMINIO, 0.6)),
                                       ("poly", sup, tom(ALUMINIO, 1.08), tom(ALUMINIO, 0.6))])
        # pecas guardadas nas rampas
        for j, cor in enumerate([CORES_PECA[0], CORES_PECA[0]]):
            x = 416 - 11 * j
            c.peca(x, 40, z4(x), cor, chave=P(x, 40, 3) + 0.5)
        for j in range(2):
            x = 416 - 11 * j
            c.peca(x, 28, z4(x), CORES_PECA[2], chave=P(x, 28, 3) + 0.5)
        guardadas = min(self.pecas, 5)
        for j in range(guardadas):
            x = 416 - 11 * j
            c.peca(x, 16, z4(x), CORES_PECA[(self.ciclo - guardadas + j) % 3], chave=P(x, 16, 3) + 0.5)

        gy = _lerp(53, 16, a["eixo"])
        gz = 34 - a["desce4"] * 18
        c.caixa(348, 4, 0, 4, 4, 58, ALUMINIO, chave=P(348, 4, 0))
        c.caixa(347, 4, 56, 6, 54, 3, ALUMINIO, chave=P(350, 30, 58))
        c.caixa(344, gy - 6, 47, 12, 12, 9, "#9aa0a8", chave=P(350, gy, 51) + 2)
        c.cilindro(350, gy, 38, 9, 3.4, "#c9ced4", chave=P(350, gy, 40) + 2.1,
                   extra=[("poly", c._anel(350, gy, 41, 3.45), AZUL, None)])
        c.item(P(350, gy, 30) + 2.2, [("line", [c.p(350, gy, 38), c.p(350, gy, gz + 4)], "#777", 2)])
        c.cilindro(350, gy, gz, 4, 3, ESCURO, chave=P(350, gy, gz) + 2.3)

        # ---------------- peca em processo
        if dono is not None:
            x, y, z, k = self._posicao_peca(dono, tx, ty, zl, ponta, bx, gy, gz, cx, cy)
            c.peca(x, y, z, cor_atual, chave=k)

        # titulo
        if not self.conectado:
            txt, cor = "SEM CONEXAO COM O CLP", "#f85149"
        elif self.ligado:
            txt, cor = "MODO AUTOMATICO LIGADO", DESTAQUE
        else:
            txt, cor = ("PAUSADO", "#d29922") if seq != 0 else ("MODO AUTOMATICO DESLIGADO", "#9aa0ad")
        c.item(6000, [("text", (12, 12), "PLANTA  |  passo %d" % seq, "#eceff4", 10, True, "w"),
                      ("text", (c.largura - 12, 12), txt, cor, 9, True, "e")])

    def _dono(self):
        s = self.seq
        if s <= 4:
            return "magazine"
        if s <= 7:
            return "braco1"
        if s <= 12:
            return "elevador"
        if s <= 15:
            return "rampa"
        if s <= 28:
            return "mesa"
        if s <= 30:
            return "braco3"
        if s <= 35:
            return "entrada4"
        if s <= 38:
            return "eixo"
        return "rampa3"

    def _posicao_peca(self, dono, tx, ty, zl, ponta, bx, gy, gz, cx, cy):
        P = Cena.prof
        a = self.atu
        if dono == "magazine":
            x = 25 + a["empurra"] * 13
            return x, 35, 2, P(x, 35, 1) + 0.02
        if dono == "braco1":
            if self.seq == 7 and a["braco1"] > 0.98:
                return 124, 35, zl, P(124, 35, zl) + 0.3
            return tx, ty, 2, P(tx, ty, 8) + 30.4
        if dono == "elevador":
            x = max(124, ponta + 5) if self.seq == 12 else 124
            return x, 35, zl, P(x, 35, zl) + 0.3
        if dono == "rampa":
            t = a["rampa"]
            x, z = _lerp(137, 247, t), _lerp(40, 10, t)
            return x, 35, z, P(x, 35, z) + 5
        if dono == "mesa":
            rel = self.mesa - self.base_giros * 90.0
            g = math.radians(180 + rel)
            x, y = cx + 18 * math.cos(g), cy + 18 * math.sin(g)
            return x, y, 10, max(P(x, y, 10), P(cx, cy - 28, 7) + 0.5)
        if dono == "braco3":
            return bx, 53, 10, P(bx, 53, 10) + 0.5
        if dono == "entrada4":
            return 350, 53, 10, P(350, 53, 10) + 0.5
        if dono == "eixo":
            return 350, gy, gz - 6, P(350, gy, gz) + 2.25
        return 350, 16, 10, P(350, 16, 10) + 1


# ------------------------------------------------------------------ widget tkinter
if tk is not None:
    class PlantaWidget(tk.Canvas):
        """Canvas com a planta animada. Chame atualizar() a cada leitura do CLP."""

        def __init__(self, master, largura=860, altura=330):
            tk.Canvas.__init__(self, master, width=largura, height=altura, bg=FUNDO,
                               highlightthickness=0)
            self.planta = Planta()
            self.cena = Cena(largura, altura)
            self._t = time.time()
            self.after(60, self._loop)

        def atualizar(self, seq, ligado, pecas):
            self.planta.atualizar(seq, ligado, pecas)

        def sem_conexao(self):
            self.planta.conectado = False

        def _loop(self):
            agora = time.time()
            self.planta.passo(min(0.2, agora - self._t))
            self._t = agora
            self.planta.desenhar(self.cena)
            self.delete("all")
            for op in self.cena.render():
                if op[0] == "poly":
                    pts = [v for xy in op[1] for v in xy]
                    self.create_polygon(pts, fill=op[2], outline=op[3] or "")
                elif op[0] == "line":
                    pts = [v for xy in op[1] for v in xy]
                    self.create_line(pts, fill=op[2], width=op[3])
                else:
                    ancora = op[6] if len(op) > 6 else "center"
                    self.create_text(op[1][0], op[1][1], text=op[2], fill=op[3], anchor=ancora,
                                     font=("Segoe UI", op[4], "bold" if op[5] else "normal"))
            self.after(66, self._loop)
