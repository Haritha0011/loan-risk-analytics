"""Charts for the README."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

import warehouse

OUT, FIG = warehouse.ROOT / "outputs", warehouse.ROOT / "docs" / "figures"
BLUE, ORANGE, INK, GREY, GRID, AXIS = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7", "#c2c2c2"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "axes.edgecolor": AXIS, "text.color": INK,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                     "xtick.color": GREY, "ytick.color": GREY, "axes.grid": True, "axes.grid.axis": "y",
                     "grid.color": GRID, "axes.axisbelow": True, "ytick.left": False, "xtick.bottom": False,
                     "axes.titlelocation": "left", "axes.titlesize": 11, "axes.titleweight": "bold"})


def save(fig, name):
    fig.tight_layout()
    fig.savefig(FIG / f"{name}.png", dpi=160)
    plt.close(fig)


def interest():
    a = pd.read_csv(OUT / "monthly_actuals.csv", parse_dates=["month"])
    a = a[(a.series == "Interest income") & (a.month >= "2015-01-01")]
    f = pd.read_csv(OUT / "forecast_2019.csv", parse_dates=["month"])
    f = f[f.series == "Interest income"]
    b = pd.read_csv(OUT / "variance_2018.csv", parse_dates=["month"])
    fig, ax = plt.subplots(figsize=(8, 3.8))
    ax.fill_between(f.month, f.low / 1e6, f.high / 1e6, color=ORANGE, alpha=.18, lw=0)
    ax.plot(a.month, a.actual / 1e6, color=BLUE, lw=2, label="Actual")
    ax.plot(b.month, b.budget / 1e6, color=ORANGE, lw=2, ls=(0, (2, 1.5)), label="Forecast made December 2017")
    ax.plot(f.month, f.forecast / 1e6, color=ORANGE, lw=2, label="2019 forecast, with 80% range")
    ax.set_ylim(0)
    ax.set_title("Interest income per month, $ million")
    ax.legend(frameon=False, loc="lower right", labelcolor=INK)
    save(fig, "interest_forecast")


def risk():
    g = pd.read_csv(OUT / "risk_groups.csv")
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.6))
    for ax, col, title in ((axes[0], "actual_default", "Loans that defaulted, %"),
                           (axes[1], "annual_return", "Net return per year, %")):
        bars = ax.bar(g.risk_group, g[col] * 100, color=BLUE, width=.75)
        ax.bar_label(bars, fmt="%.1f", padding=2, fontsize=8, color=INK)
        ax.axhline(0, color=AXIS, lw=1)
        ax.set_xticks(g.risk_group)
        ax.set_xlabel("Risk group from the model (10 = riskiest tenth)", color=GREY)
        ax.set_title(title)
        ax.margins(y=.12)
    save(fig, "risk_groups")


def bridge():
    s = pd.read_csv(OUT / "rate_volume_mix.csv").set_index("step").annual_interest / 1e6
    labels = ["2017", "More lending", "Safer loan mix", "Higher rates", "2018"]
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    level = 0
    for i, (step, v) in enumerate(s.items()):
        total = step in ("2017", "2018")
        bottom = 0 if total else min(level, level + v)
        ax.bar(i, abs(v), bottom=bottom, width=.6, color=AXIS if total else BLUE if v > 0 else ORANGE)
        level = v if total else level + v
        ax.text(i, bottom + abs(v) + 12, f"{v:,.0f}" if total else f"{v:+,.0f}", ha="center", fontsize=10)
    ax.set_xticks(range(5), labels)
    ax.set_ylim(0, 1200)
    ax.set_title("Yearly interest contracted on new loans, $ million")
    save(fig, "rate_volume_mix")


def returns():
    y = pd.read_csv(OUT / "unit_economics_by_year.csv")
    fig, ax = plt.subplots(figsize=(7.5, 3.6))
    for term, color in ((36, BLUE), (60, ORANGE)):
        d = y[(y.term_months == term) & (y.issue_year >= 2010)]
        ax.plot(d.issue_year, d.annual_return * 100, color=color, lw=2, marker="o", ms=6, label=f"{term}-month loans")
        ax.annotate(f"{d.annual_return.iloc[-1]:.1%}", (d.issue_year.iloc[-1], d.annual_return.iloc[-1] * 100),
                    xytext=(8, -3), textcoords="offset points")
    ax.set_ylim(0, 11)
    ax.set_xlim(2009.8, 2016.7)
    ax.set_xlabel("Year issued (2016 is January to March; 60-month 2014 is January to March)", color=GREY)
    ax.set_title("Net return per year on finished loans, %")
    ax.legend(frameon=False, loc="lower left", labelcolor=INK)
    save(fig, "returns_by_year")


if __name__ == "__main__":
    FIG.mkdir(parents=True, exist_ok=True)
    for draw in (interest, risk, bridge, returns):
        draw()
