#!/usr/bin/env python3
"""Render the charts for docs/SEASONAL.md.

Inputs are the CSVs written by 07_seasonal.py. Outputs are 150 dpi PNGs under
docs/analysis/.
"""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.lines import Line2D

DATA = Path(os.environ.get("PT_DATA", "/private/var/folders/2y/1bsn02s15h10sbtw8y9cfpk00000gn/T/opencode/pt-seasonal-data")) / "out"
OUT = Path(__file__).resolve().parent.parent / "docs" / "analysis"

INK = "#1E2430"
MUTED = "#6E6A63"
GRID = "#DCD6CA"
PAPER = "#FBF9F4"
RED = "#B23A2E"
AMBER = "#D98A2B"
TEAL = "#26707F"
SAND = "#8C8579"

MONTHS = ["2026-03", "2026-04", "2026-05", "2026-06",
          "2026-07", "2026-08", "2026-09", "2026-10"]
MONTH_LABELS = ["Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct"]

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
    ax.set_title(title, loc="left", fontsize=16, fontweight="bold", pad=22)
    ax.text(0.0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.3,
            color=MUTED, va="bottom")
    if ylabel:
        ax.set_ylabel(ylabel)
    if xlabel:
        ax.set_xlabel(xlabel)


def footer(fig, text: str) -> None:
    fig.text(0.01, -0.01, text, fontsize=8.0, color=MUTED)


def read(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA / f"{name}.csv")


def render_monthly() -> None:
    df = read("monthly")
    df = df[df.month.isin(MONTHS)]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 5.3), dpi=150,
                                   gridspec_kw={"width_ratios": [1.35, 1]})

    colors = {"Bus": AMBER, "Tram": TEAL, "All": INK}
    for mode in ("Bus", "Tram"):
        p = df[df["mode"] == mode].set_index("month").reindex(MONTHS)
        ax1.plot(range(8), p.mean_s / 60, color=colors[mode], lw=2.4, marker="o",
                 ms=4.5, label=mode)
        ax2.plot(range(8), p.pct_gt10, color=colors[mode], lw=2.4, marker="o",
                 ms=4.5, label=mode)
        for x in (0, 7):
            if pd.notna(p.mean_s.iloc[x]):
                ax1.annotate(f"{p.mean_s.iloc[x] / 60:.1f}", (x, p.mean_s.iloc[x] / 60),
                             xytext=(0, 8), textcoords="offset points", ha="center",
                             fontsize=8.5, color=colors[mode], fontweight="bold")

    allm = df.groupby("month").apply(
        lambda g: pd.Series({
            "mean_s": (g.mean_s * g.n).sum() / g.n.sum(),
            "pct_gt10": (g.pct_gt10 * g.n).sum() / g.n.sum(),
        }), include_groups=False).reindex(MONTHS)
    ax1.plot(range(8), allm.mean_s / 60, color=INK, lw=1.4, ls=(0, (4, 3)),
             label="All")
    ax2.plot(range(8), allm.pct_gt10, color=INK, lw=1.4, ls=(0, (4, 3)),
             label="All")

    for ax in (ax1, ax2):
        ax.set_xticks(range(8), MONTH_LABELS)
        ax.set_xlim(-0.3, 7.3)
    ax1.set_ylim(-0.45, max(2.0, float(allm.mean_s.max()) / 60 * 1.12))
    ax1.axhline(0, color=MUTED, lw=0.9)
    ax2.set_ylim(bottom=0)
    ax1.legend(frameon=False, loc="upper left", fontsize=9)
    style(ax1, "August is the floor, October the ceiling",
          "Mean final delay by month and mode", "Minutes", "")
    style(ax2, "The severe tail is worst in autumn",
          "Share of rider-facing departures more than 10 minutes late", "%", "")
    footer(fig, "ZTM Gdańsk, eight full weeks, Mar–Oct 2026. Terminal arrivals excluded. "
                "Mode from the current GTFS catalogue; 59.3 % of events matched.")
    fig.tight_layout()
    fig.savefig(OUT / "seasonal_monthly.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_heatmap() -> None:
    df = read("month_hour")
    df = df[df.month.isin(MONTHS)]
    pivot = df.pivot(index="month", columns="local_hour", values="mean_min").reindex(MONTHS)
    cmap = LinearSegmentedColormap.from_list(
        "ztm", ["#F8F4E9", "#F2D7A0", "#E9A24A", "#CC5B33", "#8E211B"]
    )
    fig, ax = plt.subplots(figsize=(11.2, 5.4), dpi=150)
    vmax = float(np.nanpercentile(pivot.values, 99))
    im = ax.imshow(pivot.values, aspect="auto", cmap=cmap, vmin=0, vmax=max(6, vmax))
    ax.set_yticks(range(len(MONTHS)), MONTH_LABELS)
    ax.set_xticks(range(0, 24, 2), [f"{h:02d}" for h in range(0, 24, 2)])
    ax.grid(False)
    ax.set_xlabel("Hour of day (Europe/Warsaw)")
    style(ax, "The afternoon peak survives the summer",
          "Mean final delay by month and hour, minutes. Terminal arrivals excluded.")
    ax.axvline(16, color="white", lw=1.0, ls=(0, (2, 2)))
    cbar = fig.colorbar(im, ax=ax, pad=0.015, fraction=0.025)
    cbar.set_label("minutes", color=MUTED)
    cbar.outline.set_visible(False)
    footer(fig, "Source: ZTM Gdańsk seasonal sample. Rows are calendar months; the 16:00 column is marked.")
    fig.savefig(OUT / "seasonal_heatmap.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_dow() -> None:
    df = read("dow_season")
    df = df[df.season.isin(["Spring", "Summer", "Autumn"])]
    labels = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    colors = {"Spring": TEAL, "Summer": AMBER, "Autumn": RED}
    fig, ax = plt.subplots(figsize=(10.2, 5.3), dpi=150)
    width = 0.26
    for i, season in enumerate(["Spring", "Summer", "Autumn"]):
        p = df[df.season == season].set_index("local_dow").reindex([1, 2, 3, 4, 5, 6, 0])
        ax.bar(np.arange(7) + (i - 1) * width, p.mean_min, width=width,
               color=colors[season], label=season, edgecolor="none")
    ax.set_xticks(range(7), labels)
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, ncol=3, loc="upper left", fontsize=9)
    style(ax, "Summer weekends are a different city",
          "Mean final delay by day of week and season, minutes. Public holidays excluded.",
          "Minutes")
    footer(fig, "Spring = Mar–May, Summer = Jun–Aug, Autumn = Sep–Oct. Full sampled days only.")
    fig.savefig(OUT / "seasonal_dow.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_weather() -> None:
    rain = read("weather_rain_daily")
    temp = read("weather_temp_daily")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.0, 5.0), dpi=150)

    labels = ["Dry" if not w else "Wet" for w in rain.wet]
    vals = rain.mean_s
    ax1.bar(range(len(rain)), vals, color=[SAND, TEAL], width=0.55, edgecolor="none")
    ax1.set_xticks(range(len(rain)), labels)
    ax1.set_ylim(0, max(vals) * 1.35)
    for i, (v, d) in enumerate(zip(vals, rain.days)):
        ax1.text(i, v + max(vals) * 0.035, f"{v:.0f} s\n{d} days", ha="center",
                 fontsize=9, color=INK)
    style(ax1, "Rain does not add delay in this sample",
          "Mean of daily mean delay, dry vs wet days (<1 mm vs 1 mm+)", "Seconds", "")

    labels2 = [str(x) for x in temp.temp_bin]
    vals2 = temp.mean_s
    ax2.bar(range(len(temp)), vals2, color=[TEAL, "#7FA7AD", AMBER, RED],
            width=0.62, edgecolor="none")
    ax2.set_xticks(range(len(temp)), labels2)
    ax2.set_ylim(0, max(vals2) * 1.35)
    for i, (v, d) in enumerate(zip(vals2, temp.days)):
        ax2.text(i, v + max(vals2) * 0.035, f"{v:.0f} s\n{d} days", ha="center",
                 fontsize=9, color=INK)
    style(ax2, "Temperature is close to flat",
          "Mean of daily mean delay by temperature anomaly within the month", "Seconds", "")

    footer(fig, "Weather: Open-Meteo historical daily archive for Gdańsk (54.352 N, 18.646 E), joined by local date. "
                "Only 56 normal sampled days; month and day type are controlled in the text, not in these bars.")
    fig.tight_layout()
    fig.savefig(OUT / "seasonal_weather.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_routes() -> None:
    ch = read("route_change")
    ch = ch.dropna(subset=["change_s"])
    ch = pd.concat([ch.head(7), ch.tail(7)]).drop_duplicates("route").sort_values("change_s")
    focus = read("focus_routes")
    focus = focus[focus.month.isin(MONTHS)]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.4, 5.8), dpi=150,
                                   gridspec_kw={"width_ratios": [1, 1.15]})

    y = np.arange(len(ch))
    for i, row in enumerate(ch.itertuples()):
        color = RED if row.change_s > 0 else TEAL
        ax1.plot([row.summer_s / 60, row.autumn_s / 60], [i, i], color=color, lw=2.4,
                 alpha=0.55, zorder=1)
        ax1.scatter([row.summer_s / 60], [i], color=PAPER, edgecolor=color, s=46,
                    linewidth=1.6, zorder=3)
        ax1.scatter([row.autumn_s / 60], [i], color=color, s=46, zorder=3)
    ax1.set_yticks(y, ch.route)
    ax1.set_xlim(left=0)
    ax1.axvline(0, color=MUTED, lw=0.8)
    style(ax1, "The shift is route-specific",
          "Mean delay, July–August (hollow) to September–October (solid)",
          "Route", "Minutes")
    ax1.legend(handles=[
        Line2D([0], [0], color=RED, lw=2.4, label="Later in autumn"),
        Line2D([0], [0], color=TEAL, lw=2.4, label="Earlier in autumn"),
    ], frameon=False, loc="lower right", fontsize=8.6)

    colors = {"262": RED, "131": TEAL, "N16": AMBER, "114": SAND}
    for route in ("262", "131", "N16", "114"):
        p = focus[focus.route == route].set_index("month").reindex(MONTHS)
        ax2.plot(range(8), p.mean_s / 60, color=colors[route], lw=2.2, marker="o",
                 ms=4, label=route)
    ax2.set_xticks(range(8), MONTH_LABELS)
    ax2.set_xlim(-0.3, 7.3)
    ax2.set_ylim(bottom=0)
    ax2.legend(frameon=False, ncol=4, loc="upper left", fontsize=9)
    style(ax2, "Route 262 is always bad",
          "Mean delay for the four routes named in the brief", "Minutes", "")

    footer(fig, "Routes shown have at least 500 rider-facing departures in both Jul–Aug and Sep–Oct. "
                "Terminal arrivals excluded.")
    fig.tight_layout()
    fig.savefig(OUT / "seasonal_routes.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def render_propagation() -> None:
    df = read("propagation")
    df = df[df.season.isin(["Spring", "Summer", "Autumn"])]
    colors = {"Spring": TEAL, "Summer": AMBER, "Autumn": RED}
    fig, ax = plt.subplots(figsize=(9.8, 5.4), dpi=150)
    for season in ("Spring", "Summer", "Autumn"):
        p = df[df.season == season].sort_values("progress_bin")
        ax.plot(p.progress_bin * 10 + 5, p.mean_min, color=colors[season], lw=2.4,
                marker="o", ms=4, label=season)
    ax.set_xlim(0, 100)
    ax.set_xticks(range(0, 101, 20))
    ax.set_ylim(bottom=0)
    ax.legend(frameon=False, loc="upper left", fontsize=9)
    style(ax, "Delay builds along the trip in every season",
          "Mean final delay by progress through the trip, minutes. Terminal arrivals excluded.",
          "Minutes", "Trip progress (%)")
    footer(fig, "Trips with at least two stops. Progress is stop sequence divided by stops in the trip.")
    fig.savefig(OUT / "seasonal_propagation.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    render_monthly()
    render_heatmap()
    render_dow()
    render_weather()
    render_routes()
    render_propagation()
    print(f"charts -> {OUT}")


if __name__ == "__main__":
    main()
