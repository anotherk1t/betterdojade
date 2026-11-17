#!/usr/bin/env python3
"""Render the charts referenced by docs/INSIGHTS.md.

Inputs are the CSVs written by 04_findings.py. Outputs are 150 dpi PNGs under
docs/analysis/.
"""

from __future__ import annotations

from pathlib import Path
import os

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

DATA = Path(os.environ.get("PT_DATA", "/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-data")) / "out"
OUT = Path(__file__).resolve().parent.parent / "docs" / "analysis"

INK = "#1E2430"
MUTED = "#6E6A63"
GRID = "#DCD6CA"
PAPER = "#FBF9F4"
RED = "#B23A2E"
AMBER = "#D98A2B"
TEAL = "#26707F"
SAND = "#8C8579"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "axes.edgecolor": INK,
    "axes.labelcolor": INK,
    "axes.titlecolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "text.color": INK,
    "figure.facecolor": PAPER,
    "axes.facecolor": PAPER,
    "savefig.facecolor": PAPER,
    "axes.grid": True,
    "grid.color": GRID,
    "grid.linewidth": 0.6,
    "axes.spines.top": False,
    "axes.spines.right": False,
})


def style(ax, title: str, subtitle: str, ylabel: str = "", xlabel: str = "") -> None:
    ax.set_title(title, loc="left", fontsize=17, fontweight="bold", pad=24)
    ax.text(0.0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5,
            color=MUTED, va="bottom")
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)


def footer(fig, text: str) -> None:
    fig.text(0.01, -0.01, text, fontsize=8.2, color=MUTED)


def render_heatmap() -> None:
    df = pd.read_csv(DATA / "heatmap.csv")
    pivot = df.pivot(index="local_dow", columns="local_hour", values="mean_min").reindex([1, 2, 3, 4, 5, 6, 0])
    labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    cmap = LinearSegmentedColormap.from_list(
        "ztm", ["#F8F4E9", "#F2D7A0", "#E9A24A", "#CC5B33", "#8E211B"]
    )
    fig, ax = plt.subplots(figsize=(10.8, 5.4), dpi=150)
    im = ax.imshow(pivot.values, aspect="auto", cmap=cmap, vmin=0, vmax=8)
    ax.set_yticks(range(7), labels)
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
    ax.grid(False)
    ax.set_xlabel("Hour of day (Europe/Warsaw)")
    style(ax, "Thursday 4 p.m. is the week's worst hour",
          "Mean final delay, minutes. Terminal arrivals excluded. 18 Oct – 1 Nov 2026.")
    ax.add_patch(Rectangle((15.5, 2.5), 1, 1, fill=False, edgecolor="white", linewidth=2.2))
    ax.annotate("Thu 16:00\n7.6 min", xy=(16, 3.2), xytext=(18.6, 4.9),
                color=INK, fontsize=10, fontweight="bold",
                arrowprops=dict(arrowstyle="-", color=INK, lw=1.1))
    cbar = fig.colorbar(im, ax=ax, pad=0.015, fraction=0.025)
    cbar.set_label("minutes", color=MUTED)
    cbar.outline.set_visible(False)
    footer(fig, "Source: ZTM Gdańsk departure feed, 101.4 M observations collapsed to 3.36 M rider-facing departures.")
    fig.savefig(OUT / "hour_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_routes() -> None:
    df = pd.read_csv(DATA / "routes.csv")
    df = df[df.n >= 1000].copy()
    df["mean_min"] = df.mean_s / 60
    df["p90_min"] = df.p90_s / 60
    colors = df.route_type.map({900: TEAL, 700: AMBER}).fillna(SAND)

    fig, ax = plt.subplots(figsize=(10.2, 6.2), dpi=150)
    ax.scatter(df.mean_min, df.p90_min, c=colors, s=24, alpha=0.78, edgecolors="none")
    ax.axvline(101.2 / 60, color=MUTED, lw=1.0, ls=(0, (4, 3)))
    ax.text(101.2 / 60 + 0.08, 22.6, "network mean 1.7 min", color=MUTED, fontsize=8.5)
    ax.set_xlim(-0.8, 7.6)
    ax.set_ylim(0, 24)

    marks = {
        "262": (6.78, 21.58, "262  (181/181)", (-1.8, 1.0)),
        "110": (4.40, 13.97, "110", (-0.5, 1.1)),
        "M32": (3.15, 8.72, "M32", (-0.3, 1.0)),
        "N16": (1.27, 3.70, "N16", (0.55, 1.15)),
        "131": (0.25, 0.67, "131", (0.65, 1.35)),
        "T8": (1.70, 4.33, "T8", (0.55, -1.15)),
    }
    for route, (x, y, label, offset) in marks.items():
        ax.scatter([x], [y], s=70, facecolors="none", edgecolors=INK, linewidths=1.1, zorder=5)
        ax.annotate(label, (x, y), xytext=(x + offset[0], y + offset[1]),
                    fontsize=9.2, fontweight="bold", color=INK,
                    arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))

    from matplotlib.lines import Line2D
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=TEAL, markeredgecolor="none", markersize=7, label="Tram"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=AMBER, markeredgecolor="none", markersize=7, label="Bus"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=SAND, markeredgecolor="none", markersize=7, label="Not in current GTFS"),
    ]
    ax.legend(handles=handles, frameon=False, loc="upper left", fontsize=9)
    style(ax, "Buses carry the delay; trams mostly don't",
          "Each dot is a route with at least 1,000 departures. x = mean delay, y = 90th percentile.",
          "90th percentile delay (minutes)", "Mean delay (minutes)")
    ax.text(0.985, 0.04, "Trams: −3 s mean · Buses: +2.5 min mean\n131 ranks 17/181 · N16 ranks 77/181",
            transform=ax.transAxes, ha="right", fontsize=9.5, color=MUTED,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#F3EEE2", edgecolor="none"))
    footer(fig, "Source: ZTM Gdańsk, 18 Oct – 1 Nov 2026. Mode from the current GTFS catalog; 59 % of departures matched.")
    fig.savefig(OUT / "route_scatter.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_lead_drift() -> None:
    df = pd.read_csv(DATA / "lead_drift.csv")
    df = df[df.lead_bucket <= 28]
    fig, ax = plt.subplots(figsize=(9.4, 5.6), dpi=150)
    ax.plot(df.lead_bucket, df.mae_s, color=INK, lw=2.4, marker="o", ms=3, label="Mean absolute revision")
    ax.plot(df.lead_bucket, df.bias_s, color=RED, lw=2.0, ls="--", label="Signed revision (optimism)")
    ax.fill_between(df.lead_bucket, 0, df.bias_s, color=RED, alpha=0.07)
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_xlim(0, 28)
    ax.set_ylim(0, 155)
    ax.set_xticks(range(0, 29, 5))
    ax.annotate("10 min out\n±82 s", xy=(10, 81.7), xytext=(11.2, 35),
                fontsize=9.2, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))
    ax.annotate("28 min out\n±139 s", xy=(28, 138.7), xytext=(22.0, 145),
                fontsize=9.2, color=INK,
                arrowprops=dict(arrowstyle="-", color=INK, lw=0.8))
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    style(ax, "The earlier the estimate, the more it moves",
          "How much ZTM's own delay estimate changes before departure. Every snapshot in the 14-day window.",
          "Seconds", "Minutes before scheduled departure")
    footer(fig, "Positive revision means the final estimate was later than the earlier one. 3.36 M departures.")
    fig.savefig(OUT / "lead_time_drift.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_worst_day() -> None:
    df = pd.read_csv(DATA / "worst_day.csv")
    fig, ax = plt.subplots(figsize=(10.2, 5.6), dpi=150)
    ax.plot(df.local_hour, df.baseline_min, color=MUTED, lw=2.0, label="All other days")
    ax.plot(df.local_hour, df.oct29_min, color=RED, lw=2.6, label="Thu 29 Oct 2026")
    ax.fill_between(df.local_hour, df.baseline_min, df.oct29_min, color=RED, alpha=0.08)
    ax.axvspan(14.9, 19.1, color=AMBER, alpha=0.06)
    ax.axvline(14.97, color=RED, lw=1.1, ls=(0, (3, 2)))
    ax.text(15.2, 8.45, "14:58  tram 5 breakdown", color=RED, fontsize=9)
    ax.set_xlim(0, 23)
    ax.set_ylim(0, 9)
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    style(ax, "One tram breakdown, four hours of delay",
          "Mean final delay by hour, 29 Oct vs every other day in the window.",
          "Minutes", "Hour of day")
    ax.text(0.985, 0.78, "15:00–19:00\n5.6 min vs 2.9 min",
            transform=ax.transAxes, ha="right", va="top", fontsize=9.5, color=INK,
            bbox=dict(boxstyle="round,pad=0.45", facecolor="#F3EEE2", edgecolor="none"))
    footer(fig, "Source: ZTM Gdańsk. The 14:58 alert named a tram 5 breakdown; the afternoon peak followed.")
    fig.savefig(OUT / "worst_day.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_phantom() -> None:
    df = pd.read_csv(DATA / "phantom_routes.csv").head(8).sort_values("phantom_pct")
    fig, ax = plt.subplots(figsize=(9.6, 5.2), dpi=150)
    colors = [RED if r == "114" else "#C9C2B5" for r in df.route]
    ax.barh(df.route, df.phantom_pct, color=colors, height=0.66)
    ax.axvline(0.183, color=INK, lw=1.0, ls=(0, (4, 3)))
    ax.text(1.0, 7.55, "network 0.18 %", fontsize=8.5, color=INK)
    for route, value in zip(df.route, df.phantom_pct):
        ax.text(value + 0.18, route, f"{value:.1f} %", va="center", fontsize=9.2,
                color=RED if route == "114" else MUTED,
                fontweight="bold" if route == "114" else "normal")
    ax.set_xlim(0, 16)
    ax.set_xlabel("Share of departures stuck at a 0–3 min ETA for 10+ minutes (%)")
    style(ax, "Route 114's buses are always two minutes away",
          "Phantom ETA rate by route. 6,491 departures network-wide; 928 of them on route 114.")
    ax.text(0.985, 0.18, "All 928 route-114 phantoms are at\nstops outside the Gdańsk GTFS.",
            transform=ax.transAxes, ha="right", fontsize=9.2, color=MUTED,
            bbox=dict(boxstyle="round,pad=0.45", facecolor="#F3EEE2", edgecolor="none"))
    footer(fig, "Source: ZTM Gdańsk departure feed, 18 Oct – 1 Nov 2026. Route 114 heads to Chylonia Dw. PKP.")
    fig.savefig(OUT / "phantom_eta.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_propagation() -> None:
    df = pd.read_csv(DATA / "propagation.csv")
    x = df.progress_bin * 10 + 5
    fig, ax = plt.subplots(figsize=(9.4, 5.4), dpi=150)
    ax.plot(x, df.all_mean_s / 60, color=INK, lw=2.4, marker="o", ms=4, label="All routes")
    ax.plot(x, df.r262_mean_s / 60, color=RED, lw=2.4, marker="o", ms=4, label="Route 262")
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 10.5)
    ax.set_xticks(range(0, 101, 20))
    ax.annotate("3.1 min", xy=(5, 187.1 / 60), xytext=(8, 4.3), fontsize=9, color=RED,
                arrowprops=dict(arrowstyle="-", color=RED, lw=0.8))
    ax.annotate("9.5 min", xy=(95, 569.9 / 60), xytext=(72, 10.0), fontsize=9, color=RED,
                arrowprops=dict(arrowstyle="-", color=RED, lw=0.8))
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    style(ax, "Delay builds along the route, not just at one stop",
          "Mean final delay by progress through the trip. Terminal arrivals excluded.",
          "Minutes", "Trip progress (%)")
    footer(fig, "Source: ZTM Gdańsk, 18 Oct – 1 Nov 2026. 3.36 M rider-facing departures.")
    fig.savefig(OUT / "delay_propagation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    render_heatmap()
    render_routes()
    render_lead_drift()
    render_worst_day()
    render_phantom()
    render_propagation()
    print(f"charts -> {OUT}")


if __name__ == "__main__":
    main()
