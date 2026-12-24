"""Gráficos, mapas e tabelas do teste final, a partir de ``data/test.json`` e ``data/test_scores.npz``.

    uv run python report.py    # grava ml/report/*.png e ml/report/results.md

Só mostra o que já foi medido; não treina nem escolhe nada.
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from history import COLUMNS, DATA, ROWS

OUT = Path(__file__).resolve().parent / "report"
BORDERS = Path(__file__).resolve().parents[1] / "api" / "data" / "countries.geojson"
# Escolhidos antes de ver o resultado. Se um deles estiver incompleto, vale o próximo dia válido.
MAP_DAYS = ["2026-10-15", "2026-11-15", "2026-12-15"]
NAMES = {
    "yesterday": "Same as yesterday", "last_7_days": "Last 7 days", "last_30_days": "Last 30 days",
    "logistic": "Logistic regression", "trees": "Decision trees",
}  # fmt: skip
COLORS = {"yesterday": "#b8bec8", "last_7_days": "#8a94a3", "last_30_days": "#4b5563", "logistic": "#5aa9a3", "trees": "#3b4cc0"}


def table(result: dict) -> str:
    lines = [
        "| Method | PR-AUC | Hits in the top 500 | Brier | Calibration error | Predicted / observed | PR-AUC, quiet cells | Top 500, quiet cells |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, label in NAMES.items():
        m = result["models"][name]
        lines.append(
            f"| {label} | {m['pr_auc']:.3f} | {m['top']:.1%} | {m['brier']:.4f} | {m['calibration_error']:.3f} "
            f"| {m['total_ratio']:.2f} | {m['quiet_pr_auc']:.3f} | {m['quiet_top']:.1%} |"
        )
    return "\n".join(lines) + "\n"


def lines_of_borders() -> list[np.ndarray]:
    found = []
    for feature in json.loads(BORDERS.read_text(encoding="utf-8"))["features"]:
        geometry = feature["geometry"]
        polygons = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
        found += [np.array(ring) for polygon in polygons for ring in polygon]
    return found


def maps(scores: dict, dates: list[str]) -> None:
    borders = lines_of_borders()
    chosen = [min(day for day in dates if day >= wanted) for wanted in MAP_DAYS]
    fig, axes = plt.subplots(len(MAP_DAYS), 2, figsize=(15, 3.4 * len(MAP_DAYS)), layout="constrained")
    for (left, right), day in zip(axes, chosen):
        index = dates.index(day)
        for ax, values, title in (
            (left, scores["trees"][index], f"{day}: estimated the day before"),
            (right, scores["truth"][index].astype(float), f"{day}: cells with detections"),
        ):
            grid = np.full(ROWS * COLUMNS, np.nan)
            grid[scores["cells"]] = np.where(values > 0.02, values, np.nan)
            image = ax.imshow(grid.reshape(ROWS, COLUMNS), origin="lower", extent=(-180, 180, -90, 90), cmap="viridis_r", vmin=0, vmax=1, interpolation="nearest")
            for ring in borders:
                ax.plot(ring[:, 0], ring[:, 1], color="#9aa3af", linewidth=0.3)
            ax.set(xlim=(-180, 180), ylim=(-60, 78), xticks=[], yticks=[])
            ax.set_title(title, fontsize=11, loc="left")
    fig.colorbar(image, ax=axes, shrink=0.5, label="Probability of at least one detection (not fire risk)")
    fig.supxlabel("Only cells with a detection during training are studied. Values up to 2% are left blank.", fontsize=10)
    fig.savefig(OUT / "maps.png", dpi=110)
    plt.close(fig)


def expected_curve(rank: np.ndarray, truth: np.ndarray, points: int = 2000) -> tuple[np.ndarray, np.ndarray]:
    """(cobertura, precisão) com os acertos de cada grupo empatado espalhados por igual, como em ``pr_auc``."""
    order = np.argsort(-rank, kind="stable")
    start = np.flatnonzero(np.r_[True, rank[order][1:] != rank[order][:-1]])
    size = np.diff(np.r_[start, len(order)])
    hits = np.cumsum(np.repeat(np.add.reduceat(truth[order], start) / size, size))
    place = np.unique(np.geomspace(1, len(order), points).astype(int)) - 1
    return hits[place] / truth.sum(), hits[place] / (place + 1)


def charts(result: dict, scores: dict) -> None:
    truth = scores["truth"].ravel().astype(np.int64)
    fig, (curve, calibration, weekly) = plt.subplots(1, 3, figsize=(17, 5), layout="constrained")
    for name in ("last_7_days", "last_30_days", "logistic", "trees"):
        found, right = expected_curve(scores[f"{name}_rank"].ravel(), truth)
        curve.plot(found, right, color=COLORS[name], label=NAMES[name], linewidth=2)
    curve.set(xlabel="Share of active cells found", ylabel="Share of selected cells with a detection", title="Precision and recall", xlim=(0, 1), ylim=(0, 1))
    calibration.plot([0, 1], [0, 1], color="#c5ced6", linestyle="--")
    for name in ("last_30_days", "trees"):
        points = np.array(result["models"][name]["calibration"])
        calibration.plot(points[:, 0], points[:, 1], marker="o", color=COLORS[name], label=NAMES[name], linewidth=2)
    calibration.set(xlabel="Estimated probability", ylabel="How often it happened", title="Calibration", xlim=(0, 1), ylim=(0, 1))
    for name in ("last_7_days", "last_30_days", "trees"):
        weekly.plot(result["week_starts"], result["models"][name]["weeks"], marker="o", color=COLORS[name], label=NAMES[name], linewidth=2)
    weekly.set(ylabel="PR-AUC", title="Each week of the test", ylim=(0, 1))
    weekly.tick_params(axis="x", rotation=60)
    for ax in (curve, calibration, weekly):
        ax.grid(alpha=0.25)
        ax.spines[["top", "right"]].set_visible(False)
        ax.legend(frameon=False)
    fig.savefig(OUT / "charts.png", dpi=110)
    plt.close(fig)


def main() -> None:
    result = json.loads((DATA / "test.json").read_text())
    scores = dict(np.load(DATA / "test_scores.npz"))
    OUT.mkdir(exist_ok=True)
    (OUT / "results.md").write_text(table(result))
    charts(result, scores)
    maps(scores, scores["dates"].tolist())


if __name__ == "__main__":
    main()
