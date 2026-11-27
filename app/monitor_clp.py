"""
Monitoramento do CLP - planta de manufatura (CompactLogix 1769-L32E)

Comandos: Ligar / Desligar o modo automatico e zerar o contador.
Monitoramento: pecas produzidas, etapa atual da sequencia e condicoes de partida.

Requisitos: Python 3.8 + pylogix  (pip install pylogix)
            planta_visual.py na mesma pasta (desenho animado da planta)
            planta3d.html na mesma pasta (planta 3D no navegador: botao 'Abrir 3D')

Uso:
    python monitor_clp.py                    -> conecta em 192.168.0.103
    python monitor_clp.py --ip 192.168.0.103
    python monitor_clp.py --simular          -> testa a tela sem o CLP
"""
import argparse
import csv
import http.server
import json
import os
import queue
import random
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime

from planta_visual import PlantaWidget   # gemeo digital (mesma pasta)

# ------------------------------------------------------------------ config
IP_PADRAO = "192.168.0.103"
SLOT = 0                  # CompactLogix: processador no slot 0
INTERVALO = 0.5           # segundos entre leituras
ARQUIVO_LOG = "pecas_produzidas.csv"
PORTA_WEB = 8765            # planta 3D em http://localhost:8765
PASTA = os.path.dirname(os.path.abspath(__file__))

TAG_LIGAR = "HMI_LIGAR"
TAG_DESLIGAR = "HMI_DESLIGAR"
TAG_LIGADO = "HMI_LIGADO"
TAG_PECAS = "PECAS_PRODUZIDAS"
TAG_SEQ = "Program:MainProgram.sequencia"   # tag do escopo do programa
TAG_PRESSAO = "B0"                           # pressostato
TAG_FURADEIRA = "E3_B21"                     # furadeira em cima

TAGS_LEITURA = [TAG_PECAS, TAG_LIGADO, TAG_SEQ, TAG_PRESSAO, TAG_FURADEIRA]

ETAPAS = {
    0: "Aguardando partida",
    1: "E1/2 - Rotativo indo para a plataforma",
    2: "E1/2 - Avancando magazine",
    3: "E1/2 - Rotativo indo para o magazine",
    4: "E1/2 - Pegando peca com vacuo",
    5: "E1/2 - Recuando magazine",
    6: "E1/2 - Levando peca para a plataforma",
    7: "E1/2 - Soltando peca (sopro)",
    8: "E1/2 - Retirando rotativo do elevador",
    9: "E1/2 - Aguardando braco sair",
    10: "E1/2 - Subindo plataforma",
    11: "E1/2 - Ligando colchao de ar",
    12: "E1/2 - Empurrando peca para a rampa",
    13: "E1/2 - Recuando expulsor",
    14: "E1/2 - Descendo plataforma",
    15: "E3 - Aguardando peca na mesa giratoria",
    16: "E3 - Primeiro giro da mesa",
    17: "E3 - Aguardando posicao da mesa",
    18: "E3 - Descendo furadeira",
    19: "E3 - Subindo furadeira",
    20: "E3 - Furacao finalizada",
    22: "E3 - Segundo giro da mesa",
    23: "E3 - Aguardando segunda posicao",
    24: "E3 - Descendo verificador de furo",
    25: "E3 - Subindo verificador",
    26: "E3 - Terceiro giro da mesa",
    27: "E3 - Aguardando terceira posicao",
    28: "E3 - Levando ventosa ate a peca",
    29: "E3 - Pegando peca com vacuo",
    30: "E3 - Levando peca para a esteira",
    31: "E3 - Soltando peca na esteira",
    32: "E3 -> E4 - Transferencia",
    33: "E4 - Posicionando ventosa na entrada",
    34: "E4 - Descendo ventosa",
    35: "E4 - Pegando peca com vacuo",
    36: "E4 - Subindo com a peca",
    37: "E4 - Movendo ate a rampa 3",
    38: "E4 - Descendo peca na rampa",
    39: "E4 - Soltando peca",
    40: "E4 - Subindo ventosa",
    41: "E4 - Processo concluido",
}
TOTAL_ETAPAS = 41
LARG_BARRA = 812


# ------------------------------------------------------------------ conexao
class ConexaoCLP:
    """Conexao real com o CLP via pylogix (EtherNet/IP)."""

    def __init__(self, ip):
        from pylogix import PLC  # importado aqui para o modo --simular rodar sem pylogix
        self.plc = PLC()
        self.plc.IPAddress = ip
        self.plc.ProcessorSlot = SLOT
        self.plc.SocketTimeout = 3.0

    def ler(self, tags):
        respostas = self.plc.Read(tags)
        valores = {}
        for r in respostas:
            if r.Status != "Success":
                raise IOError("{}: {}".format(r.TagName, r.Status))
            valores[r.TagName] = r.Value
        return valores

    def escrever(self, tag, valor):
        r = self.plc.Write(tag, valor)
        if r.Status != "Success":
            raise IOError("{}: {}".format(tag, r.Status))

    def fechar(self):
        self.plc.Close()


class CLPSimulado:
    """Imita a logica do CLP para testar a tela em casa."""

    def __init__(self):
        self.tags = {TAG_PECAS: 0, TAG_LIGADO: False, TAG_SEQ: 0,
                     TAG_PRESSAO: True, TAG_FURADEIRA: True,
                     TAG_LIGAR: False, TAG_DESLIGAR: False}
        self._ultimo_passo = time.time()

    def _scan(self):
        t = self.tags
        if t[TAG_LIGAR]:
            t[TAG_LIGADO], t[TAG_LIGAR] = True, False
        if t[TAG_DESLIGAR]:
            t[TAG_LIGADO], t[TAG_DESLIGAR] = False, False
        if not t[TAG_LIGADO] and t[TAG_SEQ] != 0:      # pausado no meio do ciclo
            return
        if time.time() - self._ultimo_passo < 0.8:   # ~0,8 s por passo, perto da planta real
            return
        self._ultimo_passo = time.time()
        seq = t[TAG_SEQ]
        if seq == 0:
            if t[TAG_LIGADO] and t[TAG_PRESSAO] and t[TAG_FURADEIRA]:
                t[TAG_SEQ] = 1
        elif seq == 41:
            t[TAG_PECAS] += 1
            t[TAG_SEQ] = 0
        else:
            t[TAG_SEQ] = 22 if seq == 20 else seq + 1

    def ler(self, tags):
        self._scan()
        if random.random() < 0.002:
            raise IOError("falha simulada de comunicacao")
        return {k: self.tags[k] for k in tags}

    def escrever(self, tag, valor):
        self.tags[tag] = valor

    def fechar(self):
        pass


# ------------------------------------------------------------------ worker
class Monitor(threading.Thread):
    """Le o CLP em segundo plano para a tela nunca travar."""

    def __init__(self, fabrica_conexao, saida, comandos):
        super().__init__(daemon=True)
        self.fabrica = fabrica_conexao
        self.saida = saida
        self.comandos = comandos
        self.rodando = True

    def run(self):
        conn = None
        while self.rodando:
            try:
                if conn is None:
                    conn = self.fabrica()
                while not self.comandos.empty():
                    tag, valor = self.comandos.get_nowait()
                    conn.escrever(tag, valor)
                self.saida.put(("dados", conn.ler(TAGS_LEITURA)))
            except Exception as erro:  # rede caiu, CLP desligado, tag inexistente...
                self.saida.put(("erro", str(erro)))
                if conn is not None:
                    try:
                        conn.fechar()
                    except Exception:
                        pass
                conn = None
                time.sleep(2)  # espera antes de tentar reconectar
                continue
            time.sleep(INTERVALO)
        if conn is not None:
            conn.fechar()


# ------------------------------------------------------------------ tela
COR_FUNDO = "#1e1f26"
COR_CARTAO = "#2a2c36"
COR_TEXTO = "#eceff4"
COR_SUAVE = "#9aa0ad"
COR_OK = "#3fb950"
COR_ERRO = "#f85149"
COR_ALERTA = "#d29922"


# ------------------------------------------------------------------ servidor da planta 3D
def iniciar_servidor_web(estado, comandos, porta):
    """Serve planta3d.html e o estado do CLP em JSON (somente nesta maquina)."""

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _resposta(self, codigo, corpo, tipo):
            self.send_response(codigo)
            self.send_header("Content-Type", tipo)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)

        def do_GET(self):
            if self.path.startswith("/estado"):
                self._resposta(200, json.dumps(estado["v"]).encode("utf-8"), "application/json")
            elif self.path == "/" or self.path.startswith("/?") or self.path.startswith("/planta3d.html"):
                try:
                    with open(os.path.join(PASTA, "planta3d.html"), "rb") as f:
                        corpo = f.read()
                except OSError:
                    self._resposta(404, "planta3d.html nao esta na pasta do app".encode("utf-8"), "text/plain; charset=utf-8")
                    return
                self._resposta(200, corpo, "text/html; charset=utf-8")
            else:
                self._resposta(404, b"", "text/plain")

        def do_POST(self):
            if self.path != "/comando":
                self._resposta(404, b"", "text/plain")
                return
            n = int(self.headers.get("Content-Length", 0) or 0)
            tag = self.rfile.read(n).decode("utf-8", "ignore").strip()
            if tag in (TAG_LIGAR, TAG_DESLIGAR):
                comandos.put((tag, True))
            elif tag == "ZERAR":
                comandos.put((TAG_PECAS, 0))
            self._resposta(200, b"ok", "text/plain")

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", porta), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class App(tk.Tk):
    def __init__(self, ip, simular):
        super().__init__()
        self.title("Monitor da Planta - CLP {}".format("SIMULADO" if simular else ip))
        self.configure(bg=COR_FUNDO, padx=12, pady=10)
        self.resizable(False, False)

        self.dados_q = queue.Queue()
        self.comandos_q = queue.Queue()
        self.ultimas_pecas = None
        self.inicio_sessao = time.time()
        self.pecas_inicio = None
        self.ignorar_ate = 0.0
        self.estado_web = {"v": {"conectado": False, "seq": 0, "ligado": False, "pecas": 0}}
        self.url_3d = None

        self._montar_tela(ip, simular)
        try:
            iniciar_servidor_web(self.estado_web, self.comandos_q, PORTA_WEB)
            self.url_3d = "http://localhost:{}/".format(PORTA_WEB)
        except OSError as erro:
            self.lbl_msg.config(text="Planta 3D indisponivel (porta {} ocupada: {})".format(PORTA_WEB, erro))

        fabrica = CLPSimulado if simular else (lambda: ConexaoCLP(ip))
        self.monitor = Monitor(fabrica, self.dados_q, self.comandos_q)
        self.monitor.start()
        self.after(100, self._atualizar)
        self.protocol("WM_DELETE_WINDOW", self._fechar)

    # -------------------------------------------------------- layout
    def _rotulo(self, pai, texto, tam=10, cor=COR_SUAVE, negrito=False):
        fonte = ("Segoe UI", tam, "bold" if negrito else "normal")
        return tk.Label(pai, text=texto, font=fonte, fg=cor, bg=pai["bg"])

    def _cartao(self, linha, coluna, colspan=1):
        f = tk.Frame(self, bg=COR_CARTAO, padx=16, pady=12)
        f.grid(row=linha, column=coluna, columnspan=colspan, sticky="nsew", padx=6, pady=6)
        return f

    def _montar_tela(self, ip, simular):
        topo = tk.Frame(self, bg=COR_FUNDO)
        topo.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 8))
        self._rotulo(topo, "Planta de Manufatura", 16, COR_TEXTO, True).pack(side="left")
        self.lbl_conexao = self._rotulo(topo, "Conectando...", 10, COR_ALERTA, True)
        self.lbl_conexao.pack(side="right")

        # planta animada (segue a sequencia do CLP)
        self.planta = PlantaWidget(self, largura=860, altura=330)
        self.planta.grid(row=1, column=0, columnspan=2, padx=6, pady=(0, 4))

        # contador
        c = self._cartao(2, 0)
        self._rotulo(c, "PECAS PRODUZIDAS").pack(anchor="w")
        self.lbl_pecas = self._rotulo(c, "--", 30, COR_TEXTO, True)
        self.lbl_pecas.pack(anchor="w")
        self.lbl_taxa = self._rotulo(c, "nesta sessao: 0")
        self.lbl_taxa.pack(anchor="w")

        # estado
        c = self._cartao(2, 1)
        self._rotulo(c, "MODO AUTOMATICO").pack(anchor="w")
        self.lbl_modo = self._rotulo(c, "--", 18, COR_TEXTO, True)
        self.lbl_modo.pack(anchor="w", pady=(2, 4))
        self.lbl_pressao = self._rotulo(c, "Pressao de ar: --")
        self.lbl_pressao.pack(anchor="w")
        self.lbl_furadeira = self._rotulo(c, "Furadeira em cima: --")
        self.lbl_furadeira.pack(anchor="w")

        # etapa
        c = self._cartao(3, 0, 2)
        self._rotulo(c, "ETAPA ATUAL").pack(anchor="w")
        self.lbl_etapa = self._rotulo(c, "--", 14, COR_TEXTO, True)
        self.lbl_etapa.pack(anchor="w", pady=(2, 6))
        self.barra = tk.Canvas(c, width=LARG_BARRA, height=10, bg="#3a3d4a", highlightthickness=0)
        self.barra.pack(anchor="w")
        self.barra_fill = self.barra.create_rectangle(0, 0, 0, 10, fill=COR_OK, width=0)

        # botoes
        b = tk.Frame(self, bg=COR_FUNDO)
        b.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        estilo = dict(font=("Segoe UI", 12, "bold"), fg="white", bd=0,
                      padx=20, pady=8, cursor="hand2", activeforeground="white")
        self.btn_ligar = tk.Button(b, text="LIGAR", bg="#238636", activebackground="#2ea043",
                                   command=lambda: self._comando(TAG_LIGAR), **estilo)
        self.btn_ligar.pack(side="left", expand=True, fill="x", padx=6)
        self.btn_desligar = tk.Button(b, text="DESLIGAR", bg="#da3633", activebackground="#f85149",
                                      command=lambda: self._comando(TAG_DESLIGAR), **estilo)
        self.btn_desligar.pack(side="left", expand=True, fill="x", padx=6)
        self.btn_zerar = tk.Button(b, text="Zerar contador", bg="#3a3d4a", activebackground="#4a4e5e",
                                   command=self._zerar, **estilo)
        self.btn_zerar.pack(side="left", expand=True, fill="x", padx=6)
        self.btn_3d = tk.Button(b, text="Abrir 3D", bg="#2b6fd6", activebackground="#3b7fe6",
                                command=self._abrir_3d, **estilo)
        self.btn_3d.pack(side="left", expand=True, fill="x", padx=6)

        self.lbl_msg = self._rotulo(self, "DESLIGAR pausa a planta na hora; LIGAR continua do mesmo passo.", 9)
        self.lbl_msg.grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

    # -------------------------------------------------------- comandos
    def _comando(self, tag):
        self.comandos_q.put((tag, True))
        acao = "Ligar" if tag == TAG_LIGAR else "Desligar"
        self.lbl_msg.config(text="Comando enviado: {} ({})".format(acao, datetime.now().strftime("%H:%M:%S")))

    def _zerar(self):
        self.comandos_q.put((TAG_PECAS, 0))
        self.ultimas_pecas = None      # ignora leituras antigas que ainda chegarem
        self.pecas_inicio = None
        self.ignorar_ate = time.time() + 1.5
        self.inicio_sessao = time.time()
        self.lbl_msg.config(text="Contador zerado ({})".format(datetime.now().strftime("%H:%M:%S")))

    # -------------------------------------------------------- atualizacao
    def _atualizar(self):
        ultimo = None
        while not self.dados_q.empty():
            ultimo = self.dados_q.get_nowait()
        if ultimo:
            tipo, valor = ultimo
            if tipo == "dados":
                self._mostrar(valor)
            else:
                self.lbl_conexao.config(text="Sem conexao: " + valor[:60], fg=COR_ERRO)
                self.estado_web["v"] = dict(self.estado_web["v"], conectado=False)
                self.planta.sem_conexao()
        self.after(200, self._atualizar)

    def _mostrar(self, d):
        self.lbl_conexao.config(text="Conectado", fg=COR_OK)

        pecas = int(d[TAG_PECAS])
        self.planta.atualizar(d[TAG_SEQ], d[TAG_LIGADO], pecas)
        self.estado_web["v"] = {"conectado": True, "seq": int(d[TAG_SEQ]),
                                "ligado": bool(d[TAG_LIGADO]), "pecas": pecas}
        if time.time() < self.ignorar_ate:
            return
        if self.pecas_inicio is None:
            self.pecas_inicio = pecas
        if self.ultimas_pecas is not None and pecas > self.ultimas_pecas:
            self._registrar(pecas)
        self.ultimas_pecas = pecas
        self.lbl_pecas.config(text=str(pecas))
        sessao = max(0, pecas - self.pecas_inicio)
        minutos = (time.time() - self.inicio_sessao) / 60
        taxa = sessao / minutos if minutos > 0.5 else 0
        self.lbl_taxa.config(text="nesta sessao: {}  |  {:.1f} pecas/min".format(sessao, taxa))

        ligado = bool(d[TAG_LIGADO])
        seq_atual = int(d[TAG_SEQ])
        if ligado:
            self.lbl_modo.config(text="LIGADO", fg=COR_OK)
        elif seq_atual != 0:
            self.lbl_modo.config(text="PAUSADO", fg=COR_ALERTA)
        else:
            self.lbl_modo.config(text="DESLIGADO", fg=COR_SUAVE)
        self._sim_nao(self.lbl_pressao, "Pressao de ar", d[TAG_PRESSAO])
        self._sim_nao(self.lbl_furadeira, "Furadeira em cima", d[TAG_FURADEIRA])

        seq = int(d[TAG_SEQ])
        texto = ETAPAS.get(seq, "Passo desconhecido")
        if seq == 0 and ligado and not (d[TAG_PRESSAO] and d[TAG_FURADEIRA]):
            texto = "Ligado, mas aguardando condicoes de partida"
        self.lbl_etapa.config(text="Passo {} - {}".format(seq, texto))
        self.barra.coords(self.barra_fill, 0, 0, LARG_BARRA * seq / TOTAL_ETAPAS, 10)

    def _sim_nao(self, lbl, nome, valor):
        lbl.config(text="{}: {}".format(nome, "OK" if valor else "NAO"),
                   fg=COR_OK if valor else COR_ALERTA)

    def _registrar(self, total):
        novo = not os.path.exists(ARQUIVO_LOG)
        with open(ARQUIVO_LOG, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter=";")
            if novo:
                w.writerow(["data_hora", "total_pecas"])
            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), total])

    def _abrir_3d(self):
        if self.url_3d:
            webbrowser.open(self.url_3d)
            self.lbl_msg.config(text="Planta 3D aberta no navegador: " + self.url_3d)

    def _fechar(self):
        self.monitor.rodando = False
        self.destroy()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Monitor do CLP da planta de manufatura")
    p.add_argument("--ip", default=IP_PADRAO, help="IP do CLP (padrao 192.168.0.103)")
    p.add_argument("--simular", action="store_true", help="roda sem CLP, com dados simulados")
    a = p.parse_args()
    App(a.ip, a.simular).mainloop()
