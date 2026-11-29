# Gerenciamento pelo Lado da Demanda (DSM) via Programação Linear Inteira Mista (MILP)

Este repositório contém o modelo matemático, os conjuntos de dados regulatórios e os scripts computacionais desenvolvidos para o artigo:

> **"Minimização do Custo da Conta de Energia Elétrica em Unidades Consumidoras Atendidas por Concessionárias de Energia Elétrica: um Modelo de Gerenciamento pelo Lado da Demanda via Programação Linear Inteira Mista"**  
> *Laura de Lima Cavalcante, Lucas Santos do Nascimento, Prof. Dr. Cláudio Tadeu Cristino*  
> Universidade Federal Rural de Pernambuco (UFRPE) — Departamento de Computação

---

## 📌 Visão Geral do Projeto

O objetivo do projeto é modelar e simular um sistema de gerenciamento pelo lado da demanda (*Demand-Side Management* - DSM) para uma unidade consumidora residencial do subgrupo B1 atendida pela concessionária **Neoenergia Pernambuco**.

Inspirado na formulação clássica de *Unit Commitment* (UC) e *Economic Dispatch* (ED) do lado da geração, o problema é formulado como um modelo de **Programação Linear Inteira Mista (MILP)** que orquestra o acionamento de cargas controláveis (eletrodomésticos flexíveis) ao longo de 48 intervalos diários de 30 minutos ($\Delta t = 0{,}5\text{ h}$), minimizando o custo financeiro da fatura de energia sem violar restrições de continuidade e conforto do usuário.

---

## ⚙️ O Modelo de Otimização (MILP)

O problema é formulado em Python utilizando a biblioteca **Pyomo** acoplada ao solver exato de alta performance **HiGHS** (`appsi_highs`):

1. **Horizonte de Planejamento**: 24 horas discretizadas em $N = 48$ períodos de 30 minutos ($t \in \{0, 1, \dots, 47\}$).
2. **Função Objetivo**:
   $$\min B(s) = \sum_{t \in \mathcal{T}} C_{rt}^t(s) \cdot p_{\text{grid}}^t \cdot \Delta t$$
   Onde $C_{rt}^t(s)$ é a tarifa horária vigente na modalidade $s$ e $p_{\text{grid}}^t$ é a potência importada da rede.
3. **Restrições**:
   - **Balanço de Potência**: $p_{\text{grid}}^t = D_{nc}^t + \sum_{a \in \mathcal{A}_c} P_a \cdot S_a^t$
   - **Limite do Disjuntor**: $p_{\text{grid}}^t \le P_{\text{disj}}$ ($10{,}0\text{ kW}$)
   - **Janela de Operação**: $S_a^t = 0, \forall t \notin [t_{\text{ini},a}, t_{\text{fim},a}]$
   - **Duração Requerida**: $\sum_t S_a^t \cdot \Delta t = T_a$
   - **Continuidade / Partida Única ($L_a^{\text{req}} = 1$)**: $y_a^0 \ge S_a^0$, $y_a^t \ge S_a^t - S_a^{t-1}$ e $\sum_t y_a^t \le 1$.

### Cargas Modeladas
- **Cargas Não Deslocáveis (Essenciais)**:
  - Chuveiro elétrico: $5{,}50\text{ kW}$ (18h00 às 18h30)
  - Refrigerador/freezer: $0{,}15\text{ kW}$ (24h contínuo)
  - Iluminação: $0{,}30\text{ kW}$ (05h30–06h30 e 17h30–21h30)
  - Ar-condicionado: $1{,}00\text{ kW}$ (22h00 às 04h00)
- **Cargas Deslocáveis (Controláveis via MILP)**:
  - Máquina de lavar roupa: $0{,}50\text{ kW}$ (duração de 1,0 h)
  - Máquina de lavar louça: $1{,}50\text{ kW}$ (duração de 1,5 h)

---

## 📊 Os Quatro Cenários de Simulação

O modelo avalia o impacto cruzado entre otimização matemática e modalidade tarifária:

- **Cenário 1 — Convencional sem otimização (*Baseline*)**: Cargas mantidas na rotina habitual sob a tarifa monômia Convencional ($0{,}79886\text{ R\$/kWh}$).
- **Cenário 2 — Branca sem otimização (*Baseline*)**: Cargas mantidas na rotina habitual sob os três postos da Tarifa Branca (Fora de ponta: $0{,}68015$, Intermediário: $1{,}10047$, Ponta: $1{,}70321\text{ R\$/kWh}$).
- **Cenário 3 — Convencional com otimização MILP**: Resolução matemática do modelo sob tarifa plana Convencional.
- **Cenário 4 — Branca com otimização MILP**: Resolução matemática do modelo sob Tarifa Branca, deslocando automaticamente as cargas flexíveis para os intervalos mais baratos.

---

## 📈 Resultados Obtidos

| Cenário | Fora de Ponta (kWh) | Intermediário (kWh) | Ponta (kWh) | Consumo Total (kWh/dia) | Custo Diário (R$/dia) | Economia vs. Baseline | Relação vs. Convencional |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Cenário 1 (Conv. Base)** | 9,15 | 2,10 | 5,35 | 16,60 | **R$ 13,26** | — | Referência |
| **Cenário 2 (Branca Base)** | 9,15 | 2,10 | 5,35 | 16,60 | R$ 13,26 | **R$ 17,65** | **+33,1%** |
| **Cenário 3 (Conv. MILP)** | 11,90 | 0,60 | 4,10 | 16,60 | **R$ 13,26** | **R$ 0,00 (0,0%)** | **0,0%** |
| **Cenário 4 (Branca MILP)** | 11,90 | 0,60 | 4,10 | 16,60 | R$ 13,26 | **R$ 15,74** | **R$ 1,91 (10,8%)** | **+18,7%** |

### Principais Conclusões:
1. **Eficácia do MILP na Tarifa Branca**: No Cenário 4, o modelo transferiu $2{,}75\text{ kWh/dia}$ dos horários de ponta e intermediário para fora de ponta, alcançando **$10{,}8\%$ de economia diária** (cerca de R$ 57,30/mês).
2. **Neutralidade na Tarifa Convencional**: Sob tarifa plana (Cenário 3), a economia financeira é de **0,0%**, pois não há diferenciação temporal de preços que remunere o deslocamento de cargas.
3. **Explicação da Baixa Adesão à Tarifa Branca no Brasil**: Mesmo otimizada, a Tarifa Branca permaneceu **18,7% mais cara** que a Convencional ($R\$\ 15{,}74$ vs. $R\$\ 13{,}26$) devido ao chuveiro elétrico ($5{,}5\text{ kW}$), que sozinho responde por $67{,}1\%$ do consumo na ponta. Esse comportamento é respaldado diretamente pelos dados empíricos da ANEEL para a curva de carga residencial (B1), que apresenta pico no início da noite.

---

## 🚀 Como Executar

### 1. Preparar o Ambiente Virtual
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install pyomo highspy matplotlib numpy pandas scipy
```

### 2. Executar a Otimização MILP (Cenários 3 e 4)
```bash
python otimizacao.py
```
*Opções adicionais de janela de conforto:*
- `python otimizacao.py --janela diurna` (Padrão: conforto diurno fora de ponta, 08h–16h30)
- `python otimizacao.py --janela artigo` (Exata rotina ilustrativa: roupa 09h–10h e louça 13h–14h30)
- `python otimizacao.py --janela livre` (Janela irrestrita 24h: 00h–24h)

### 3. Scripts Complementares
- `python rotina.py`: Gera os gráficos ilustrativos da rotina proposta (`cargas_fora_ponta.png`).
- `python antes_depois.py`: Gera a comparação preliminar manual (`antes_depois.png`).

---

## 📁 Estrutura de Arquivos

```text
├── datasets/
│   ├── ctr-curvas-carga-consumidor-tipo.csv         # Curvas típicas de carga B1 (ANEEL 2026)
│   └── tarifas-homologadas-distribuidoras-energia-eletrica.csv # Tarifas Neoenergia PE (ANEEL 2026)
├── figuras/
│   ├── cenario3_otimizado.png / .pdf               # Gráfico isolado do Cenário 3 (Convencional MILP)
│   ├── cenario4_otimizado.png / .pdf               # Gráfico isolado do Cenário 4 (Branca MILP)
│   ├── comparativo_antes_otimizado.png / .pdf      # Comparação dupla: Antes vs. Cenário 4 MILP
│   ├── matriz_estados_binarios.csv                 # Tabela com matriz S_a^t por intervalo de 30 min
│   └── tabela_cenarios_3_4.tex                     # Tabela LaTeX dos 4 cenários pronta para o artigo
├── curva_carga_b1_postos.png                       # Curva normalizada ANEEL B1 vs postos Neoenergia
├── otimizacao.py                                   # Modelo de otimização MILP (Pyomo + HiGHS)
├── antes_depois.py                                 # Script de geração dos comparativos preliminares
├── rotina.py                                       # Script de geração da rotina diária
└── README.md
```

---

## 📚 Referências dos Datasets

1. **`tarifas-homologadas-distribuidoras-energia-eletrica.csv`**:
   - Histórico de tarifas homologadas pela ANEEL para a distribuidora Neoenergia Pernambuco (Resolução Homologatória n.º 3.583/2026).
   - Fonte: [Portal de Dados Abertos da ANEEL](https://dadosabertos.aneel.gov.br/dataset/tarifas-distribuidoras-energia-eletrica/resource/fcf2906c-7c32-4b9b-a637-054e7a5234f4)
2. **`ctr-curvas-carga-consumidor-tipo.csv`**:
   - Curvas de carga do consumidor-tipo residencial (Subgrupo B1) em base horária.
   - Fonte: [Portal de Dados Abertos da ANEEL](https://dadosabertos.aneel.gov.br/dataset/ctr-curva-de-carga/resource/b0418edb-038d-4fde-b624-c318d376a734)
