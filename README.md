# Planta Didática — Programação e Monitoramento do CLP

Projeto de automação com uma planta de manufatura de 4 estações (distribuição, elevador, processamento e manipulação), controlada por um CLP **Allen-Bradley CompactLogix 1769-L32E**.

- **Programação do CLP (75%):** movimentação das peças em **Texto Estruturado (ST)**, numa máquina de estados de 42 passos.
- **Monitoramento (25%):** app em **Python** que liga/desliga a planta, conta as peças produzidas e mostra a planta animada em tempo real, com uma versão em **3D (Three.js)**.

![Planta 3D](docs/planta3d.png)

🎥 [Vídeo de um ciclo completo da planta 3D](docs/video_planta3d.mp4)

## Estrutura

```
app/
  monitor_clp.py     app de monitoramento (tkinter + pylogix)
  planta_visual.py   planta animada em vista isométrica, dentro do app
  planta3d.html      gêmeo digital 3D (Three.js embutido, funciona offline)
  requirements.txt
clp/
  automacaoADSJeff_app.L5X   programa do CLP (RSLogix 5000 v19)
docs/
  imagens e vídeo
```

## Como funciona

```
App Python (pylogix) ──EtherNet/IP──► CLP 192.168.0.103
      │
      └── http://localhost:8765 ──► planta3d.html (navegador)
```

O app lê do CLP, a cada 0,5 s, a etapa atual (`Program:MainProgram.sequencia`), o contador e os sensores de partida. Os comandos vão por tags criadas para o app:

| Tag | Tipo | Função |
|---|---|---|
| `HMI_LIGAR` | BOOL | pulso: liga o modo automático, ou continua do passo em que pausou |
| `HMI_DESLIGAR` | BOOL | pulso: pausa na hora (motores param, a pneumática segura a posição) |
| `HMI_LIGADO` | BOOL | modo automático ligado |
| `HMI_PAUSADO` | BOOL | planta pausada pelo app |
| `PECAS_PRODUZIDAS` | DINT | soma 1 a cada peça que chega ao passo 41 |

A animação (2D e 3D) é movida pela variável `sequencia`: cada passo define a posição de cada atuador, e a cena se move suavemente até ela.

## Como rodar

Requisitos: **Python 3.8** (última versão com suporte ao Windows 7) e **pylogix**.

```bash
cd app
pip install -r requirements.txt   # sem internet: copie a pasta pylogix/ do zip para dentro de app/

python monitor_clp.py --simular             # testa sem CLP
python monitor_clp.py --ip 192.168.0.103    # conecta no CLP
```

- O botão **Abrir 3D** abre a planta 3D no navegador, ligada ao CLP ao vivo.
- Aberto direto com dois cliques, o `planta3d.html` roda em modo simulação.
- Cada peça concluída é registrada em `pecas_produzidas.csv`.

## Programa do CLP

No RSLogix 5000, abra `clp/automacaoADSJeff_app.L5X` (**File → Open**, tipo *.L5X*), salve como `.ACD` e faça o **Download** para o CLP (slot 0).

## Planta animada dentro do app

![Planta animada no app](docs/planta_app.png)
