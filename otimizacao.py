"""
otimizacao.py — Resolução dos Cenários 3 e 4 via Programação Linear Inteira Mista (MILP)
para a UC residencial B1 (Neoenergia PE), discretizada em 48 intervalos de 30 min.

Cenários:
  - Cenário 1: Tarifa Convencional sem otimização (Baseline)
  - Cenário 2: Tarifa Branca sem otimização (Baseline)
  - Cenário 3: Tarifa Convencional otimizada via MILP
  - Cenário 4: Tarifa Branca otimizada via MILP

Gera em figuras/:
  - cenario4_otimizado.png e .pdf (300 dpi)
  - cenario3_otimizado.png e .pdf (300 dpi)
  - comparativo_antes_otimizado.png e .pdf (300 dpi)
  - matriz_estados_binarios.csv (tabela legível de S_a^t por horário)
  - tabela_cenarios_3_4.tex (tabela booktabs para o artigo)
"""
import sys
import argparse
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
    import pyomo.environ as pyo
except ImportError:
    sys.exit("Pyomo não encontrado. Instale com: pip install pyomo highspy")

try:
    sys.stdout.reconfigure(encoding="utf-8")
except AttributeError:
    pass

# Diretório de saída
SAIDA = Path(__file__).resolve().parent / "figuras"
SAIDA.mkdir(exist_ok=True)

FONTE = "Fonte: Elaborado pelos autores (2026). Simulação MILP."
DT = 0.5  # 30 minutos em horas
N = 48
INICIO = np.arange(N) * DT

# ---------------------------------------------------------------------------
# Tarifas Neoenergia PE (R$/kWh, sem tributos e sem bandeiras)
# ---------------------------------------------------------------------------
TARIFA_CONV = 0.79886
TARIFA_BRANCA = {
    "Ponta": 1.70321,
    "Intermediário": 1.10047,
    "Fora de ponta": 0.68015,
}

# Postos horários em dia útil:
# Intermediário 1: 16:30 às 17:30
# Ponta:           17:30 às 20:30
# Intermediário 2: 20:30 às 21:30
# Fora de ponta:   demais horários
POSTOS = [
    ("Intermediário", 16.5, 17.5),
    ("Ponta", 17.5, 20.5),
    ("Intermediário", 20.5, 21.5),
]

# ---------------------------------------------------------------------------
# Cargas e Parâmetros da Residência B1 (Tabela 3 e 4 do Artigo)
# ---------------------------------------------------------------------------
# Cargas não controláveis (essenciais)
FIXAS = [
    ("Chuveiro elétrico", 5.5, [(18.0, 18.5)]),
    ("Refrigerador/freezer", 0.15, [(0.0, 24.0)]),
    ("Iluminação", 0.3, [(5.5, 6.5), (17.5, 21.5)]),
    ("Ar-condicionado", 1.0, [(22.0, 4.0)]),
]

# Cargas controláveis (deslocáveis)
# (nome, potência_kW, duracao_horas, janela_padrao)
CONTROLAVEIS_INFO = {
    "Máquina de lavar roupa": {
        "kw": 0.5,
        "duracao": 1.0,
        "janela_baseline": (19.0, 20.0),
        "janela_artigo": (9.0, 10.0),
        "janela_diurna": (8.0, 16.5),
        "janela_livre": (0.0, 24.0),
    },
    "Máquina de lavar louça": {
        "kw": 1.5,
        "duracao": 1.5,
        "janela_baseline": (20.0, 21.5),
        "janela_artigo": (13.0, 14.5),
        "janela_diurna": (12.0, 16.5),
        "janela_livre": (0.0, 24.0),
    },
}

EQUIPAMENTOS_ORDEM = [
    "Chuveiro elétrico",
    "Refrigerador/freezer",
    "Iluminação",
    "Ar-condicionado",
    "Máquina de lavar roupa",
    "Máquina de lavar louça",
]

CORES = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17"]
HACHURAS = ["///", "...", "xx", "\\\\\\", "oo", "--"]
COR_MAP = dict(zip(EQUIPAMENTOS_ORDEM, CORES))
HACHURA_MAP = dict(zip(EQUIPAMENTOS_ORDEM, HACHURAS))

P_DISJ = 10.0  # Limite de potência do disjuntor (kW)


def hhmm(h):
    h = h % 24 if h != 24 else 24
    return f"{int(h):02d}:{int(round((h % 1) * 60)):02d}"


def br(x, casas=2):
    s = f"{x:,.{casas}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def posto_horario(h):
    for nome, ini, fim in POSTOS:
        if ini <= h < fim:
            return nome
    return "Fora de ponta"


POSTO_SERIES = pd.Series([posto_horario(h) for h in INICIO], index=INICIO)


def calcular_demanda_nao_controlavel():
    """Gera o vetor D_nc (kW) para cada intervalo t em 0..47."""
    d_nc = np.zeros(N)
    for _, kw, janelas in FIXAS:
        for ini, fim in janelas:
            for t in range(N):
                h = t * DT
                if (ini < fim and ini <= h < fim) or (ini > fim and (h >= ini or h < fim)):
                    d_nc[t] += kw
    return d_nc


D_NC = calcular_demanda_nao_controlavel()


# ---------------------------------------------------------------------------
# Modelo MILP via Pyomo
# ---------------------------------------------------------------------------
def resolver_milp(modalidade="branca", janelas_permitidas=None, solver_name="appsi_highs"):
    """
    Resolve o modelo MILP para a modalidade tarifária especificada ('branca' ou 'convencional').
    """
    if janelas_permitidas is None:
        # Padrão: janela diurna de conforto
        janelas_permitidas = {
            "Máquina de lavar roupa": CONTROLAVEIS_INFO["Máquina de lavar roupa"]["janela_diurna"],
            "Máquina de lavar louça": CONTROLAVEIS_INFO["Máquina de lavar louça"]["janela_diurna"],
        }

    m = pyo.ConcreteModel()
    m.T = pyo.RangeSet(0, N - 1)
    m.Ac = pyo.Set(initialize=list(CONTROLAVEIS_INFO.keys()))

    # Vetor de tarifa unitária
    c_rt = {}
    for t in m.T:
        h = t * DT
        if modalidade == "convencional":
            c_rt[t] = TARIFA_CONV
        else:
            p = posto_horario(h)
            c_rt[t] = TARIFA_BRANCA[p]

    # Variáveis de decisão
    m.S = pyo.Var(m.Ac, m.T, domain=pyo.Binary)        # Estado (Unit Commitment)
    m.y = pyo.Var(m.Ac, m.T, domain=pyo.Binary)        # Partida (Start-up)
    m.p_grid = pyo.Var(m.T, domain=pyo.NonNegativeReals)  # Potência da rede

    # 1. Balanço de potência (Equação 2)
    def power_balance_rule(model, t):
        return model.p_grid[t] == D_NC[t] + sum(
            CONTROLAVEIS_INFO[a]["kw"] * model.S[a, t] for a in model.Ac
        )
    m.power_balance = pyo.Constraint(m.T, rule=power_balance_rule)

    # 2. Limite do disjuntor (Equação 3)
    def breaker_rule(model, t):
        return model.p_grid[t] <= P_DISJ
    m.breaker_limit = pyo.Constraint(m.T, rule=breaker_rule)

    # 3. Janela de operação permitida (Equação 4)
    def window_rule(model, a, t):
        h = t * DT
        ini, fim = janelas_permitidas[a]
        if not (ini <= h < fim):
            return model.S[a, t] == 0
        return pyo.Constraint.Skip
    m.window_limit = pyo.Constraint(m.Ac, m.T, rule=window_rule)

    # 4. Duração requerida de operação (Equação 5)
    def duration_rule(model, a):
        slots_necessarios = int(round(CONTROLAVEIS_INFO[a]["duracao"] / DT))
        return sum(model.S[a, t] for t in model.T) == slots_necessarios
    m.duration_limit = pyo.Constraint(m.Ac, rule=duration_rule)

    # 5. Continuidade / Número máximo de partidas (L_req = 1) (Equações 6, 7 e 8)
    def startup_init_rule(model, a):
        return model.y[a, 0] >= model.S[a, 0]
    m.startup_init = pyo.Constraint(m.Ac, rule=startup_init_rule)

    def startup_step_rule(model, a, t):
        if t == 0:
            return pyo.Constraint.Skip
        return model.y[a, t] >= model.S[a, t] - model.S[a, t - 1]
    m.startup_step = pyo.Constraint(m.Ac, m.T, rule=startup_step_rule)

    def max_startups_rule(model, a):
        return sum(model.y[a, t] for t in model.T) <= 1
    m.max_startups = pyo.Constraint(m.Ac, rule=max_startups_rule)

    # Função Objetivo (Equação 1)
    def objective_rule(model):
        return sum(c_rt[t] * model.p_grid[t] * DT for t in model.T)
    m.obj = pyo.Objective(rule=objective_rule, sense=pyo.minimize)

    # Resolução com HiGHS
    solver = pyo.SolverFactory(solver_name)
    res = solver.solve(m, tee=False)

    # Extração de resultados
    custo_total = pyo.value(m.obj)
    p_grid_vals = np.array([pyo.value(m.p_grid[t]) for t in range(N)])
    consumo_total = p_grid_vals.sum() * DT

    # Matriz binária S_a^t
    matriz_S = {}
    for a in CONTROLAVEIS_INFO:
        matriz_S[a] = np.array([int(round(pyo.value(m.S[a, t]))) for t in range(N)])

    # Monta DataFrame do perfil completo da residência
    df_perfil = pd.DataFrame(index=INICIO)
    for nome, kw, janelas in FIXAS:
        df_perfil[nome] = [
            kw if any(
                (ini < fim and ini <= h < fim) or (ini > fim and (h >= ini or h < fim))
                for ini, fim in janelas
            ) else 0.0
            for h in INICIO
        ]
    for a in CONTROLAVEIS_INFO:
        df_perfil[a] = matriz_S[a] * CONTROLAVEIS_INFO[a]["kw"]

    df_perfil = df_perfil[EQUIPAMENTOS_ORDEM]

    # Resumo por postos
    kwh_intervalo = df_perfil.sum(axis=1) * DT
    por_posto = kwh_intervalo.groupby(POSTO_SERIES).sum()

    custo_branca = sum(por_posto.get(p, 0.0) * t for p, t in TARIFA_BRANCA.items())
    custo_conv = consumo_total * TARIFA_CONV

    resumo = {
        "modalidade": modalidade,
        "consumo": consumo_total,
        "Fora de ponta": por_posto.get("Fora de ponta", 0.0),
        "Intermediário": por_posto.get("Intermediário", 0.0),
        "Ponta": por_posto.get("Ponta", 0.0),
        "custo_branca": custo_branca,
        "custo_conv": custo_conv,
        "custo_otimizado": custo_total,
        "pico": df_perfil.sum(axis=1).max(),
        "perfil": df_perfil,
        "matriz_S": matriz_S,
    }

    return resumo


# ---------------------------------------------------------------------------
# Perfil Baseline ("Antes")
# ---------------------------------------------------------------------------
def obter_baseline():
    """Gera os perfis dos Cenários 1 (Convencional) e 2 (Branca) sem otimização."""
    df_perfil = pd.DataFrame(index=INICIO)
    for nome, kw, janelas in FIXAS:
        df_perfil[nome] = [
            kw if any(
                (ini < fim and ini <= h < fim) or (ini > fim and (h >= ini or h < fim))
                for ini, fim in janelas
            ) else 0.0
            for h in INICIO
        ]

    for a, info in CONTROLAVEIS_INFO.items():
        ini, fim = info["janela_baseline"]
        df_perfil[a] = [info["kw"] if (ini <= h < fim) else 0.0 for h in INICIO]

    df_perfil = df_perfil[EQUIPAMENTOS_ORDEM]

    kwh_intervalo = df_perfil.sum(axis=1) * DT
    por_posto = kwh_intervalo.groupby(POSTO_SERIES).sum()
    consumo_total = kwh_intervalo.sum()

    custo_branca = sum(por_posto.get(p, 0.0) * t for p, t in TARIFA_BRANCA.items())
    custo_conv = consumo_total * TARIFA_CONV

    matriz_S = {}
    for a, info in CONTROLAVEIS_INFO.items():
        ini, fim = info["janela_baseline"]
        matriz_S[a] = np.array([1 if (ini <= h < fim) else 0 for h in INICIO])

    return {
        "consumo": consumo_total,
        "Fora de ponta": por_posto.get("Fora de ponta", 0.0),
        "Intermediário": por_posto.get("Intermediário", 0.0),
        "Ponta": por_posto.get("Ponta", 0.0),
        "custo_branca": custo_branca,
        "custo_conv": custo_conv,
        "pico": df_perfil.sum(axis=1).max(),
        "perfil": df_perfil,
        "matriz_S": matriz_S,
    }


# ---------------------------------------------------------------------------
# Geração dos Gráficos com Matplotlib
# ---------------------------------------------------------------------------
def configurar_estilo_matplotlib():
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


def plotar_curva_individual(df, resumo_dados, titulo, nome_arquivo, custo_str):
    """Gera um gráfico único com as barras empilhadas e a curva de demanda total."""
    configurar_estilo_matplotlib()
    fig, ax = plt.subplots(figsize=(16 / 2.54, 4.2))
    ymax = 7.0

    # Sombreamento dos postos
    estilo_posto = {"Ponta": "#bdbdbd", "Intermediário": "#e6e6e6"}
    for nome, ini, fim in POSTOS:
        ax.axvspan(ini, fim, color=estilo_posto[nome], lw=0, zorder=0)

    ax.text(19.0, ymax * 0.95, "Ponta", ha="center", va="top", fontsize=8.5)
    for _, ini, fim in POSTOS:
        if fim - ini == 1.0:
            ax.text((ini + fim) / 2, ymax * 0.95, "Int.", ha="center", va="top", fontsize=8)
    ax.text(8.0, ymax * 0.95, "Fora de ponta", ha="center", va="top", fontsize=8.5, color="#444444")

    # Barras empilhadas
    base = np.zeros(N)
    for i, nome in enumerate(EQUIPAMENTOS_ORDEM):
        vals = df[nome].to_numpy()
        ax.bar(
            INICIO,
            vals,
            width=DT,
            bottom=base,
            align="edge",
            color=COR_MAP[nome],
            hatch=HACHURA_MAP[nome],
            edgecolor="white",
            linewidth=0,
            zorder=2,
        )
        base += vals

    # Linha da demanda total
    total_kw = base.copy()
    ax.step(
        np.append(INICIO, 24.0),
        np.append(total_kw, total_kw[-1]),
        where="post",
        color="#1a1a1a",
        lw=1.2,
        zorder=3,
    )

    # Caixa de resumo
    caixa = (
        f"Consumo: {br(resumo_dados['consumo'])} kWh/dia\n"
        f"Custo: R$ {br(custo_str)}/dia\n"
        f"Pico: {br(resumo_dados['pico'])} kW"
    )
    ax.text(
        0.015,
        0.95,
        caixa,
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=8.5,
        linespacing=1.35,
        zorder=5,
        bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#7f7f7f", lw=0.6),
    )

    ax.set_title(titulo, loc="left", fontsize=10, pad=4)
    ax.set_xlim(0, 24)
    ax.set_ylim(0, ymax)
    ax.set_ylabel("Potência (kW)")
    ax.set_xlabel("Horário")
    ax.yaxis.set_major_locator(MultipleLocator(1))
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: br(y, 1)))
    ax.xaxis.set_major_locator(MultipleLocator(2))
    ax.xaxis.set_minor_locator(MultipleLocator(0.5))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: hhmm(x)))
    ax.grid(axis="y", color="#d9d9d9", lw=0.5, zorder=1)
    ax.set_axisbelow(True)

    for lado in ("top", "right"):
        ax.spines[lado].set_visible(False)

    itens = [
        Patch(facecolor=COR_MAP[n], hatch=HACHURA_MAP[n], edgecolor="white", label=n)
        for n in EQUIPAMENTOS_ORDEM
    ]
    itens += [
        Line2D([0], [0], color="#1a1a1a", lw=1.2, label="Demanda total"),
        Patch(facecolor=estilo_posto["Ponta"], label="Posto ponta"),
        Patch(facecolor=estilo_posto["Intermediário"], label="Posto intermediário"),
    ]

    fig.tight_layout()
    fig.subplots_adjust(bottom=0.28)
    fig.legend(
        handles=itens,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.0),
        ncol=3,
        frameon=False,
        handlelength=2.0,
        handleheight=1.1,
        columnspacing=1.2,
    )

    fig.savefig(SAIDA / f"{nome_arquivo}.pdf", bbox_inches="tight")
    fig.savefig(SAIDA / f"{nome_arquivo}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


def plotar_comparacao_dupla(df_antes, r_antes, df_depois, r_depois, nome_arquivo="comparativo_antes_otimizado"):
    """Gera figura estilo antes_depois.py comparando Antes vs Depois Otimizado via MILP."""
    configurar_estilo_matplotlib()
    fig, eixos = plt.subplots(2, 1, figsize=(16 / 2.54, 7.4), sharex=True, sharey=True)
    ymax = 7.0
    estilo_posto = {"Ponta": "#bdbdbd", "Intermediário": "#e6e6e6"}

    paineis = [
        (eixos[0], df_antes, r_antes, "(a) Antes (Baseline — Sem Otimização)", r_antes["custo_branca"]),
        (eixos[1], df_depois, r_depois, "(b) Cenário 4 (Tarifa Branca Otimizada via MILP)", r_depois["custo_otimizado"]),
    ]

    for ax, df, res, tit, custo_val in paineis:
        for nome, ini, fim in POSTOS:
            ax.axvspan(ini, fim, color=estilo_posto[nome], lw=0, zorder=0)
        ax.text(19.0, ymax * 0.96, "Ponta", ha="center", va="top", fontsize=8.5)
        for nome, ini, fim in POSTOS:
            if nome == "Intermediário":
                ax.text((ini + fim) / 2, ymax * 0.96, "Int.", ha="center", va="top", fontsize=8)

        base = np.zeros(N)
        for i, nome in enumerate(EQUIPAMENTOS_ORDEM):
            v = df[nome].to_numpy()
            ax.bar(
                INICIO,
                v,
                width=DT,
                bottom=base,
                align="edge",
                color=COR_MAP[nome],
                hatch=HACHURA_MAP[nome],
                edgecolor="white",
                linewidth=0,
                zorder=2,
            )
            base += v
        ax.step(
            np.append(INICIO, 24.0),
            np.append(base, base[-1]),
            where="post",
            color="#1a1a1a",
            lw=1.2,
            zorder=3,
        )

        ax.set_title(tit, loc="left", fontsize=10, pad=4)
        caixa = (
            f"Consumo: {br(res['consumo'])} kWh/dia\n"
            f"Custo (Tarifa Branca): R$ {br(custo_val)}/dia"
        )
        ax.text(
            0.015,
            0.95,
            caixa,
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=8.5,
            linespacing=1.4,
            zorder=5,
            bbox=dict(boxstyle="round,pad=0.4", fc="white", ec="#7f7f7f", lw=0.6),
        )

        ax.set_xlim(0, 24)
        ax.set_ylim(0, ymax)
        ax.set_ylabel("Potência (kW)")
        ax.yaxis.set_major_locator(MultipleLocator(1))
        ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: br(y, 1)))
        ax.xaxis.set_major_locator(MultipleLocator(2))
        ax.xaxis.set_minor_locator(MultipleLocator(0.5))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _: hhmm(x)))
        ax.grid(axis="y", color="#d9d9d9", lw=0.5, zorder=1)
        ax.set_axisbelow(True)
        for lado in ("top", "right"):
            ax.spines[lado].set_visible(False)

    eixos[1].set_xlabel("Horário")

    itens = [
        Patch(facecolor=COR_MAP[n], hatch=HACHURA_MAP[n], edgecolor="white", label=n)
        for n in EQUIPAMENTOS_ORDEM
    ]
    itens += [
        Line2D([0], [0], color="#1a1a1a", lw=1.2, label="Demanda total"),
        Patch(facecolor=estilo_posto["Ponta"], label="Posto ponta"),
        Patch(facecolor=estilo_posto["Intermediário"], label="Posto intermediário"),
    ]

    fig.tight_layout(h_pad=1.6)
    fig.subplots_adjust(bottom=0.17)
    fig.legend(
        handles=itens,
        loc="lower center",
        bbox_to_anchor=(0.5, 0.0),
        ncol=3,
        frameon=False,
        handlelength=2.2,
        handleheight=1.2,
        columnspacing=1.4,
    )

    fig.savefig(SAIDA / f"{nome_arquivo}.pdf", bbox_inches="tight")
    fig.savefig(SAIDA / f"{nome_arquivo}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)


# ---------------------------------------------------------------------------
# Exportação da Matriz de Estados Binários e Tabela LaTeX
# ---------------------------------------------------------------------------
def exportar_matriz_estados(res_cen3, res_cen4, baseline):
    """Gera CSV com os estados binários de cada aparelho controlável por horário."""
    horarios_str = [f"{hhmm(h)} - {hhmm(h + DT)}" for h in INICIO]

    df_matriz = pd.DataFrame(
        {
            "Intervalo": range(1, N + 1),
            "Horario": [hhmm(h) for h in INICIO],
            "Faixa": horarios_str,
            "Posto_Tarifario": [posto_horario(h) for h in INICIO],
            "Roupa_Baseline": baseline["matriz_S"]["Máquina de lavar roupa"],
            "Louca_Baseline": baseline["matriz_S"]["Máquina de lavar louça"],
            "Roupa_Cenario3_ConvOtim": res_cen3["matriz_S"]["Máquina de lavar roupa"],
            "Louca_Cenario3_ConvOtim": res_cen3["matriz_S"]["Máquina de lavar louça"],
            "Roupa_Cenario4_BrancaOtim": res_cen4["matriz_S"]["Máquina de lavar roupa"],
            "Louca_Cenario4_BrancaOtim": res_cen4["matriz_S"]["Máquina de lavar louça"],
        }
    )

    caminho_csv = SAIDA / "matriz_estados_binarios.csv"
    df_matriz.to_csv(caminho_csv, index=False, sep=";", encoding="utf-8-sig")
    return df_matriz


def exportar_tabela_latex_4_cenarios(c1, c2, c3, c4):
    """Gera arquivo tabela_cenarios_3_4.tex comparando os 4 cenários."""
    eco_3 = c1["custo_conv"] - c3["custo_otimizado"]
    if abs(eco_3) < 1e-6:
        eco_3 = 0.0
    eco_3_pct = (eco_3 / c1["custo_conv"]) * 100 if c1["custo_conv"] > 0 else 0.0

    eco_4 = c2["custo_branca"] - c4["custo_otimizado"]
    if abs(eco_4) < 1e-6:
        eco_4 = 0.0
    eco_4_pct = (eco_4 / c2["custo_branca"]) * 100 if c2["custo_branca"] > 0 else 0.0

    tex = (
        r"""\begin{table}[H]
  \centering
  \caption{Consumo diário por posto tarifário e custo diário nos quatro cenários avaliados.}
  \label{tab:cenarios_otimizacao}
  \small
  \begin{tabular}{@{}lcccccc@{}}
    \toprule
    & \multicolumn{4}{c}{\textbf{Consumo (kWh/dia)}} & \multicolumn{2}{c}{\textbf{Custo (R\$/dia)}} \\
    \cmidrule(lr){2-5} \cmidrule(l){6-7}
    \textbf{Cenário} & \textbf{\shortstack{Fora de\\ponta}} & \textbf{\shortstack{Interme-\\diário}} & \textbf{Ponta} & \textbf{Total} & \textbf{Convencional} & \textbf{Branca} \\
    \midrule
    Cenário 1: Convencional (Baseline) & """ + br(c1['Fora de ponta']) + " & " + br(c1['Intermediário']) + " & " + br(c1['Ponta']) + " & " + br(c1['consumo']) + r" & \textbf{" + br(c1['custo_conv']) + r"} & " + br(c1['custo_branca']) + r""" \\
    Cenário 2: Branca (Baseline)       & """ + br(c2['Fora de ponta']) + " & " + br(c2['Intermediário']) + " & " + br(c2['Ponta']) + " & " + br(c2['consumo']) + " & " + br(c2['custo_conv']) + r" & \textbf{" + br(c2['custo_branca']) + r"""} \\
    Cenário 3: Convencional (MILP)     & """ + br(c3['Fora de ponta']) + " & " + br(c3['Intermediário']) + " & " + br(c3['Ponta']) + " & " + br(c3['consumo']) + r" & \textbf{" + br(c3['custo_otimizado']) + r"} & " + br(c3['custo_branca']) + r""" \\
    Cenário 4: Branca (MILP)           & """ + br(c4['Fora de ponta']) + " & " + br(c4['Intermediário']) + " & " + br(c4['Ponta']) + " & " + br(c4['consumo']) + " & " + br(c4['custo_conv']) + r" & \textbf{" + br(c4['custo_otimizado']) + r"""} \\
    \midrule
    Economia Cenário 3 vs 1 & \multicolumn{4}{c}{---} & """ + br(eco_3) + " (" + br(eco_3_pct, 1) + r"""\%) & --- \\
    Economia Cenário 4 vs 2 & \multicolumn{4}{c}{---} & --- & """ + br(eco_4) + " (" + br(eco_4_pct, 1) + r"""\%) \\
    \bottomrule
  \end{tabular}
  \par\smallskip
  {\footnotesize """ + FONTE + r""" Tarifas líquidas sem tributos e sem bandeiras.\par}
\end{table}
"""
    )
    (SAIDA / "tabela_cenarios_3_4.tex").write_text(tex, encoding="utf-8")


# ---------------------------------------------------------------------------
# Execução Principal
# ---------------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Otimização MILP de Cargas Residenciais (Cenários 3 e 4)")
    parser.add_argument("--janela", choices=["diurna", "artigo", "livre"], default="diurna",
                        help="Tipo de janela para as máquinas (diurna: 08h-16h30; artigo: 09h-10h e 13h-14h30; livre: 00h-24h)")
    args = parser.parse_args()

    print("=" * 70)
    print("GERENCIAMENTO PELO LADO DA DEMANDA - SIMULAÇÃO MILP (CENÁRIOS 3 E 4)")
    print(f"Modo de janela das cargas controláveis: {args.janela.upper()}")
    print("=" * 70)

    # Definir janelas
    if args.janela == "livre":
        janelas = {
            "Máquina de lavar roupa": CONTROLAVEIS_INFO["Máquina de lavar roupa"]["janela_livre"],
            "Máquina de lavar louça": CONTROLAVEIS_INFO["Máquina de lavar louça"]["janela_livre"],
        }
    elif args.janela == "artigo":
        janelas = {
            "Máquina de lavar roupa": CONTROLAVEIS_INFO["Máquina de lavar roupa"]["janela_artigo"],
            "Máquina de lavar louça": CONTROLAVEIS_INFO["Máquina de lavar louça"]["janela_artigo"],
        }
    else:
        janelas = {
            "Máquina de lavar roupa": CONTROLAVEIS_INFO["Máquina de lavar roupa"]["janela_diurna"],
            "Máquina de lavar louça": CONTROLAVEIS_INFO["Máquina de lavar louça"]["janela_diurna"],
        }

    # 1. Baseline
    print("\n[1/4] Extraindo Cenários 1 e 2 (Baseline sem otimização)...")
    baseline = obter_baseline()
    c1 = baseline.copy()  # Cenário 1
    c2 = baseline.copy()  # Cenário 2
    print(f"  Cenário 1 (Convencional Base): Consumo = {br(c1['consumo'])} kWh | Custo = R$ {br(c1['custo_conv'])}")
    print(f"  Cenário 2 (Branca Base):       Consumo = {br(c2['consumo'])} kWh | Custo = R$ {br(c2['custo_branca'])}")

    # 2. Cenário 3: Convencional Otimizada
    print("\n[2/4] Resolvendo Cenário 3: Tarifa Convencional Otimizada via MILP...")
    res_cen3 = resolver_milp(modalidade="convencional", janelas_permitidas=janelas)
    print(f"  Cenário 3: Consumo = {br(res_cen3['consumo'])} kWh | Custo = R$ {br(res_cen3['custo_otimizado'])}")

    # 3. Cenário 4: Branca Otimizada
    print("\n[3/4] Resolvendo Cenário 4: Tarifa Branca Otimizada via MILP...")
    res_cen4 = resolver_milp(modalidade="branca", janelas_permitidas=janelas)
    print(f"  Cenário 4: Consumo = {br(res_cen4['consumo'])} kWh | Custo = R$ {br(res_cen4['custo_otimizado'])}")

    # 4. Horários alocados para cada aparelho
    print("\n" + "-" * 70)
    print("ROTINA DE FUNCIONAMENTO OTIMIZADA DAS CARGAS CONTROLÁVEIS:")
    print("-" * 70)
    for c_nome, c_res in (("Cenário 3 (Convencional MILP)", res_cen3), ("Cenário 4 (Branca MILP)", res_cen4)):
        print(f"\n{c_nome}:")
        for a in CONTROLAVEIS_INFO:
            ativados = [
                f"{hhmm(h)}-{hhmm(h+DT)}"
                for h, val in zip(INICIO, c_res["matriz_S"][a])
                if val == 1
            ]
            print(f"  - {a:<23}: {', '.join(ativados)}")

    # Exportar CSV da matriz binária
    df_matriz = exportar_matriz_estados(res_cen3, res_cen4, baseline)
    print(f"\nMatriz binária exportada para: {SAIDA / 'matriz_estados_binarios.csv'}")

    # Exportar tabela LaTeX
    exportar_tabela_latex_4_cenarios(c1, c2, res_cen3, res_cen4)
    print(f"Tabela LaTeX exportada para:  {SAIDA / 'tabela_cenarios_3_4.tex'}")

    # Gerar gráficos
    print("\n[4/4] Gerando gráficos com identidade visual de alta resolução...")
    plotar_curva_individual(
        res_cen3["perfil"],
        res_cen3,
        "Cenário 3: Tarifa Convencional Otimizada via MILP",
        "cenario3_otimizado",
        res_cen3["custo_otimizado"],
    )
    plotar_curva_individual(
        res_cen4["perfil"],
        res_cen4,
        "Cenário 4: Tarifa Branca Otimizada via MILP",
        "cenario4_otimizado",
        res_cen4["custo_otimizado"],
    )
    plotar_comparacao_dupla(
        baseline["perfil"],
        baseline,
        res_cen4["perfil"],
        res_cen4,
        "comparativo_antes_otimizado",
    )

    print(f"Gráficos salvos com sucesso em: {SAIDA}")
    print("=" * 70)


if __name__ == "__main__":
    main()
