"""
antes_depois.py — Comparação entre a rotina atual (antes) e a rotina proposta
(depois) de uma UC residencial B1, Neoenergia Pernambuco, dia útil.

Gera em figuras/:
  antes_depois.pdf e .png (300 dpi)
  antes_depois.tex   (ambiente figure para o artigo)
  tabela_custos.tex  (consumo e custo nas tarifas Convencional e Branca)
e imprime a verificação no terminal..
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

FONTE = "Fonte: Elaborado pelos autores (2026). Rotinas ilustrativas."
DT = 0.5  # 30 min, em horas
N = 48
INICIO = np.arange(N) * DT

# ---------------------------------------------------------------------------
# Tarifas (R$/kWh, sem tributos e bandeiras) e postos (dia útil)
# ---------------------------------------------------------------------------
TARIFA_BRANCA = {"Ponta": 1.70321, "Intermediário": 1.10047, "Fora de ponta": 0.68015}
TARIFA_CONV = 0.79886
POSTOS = [("Intermediário", 16.5, 17.5), ("Ponta", 17.5, 20.5), ("Intermediário", 20.5, 21.5)]

# ---------------------------------------------------------------------------
# Rotinas (janelas [início, fim) em horas; fim < início cruza a meia-noite)
# ---------------------------------------------------------------------------
FIXAS = [
    ("Chuveiro elétrico", 5.5, [(18.0, 18.5)]),
    ("Refrigerador/freezer", 0.15, [(0.0, 24.0)]),
    ("Iluminação", 0.3, [(5.5, 6.5), (17.5, 21.5)]),
    ("Ar-condicionado", 1.0, [(22.0, 4.0)]),
]
ANTES = FIXAS + [
    ("Máquina de lavar roupa", 0.5, [(19.0, 20.0)]),
    ("Máquina de lavar louça", 1.5, [(20.0, 21.5)]),
]
DEPOIS = FIXAS + [
    ("Máquina de lavar roupa", 0.5, [(9.0, 10.0)]),
    ("Máquina de lavar louça", 1.5, [(13.0, 14.5)]),
]
EQUIPAMENTOS = [e[0] for e in ANTES]

# Cor e hachura fixas por equipamento (mesmas do rotina.py)
CORES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
HACHURAS = ["///", "...", "xx", "\\\\\\", "oo", "--"]


def ativo(h, janelas):
    for ini, fim in janelas:
        if (ini < fim and ini <= h < fim) or (ini > fim and (h >= ini or h < fim)):
            return True
    return False


def posto(h):
    for nome, ini, fim in POSTOS:
        if ini <= h < fim:
            return nome
    return "Fora de ponta"


def hhmm(h):
    return f"{int(h):02d}:{int(round((h % 1) * 60)):02d}"


def br(x, casas=2):
    s = f"{x:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def perfil(rotina):
    df = pd.DataFrame(index=INICIO)
    for nome, kw, jan in rotina:
        df[nome] = [kw if ativo(h, jan) else 0.0 for h in INICIO]
    return df[EQUIPAMENTOS]


POSTO_T = pd.Series([posto(h) for h in INICIO], index=INICIO)


def resumo(df):
    kwh = df.sum(axis=1) * DT
    por_posto = kwh.groupby(POSTO_T).sum()
    branca = sum(por_posto.get(p, 0.0) * t for p, t in TARIFA_BRANCA.items())
    total = kwh.sum()
    return {
        "consumo": total,
        "Fora de ponta": por_posto.get("Fora de ponta", 0.0),
        "Intermediário": por_posto.get("Intermediário", 0.0),
        "Ponta": por_posto.get("Ponta", 0.0),
        "branca": branca,
        "conv": total * TARIFA_CONV,
        "pico": df.sum(axis=1).max(),
    }


P_ANTES, P_DEPOIS = perfil(ANTES), perfil(DEPOIS)
R_ANTES, R_DEPOIS = resumo(P_ANTES), resumo(P_DEPOIS)

# ---------------------------------------------------------------------------
# Figura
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
    }
)

LARGURA_IN = 16 / 2.54
YMAX = 7.0
COR_POSTO = {"Ponta": "#bdbdbd", "Intermediário": "#e6e6e6"}
COR_TOTAL = "#1a1a1a"

fig, eixos = plt.subplots(2, 1, figsize=(LARGURA_IN, 7.4), sharex=True, sharey=True)

for ax, df, res, titulo in (
    (eixos[0], P_ANTES, R_ANTES, "(a) Antes"),
    (eixos[1], P_DEPOIS, R_DEPOIS, "(b) Depois: rotina proposta"),
):
    for nome, ini, fim in POSTOS:
        ax.axvspan(ini, fim, color=COR_POSTO[nome], lw=0, zorder=0)
    ax.text(19.0, YMAX * 0.96, "Ponta", ha="center", va="top", fontsize=8.5)
    for nome, ini, fim in POSTOS:
        if nome == "Intermediário":
            ax.text((ini + fim) / 2, YMAX * 0.96, "Int.", ha="center", va="top", fontsize=8)

    base = np.zeros(N)
    for i, nome in enumerate(EQUIPAMENTOS):
        v = df[nome].to_numpy()
        ax.bar(INICIO, v, width=DT, bottom=base, align="edge", color=CORES[i],
               hatch=HACHURAS[i], edgecolor="white", linewidth=0, zorder=2)
        base += v
    ax.step(np.append(INICIO, 24.0), np.append(base, base[-1]), where="post",
            color=COR_TOTAL, lw=1.2, zorder=3)

    ax.set_title(titulo, loc="left", fontsize=10, pad=4)
    caixa = (f"Consumo: {br(res['consumo'])} kWh/dia\n"
             f"Custo (Tarifa Branca): R$ {br(res['branca'])}/dia")
    ax.text(0.015, 0.95, caixa, transform=ax.transAxes, ha="left", va="top",
            fontsize=8.5, linespacing=1.4, zorder=5,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#7f7f7f", lw=0.6))

    ax.set_xlim(0, 24)
    ax.set_ylim(0, YMAX)
    ax.set_ylabel("Potência (kW)")
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: br(y, 1)))
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.xaxis.set_minor_locator(MultipleLocator(0.5))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: hhmm(x)))
    ax.tick_params(axis="x", labelbottom=True)
    ax.grid(axis="y", color="#d9d9d9", lw=0.5, zorder=1)
    ax.set_axisbelow(True)
    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)

eixos[1].set_xlabel("Horário")

itens = [Patch(facecolor=CORES[i], hatch=HACHURAS[i], edgecolor="white", label=n)
         for i, n in enumerate(EQUIPAMENTOS)]
itens += [Line2D([0], [0], color=COR_TOTAL, lw=1.2, label="Demanda total"),
          Patch(facecolor=COR_POSTO["Ponta"], label="Posto ponta"),
          Patch(facecolor=COR_POSTO["Intermediário"], label="Posto intermediário")]

fig.tight_layout(h_pad=1.6)
fig.subplots_adjust(bottom=0.17)
fig.legend(handles=itens, loc="lower center", bbox_to_anchor=(0.5, 0.0), ncol=3,
           frameon=False, handlelength=2.2, handleheight=1.2, columnspacing=1.4)

fig.savefig(SAIDA / "antes_depois.pdf", bbox_inches="tight")
fig.savefig(SAIDA / "antes_depois.png", dpi=300, bbox_inches="tight")
plt.close(fig)

# ---------------------------------------------------------------------------
# antes_depois.tex
# ---------------------------------------------------------------------------
(SAIDA / "antes_depois.tex").write_text(
    r"""\begin{figure}[H]
  \centering
  \caption{Curva de demanda da UC residencial B1 em dia útil antes e depois do deslocamento das máquinas de lavar roupa e louça para o posto fora de ponta, com consumo diário e custo na Tarifa Branca.}
  \label{fig:antes_depois}
  \includegraphics[width=\textwidth]{figuras/antes_depois.pdf}
  \par\smallskip
  {\footnotesize """ + FONTE + r"""\par}
\end{figure}
""",
    encoding="utf-8",
)

# ---------------------------------------------------------------------------
# tabela_custos.tex
# ---------------------------------------------------------------------------
eco_b = R_ANTES["branca"] - R_DEPOIS["branca"]
eco_b_pct = 100 * eco_b / R_ANTES["branca"]
eco_c = R_ANTES["conv"] - R_DEPOIS["conv"]


def linha(rotulo, r):
    return (f"    {rotulo} & {br(r['Fora de ponta'])} & {br(r['Intermediário'])} & "
            f"{br(r['Ponta'])} & {br(r['consumo'])} & {br(r['conv'])} & {br(r['branca'])} \\\\")


def dif(chave):
    d = R_DEPOIS[chave] - R_ANTES[chave]
    return ("$-$" if d < -1e-9 else ("+" if d > 1e-9 else "")) + br(abs(d))


tabela = r"""\begin{table}[H]
  \centering
  \caption{Consumo diário por posto tarifário e custo diário nas tarifas Convencional e Branca, antes e depois da rotina proposta.}
  \label{tab:custos_antes_depois}
  \small
  \begin{tabular}{@{}lcccccc@{}}
    \toprule
    & \multicolumn{4}{c}{\textbf{Consumo (kWh/dia)}} & \multicolumn{2}{c}{\textbf{Custo (R\$/dia)}} \\
    \cmidrule(lr){2-5} \cmidrule(l){6-7}
    \textbf{Rotina} & \textbf{\shortstack{Fora de\\ponta}} & \textbf{\shortstack{Interme-\\diário}} & \textbf{Ponta} & \textbf{Total} & \textbf{Convencional} & \textbf{Branca} \\
    \midrule
""" + linha("Antes", R_ANTES) + "\n" + linha("Depois", R_DEPOIS) + r"""
    \midrule
    Diferença & """ + " & ".join(dif(k) for k in ("Fora de ponta", "Intermediário", "Ponta", "consumo", "conv", "branca")) + r""" \\
    Variação (\%) & & & & """ + br(0.0, 1) + " & " + br(0.0, 1) + r" & $-$" + br(eco_b_pct, 1) + r""" \\
    \bottomrule
  \end{tabular}
  \par\smallskip
  {\footnotesize """ + FONTE + r""" Tarifas sem tributos e sem bandeiras tarifárias.\par}
\end{table}
"""
(SAIDA / "tabela_custos.tex").write_text(tabela, encoding="utf-8")

# ---------------------------------------------------------------------------
# Verificação
# ---------------------------------------------------------------------------
print("Verificação (por dia útil)")
print(f"  Consumo antes / depois:      {br(R_ANTES['consumo'])} / {br(R_DEPOIS['consumo'])} kWh")
for r, nome in ((R_ANTES, "Antes"), (R_DEPOIS, "Depois")):
    print(f"  {nome:<7} fora {br(r['Fora de ponta'])} | int. {br(r['Intermediário'])} | "
          f"ponta {br(r['Ponta'])} kWh | pico {br(r['pico'])} kW")
print(f"  Branca: R$ {br(R_ANTES['branca'])} antes; R$ {br(R_DEPOIS['branca'])} depois; "
      f"economia de R$ {br(eco_b)} ({br(eco_b_pct, 1)}%)")
print(f"  Convencional: R$ {br(R_ANTES['conv'])} antes; R$ {br(R_DEPOIS['conv'])} depois")

esperado = [
    (R_ANTES["consumo"], 16.60), (R_DEPOIS["consumo"], 16.60),
    (R_ANTES["branca"], 17.65), (R_DEPOIS["branca"], 15.74),
    (eco_b, 1.91), (eco_b_pct, 10.8),
    (R_ANTES["conv"], 13.26), (R_DEPOIS["conv"], 13.26),
]
ok = all(abs(round(v, 1 if alvo == 10.8 else 2) - alvo) < 1e-9 for v, alvo in esperado)
print("  Conferência com os valores esperados:", "OK" if ok else "DIVERGENTE")
print(f"Arquivos gravados em: {SAIDA}")
