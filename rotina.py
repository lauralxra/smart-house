"""
rotina.py — Rotina ilustrativa de equipamentos (UC residencial B1, Neoenergia PE,
Tarifa Branca, dia útil).

Gera:
  figuras/cargas_fora_ponta.pdf e .png (300 dpi)
  figuras/figura.tex      (ambiente figure para o artigo)
  figuras/tabela_rotina.tex (tabela booktabs)
e imprime no terminal a verificação de energia por posto tarifário..
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MultipleLocator

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

SAIDA = Path(__file__).resolve().parent / "figuras"
SAIDA.mkdir(exist_ok=True)

FONTE = "Fonte: Elaborado pelos autores (2026). Rotina ilustrativa."
DT = 0.5  # passo de 30 min, em horas
N = 48

# ---------------------------------------------------------------------------
# Dados
# ---------------------------------------------------------------------------
# Janelas em horas decimais [início, fim); fim = 24 para meia-noite.
# Janelas que cruzam a meia-noite (ex.: 22:00–04:00) são tratadas em hora_ativa().
EQUIP = pd.DataFrame(
    [
        ("Chuveiro elétrico", 5.5, [(18.0, 18.5)], "Não deslocável"),
        ("Refrigerador/freezer", 0.15, [(0.0, 24.0)], "Não deslocável"),
        ("Iluminação", 0.3, [(5.5, 6.5), (17.5, 21.5)], "Não deslocável"),
        ("Ar-condicionado", 1.0, [(22.0, 4.0)], "Parcialmente deslocável"),
        ("Máquina de lavar roupa", 0.5, [(9.0, 10.0)], "Deslocável"),
        ("Máquina de lavar louça", 1.5, [(13.0, 14.5)], "Deslocável"),
    ],
    columns=["equipamento", "kw", "janelas", "classificacao"],
)

# Postos tarifários (dia útil). O que não está listado é fora de ponta.
POSTOS = [
    ("Intermediário", 16.5, 17.5),
    ("Ponta", 17.5, 20.5),
    ("Intermediário", 20.5, 21.5),
]

# Paleta categórica (ordem fixa) + hachuras para leitura em preto e branco.
CORES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
HACHURAS = ["///", "...", "xx", "\\\\\\", "oo", "--"]


def hora_ativa(h, janelas):
    """True se o início do intervalo h (em horas) está dentro de alguma janela."""
    for ini, fim in janelas:
        if ini < fim:
            if ini <= h < fim:
                return True
        elif h >= ini or h < fim:  # cruza a meia-noite
            return True
    return False


def posto(h):
    for nome, ini, fim in POSTOS:
        if ini <= h < fim:
            return nome
    return "Fora de ponta"


def hhmm(h):
    h = h % 24 if h != 24 else 24
    return f"{int(h):02d}:{int(round((h % 1) * 60)):02d}"


def br(x, casas=2):
    return f"{x:.{casas}f}".replace(".", ",")


# Perfil em 48 intervalos
inicio = np.arange(N) * DT
perfil = pd.DataFrame(index=inicio)
for _, e in EQUIP.iterrows():
    perfil[e.equipamento] = [e.kw if hora_ativa(h, e.janelas) else 0.0 for h in inicio]
perfil["posto"] = [posto(h) for h in inicio]

energia = perfil.drop(columns="posto").mul(DT)  # kWh por intervalo
por_posto = energia.groupby(perfil["posto"]).sum()  # posto x equipamento

# ---------------------------------------------------------------------------
# Gráfico
# ---------------------------------------------------------------------------
plt.rcParams.update(
    {
        "font.family": "serif",
        "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
        "mathtext.fontset": "stix",
        "font.size": 10,
        "axes.labelsize": 10,
        "xtick.labelsize": 9,
        "ytick.labelsize": 9,
        "legend.fontsize": 8.5,
        "hatch.linewidth": 0.6,
        "axes.formatter.use_locale": False,
    }
)

fig, ax = plt.subplots(figsize=(6.3, 3.9))
YMAX = 7.0

# Sombreamento dos postos
estilo_posto = {"Ponta": "#bdbdbd", "Intermediário": "#e6e6e6"}
for nome, ini, fim in POSTOS:
    ax.axvspan(ini, fim, color=estilo_posto[nome], zorder=0, lw=0)
ax.text(19.0, YMAX * 0.955, "Ponta", ha="center", va="top", fontsize=8.5)
for _, ini, fim in POSTOS:
    if fim - ini == 1.0:
        ax.text((ini + fim) / 2, YMAX * 0.955, "Int.", ha="center", va="top", fontsize=8)
ax.text(8.0, YMAX * 0.955, "Fora de ponta", ha="center", va="top", fontsize=8.5,
        color="#444444")

# Barras empilhadas
base = np.zeros(N)
for i, nome in enumerate(EQUIP.equipamento):
    vals = perfil[nome].to_numpy()
    ax.bar(inicio, vals, width=DT, bottom=base, align="edge",
           color=CORES[i], hatch=HACHURAS[i], edgecolor="white", linewidth=0,
           zorder=2)
    base += vals

# Demanda total do conjunto (contorno das barras empilhadas)
total_kw = base.copy()
ax.step(np.append(inicio, 24.0), np.append(total_kw, total_kw[-1]), where="post",
        color="#1a1a1a", lw=1.3, zorder=3)

# Pico de demanda (valor e horário)
i_pico = int(np.argmax(total_kw))
h_pico, kw_pico = inicio[i_pico], total_kw[i_pico]
ax.annotate(
    f"Pico de demanda: {br(kw_pico)} kW\n({hhmm(h_pico)}–{hhmm(h_pico + DT)})",
    xy=(h_pico, kw_pico), xytext=(h_pico - 3.0, kw_pico - 1.2),
    ha="right", va="center", fontsize=8.5,
    arrowprops=dict(arrowstyle="-|>", color="#1a1a1a", lw=0.8,
                    connectionstyle="arc3,rad=-0.2"),
    zorder=4,
)

ax.set_xlim(0, 24)
ax.set_ylim(0, YMAX)
ax.xaxis.set_major_locator(MultipleLocator(2))
ax.xaxis.set_minor_locator(MultipleLocator(0.5))
ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: hhmm(x)))
ax.yaxis.set_major_locator(MultipleLocator(1))
ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: br(y, 1)))
ax.set_xlabel("Horário")
ax.set_ylabel("Potência (kW)")
ax.grid(axis="y", color="#d9d9d9", lw=0.5, zorder=1)
ax.set_axisbelow(True)
for lado in ("top", "right"):
    ax.spines[lado].set_visible(False)
plt.setp(ax.get_xticklabels(), rotation=0)

# Legenda abaixo do eixo (equipamentos + postos)
itens = [Patch(facecolor=CORES[i], hatch=HACHURAS[i], edgecolor="white", label=n)
         for i, n in enumerate(EQUIP.equipamento)]
itens += [Line2D([0], [0], color="#1a1a1a", lw=1.3, label="Demanda total"),
          Patch(facecolor=estilo_posto["Ponta"], label="Posto ponta"),
          Patch(facecolor=estilo_posto["Intermediário"], label="Posto intermediário")]
ax.legend(handles=itens, loc="upper center", bbox_to_anchor=(0.5, -0.17),
          ncol=3, frameon=False, handlelength=2.2, handleheight=1.2,
          columnspacing=1.4)

fig.tight_layout()
fig.savefig(SAIDA / "cargas_fora_ponta.pdf", bbox_inches="tight")
fig.savefig(SAIDA / "cargas_fora_ponta.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------------------
# figura.tex
# ---------------------------------------------------------------------------
(SAIDA / "figura.tex").write_text(
    r"""\begin{figure}[H]
  \centering
  \caption{Curva de demanda total da UC residencial B1 em dia útil, com a contribuição de cada equipamento e os postos tarifários da Tarifa Branca da Neoenergia Pernambuco.}
  \label{fig:rotina_cargas}
  \includegraphics[width=\textwidth]{figuras/cargas_fora_ponta.pdf}
  \par\smallskip
  {\footnotesize """ + FONTE + r"""\par}
\end{figure}
""",
    encoding="utf-8",
)

# ---------------------------------------------------------------------------
# tabela_rotina.tex
# ---------------------------------------------------------------------------
def horario_tex(janelas):
    partes = [f"{hhmm(a)}--{hhmm(b)}" for a, b in janelas]
    return " e ".join(partes)


linhas = []
for _, e in EQUIP.iterrows():
    e_tot = energia[e.equipamento].sum()
    e_fp = por_posto.loc["Fora de ponta", e.equipamento]
    linhas.append(
        f"    {e.equipamento} & {e.classificacao} & {br(e.kw, 2)} & "
        f"{horario_tex(e.janelas)} & {br(e_tot)} & {br(e_fp)} \\\\"
    )
total = energia.to_numpy().sum()
total_fp = por_posto.loc["Fora de ponta"].sum()

tabela = r"""\begin{table}[H]
  \centering
  \caption{Rotina proposta de funcionamento dos equipamentos da UC residencial B1 em dia útil e energia diária por equipamento.}
  \label{tab:rotina_equipamentos}
  \small
  \begin{tabular}{@{}>{\raggedright\arraybackslash}p{2.9cm}>{\raggedright\arraybackslash}p{2.4cm}c>{\raggedright\arraybackslash}p{2.6cm}cc@{}}
    \toprule
    \textbf{Equipamento} & \textbf{Classificação} & \textbf{Potência (kW)} & \textbf{Horário de funcionamento} & \textbf{Energia (kWh/dia)} & \textbf{Energia fora de ponta (kWh/dia)} \\
    \midrule
""" + "\n".join(linhas) + r"""
    \midrule
    \textbf{Total} & & & & \textbf{""" + br(total) + r"""} & \textbf{""" + br(total_fp) + r"""} \\
    \bottomrule
  \end{tabular}
  \par\smallskip
  {\footnotesize """ + FONTE + r"""\par}
\end{table}
"""
# Cabeçalhos numéricos longos quebram em duas linhas
tabela = tabela.replace(
    r"\textbf{Potência (kW)}", r"\textbf{\shortstack{Potência\\(kW)}}"
).replace(
    r"\textbf{Energia (kWh/dia)}", r"\textbf{\shortstack{Energia\\(kWh/dia)}}"
).replace(
    r"\textbf{Energia fora de ponta (kWh/dia)}",
    r"\textbf{\shortstack{Energia fora\\de ponta\\(kWh/dia)}}",
)
(SAIDA / "tabela_rotina.tex").write_text(tabela, encoding="utf-8")

# ---------------------------------------------------------------------------
# Verificação
# ---------------------------------------------------------------------------
tot_posto = por_posto.sum(axis=1)
print("Verificação da rotina (kWh/dia)")
print(f"  Total:          {br(total)}")
for nome in ("Fora de ponta", "Intermediário", "Ponta"):
    print(f"  {nome + ':':<16}{br(tot_posto.get(nome, 0.0))}")
print(f"  Participação fora de ponta: {br(100 * total_fp / total, 1)} %")
esperado = {"Total": 16.60, "Fora de ponta": 11.90, "Intermediário": 0.60, "Ponta": 4.10}
obtido = {"Total": total, **tot_posto.to_dict()}
ok = all(abs(obtido[k] - v) < 1e-9 for k, v in esperado.items())
print("  Conferência com os valores esperados:", "OK" if ok else "DIVERGENTE")
print(f"Arquivos gravados em: {SAIDA}")
