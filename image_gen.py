"""
LiIon Daily Bot - Image Generation
Pollinations.ai (AI illustration) + Matplotlib (technical diagrams)
"""
import os
import hashlib
import requests
import textwrap
from pathlib import Path
from urllib.parse import quote

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

from config import IMAGES_DIR

Path(IMAGES_DIR).mkdir(exist_ok=True)


def _cached_path(key: str, ext: str = "png") -> str:
    h = hashlib.md5(key.encode()).hexdigest()[:12]
    return os.path.join(IMAGES_DIR, f"{h}.{ext}")


# ─── AI Illustration via Pollinations.ai ──────────────────────────────────────

def generate_illustration(topic_title: str, description: str = "") -> str | None:
    """
    Generate an engineering-style illustration via Pollinations.ai (free, no key).
    Returns local file path or None on failure.
    """
    out_path = _cached_path(f"illus_{topic_title}")
    if os.path.exists(out_path):
        return out_path

    prompt = (
        f"Technical engineering cross-section diagram, scientific illustration style, "
        f"white background, labeled schematic, professional engineering drawing, "
        f"topic: {topic_title}. "
        f"{description} "
        f"Include axis labels, annotations, arrows. No people. Blueprint style."
    )
    encoded = quote(prompt)
    url = f"https://image.pollinations.ai/prompt/{encoded}?width=800&height=600&nologo=true"

    try:
        resp = requests.get(url, timeout=30)
        if resp.status_code == 200 and len(resp.content) > 5000:
            with open(out_path, "wb") as f:
                f.write(resp.content)
            return out_path
    except Exception:
        pass
    return None


# ─── Equation Image via Matplotlib ────────────────────────────────────────────

def render_equations(equations: list[dict]) -> str:
    """
    Render a list of equations as a clean PNG image.
    equations: [{"label": "Butler-Volmer", "latex": r"i = i_0 \left(...\right)"}]
    Returns file path.
    """
    key = str(sorted(str(e) for e in equations))
    out_path = _cached_path(f"eq_{key}")
    if os.path.exists(out_path):
        return out_path

    n = len(equations)
    fig_h = max(2.5, n * 1.4 + 1.0)
    fig, ax = plt.subplots(figsize=(10, fig_h))
    ax.axis("off")
    fig.patch.set_facecolor("#0d1117")
    ax.set_facecolor("#0d1117")

    y = 0.95
    step = 1.0 / (n + 1)

    for eq in equations:
        label = eq.get("label", "")
        latex = eq.get("latex", "")
        # Label
        ax.text(0.02, y, f"▸ {label}:", transform=ax.transAxes,
                fontsize=10, color="#58a6ff",
                fontweight="bold", va="top")
        y -= step * 0.4
        # Equation
        try:
            ax.text(0.5, y, f"${latex}$", transform=ax.transAxes,
                    fontsize=13, color="#e6edf3",
                    ha="center", va="top",
                    fontfamily="monospace")
        except Exception:
            ax.text(0.5, y, latex, transform=ax.transAxes,
                    fontsize=11, color="#e6edf3",
                    ha="center", va="top")
        y -= step * 0.8

    plt.tight_layout()
    plt.savefig(out_path, dpi=120, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_path


# ─── Technical Diagram Generator ──────────────────────────────────────────────

def generate_voltage_profile(topic_slug: str) -> str | None:
    """Generate a voltage profile / dQ/dV chart for electrochemistry topics."""
    out_path = _cached_path(f"vprof_{topic_slug}")
    if os.path.exists(out_path):
        return out_path

    fig, axes = plt.subplots(1, 2, figsize=(12, 5))
    fig.patch.set_facecolor("#0d1117")

    # --- Voltage Profile ---
    ax1 = axes[0]
    ax1.set_facecolor("#161b22")
    soc = np.linspace(0, 1, 500)

    # NMC
    v_nmc = 3.0 + 1.3 * soc - 0.6 * soc**2 + np.random.normal(0, 0.003, 500)
    # LFP (flat plateau)
    v_lfp = np.where(soc < 0.1, 3.0 + soc * 4,
             np.where(soc > 0.9, 3.45 - (soc - 0.9) * 10,
                      3.42 + np.random.normal(0, 0.002, 500)))
    ax1.plot(soc * 100, v_nmc, color="#58a6ff", lw=2.0, label="NMC811")
    ax1.plot(soc * 100, v_lfp, color="#3fb950", lw=2.0, label="LFP")
    ax1.set_xlabel("State of Charge (%)", color="#e6edf3")
    ax1.set_ylabel("Voltage vs Li/Li⁺ (V)", color="#e6edf3")
    ax1.set_title("Charge-Discharge Voltage Profile", color="#e6edf3", fontsize=11)
    ax1.tick_params(colors="#8b949e")
    ax1.spines[:].set_color("#30363d")
    ax1.legend(facecolor="#161b22", labelcolor="#e6edf3", framealpha=0.9)
    ax1.set_xlim(0, 100)
    ax1.set_ylim(2.8, 4.4)
    ax1.axhline(4.2, color="#f85149", lw=0.8, ls="--", alpha=0.6, label="4.2V cutoff")
    ax1.grid(True, color="#30363d", alpha=0.5)

    # --- dQ/dV Plot ---
    ax2 = axes[1]
    ax2.set_facecolor("#161b22")
    dqdv = np.gradient(soc, v_nmc)
    ax2.plot(v_nmc, np.abs(dqdv), color="#d2a8ff", lw=1.8, label="NMC811 dQ/dV")
    ax2.set_xlabel("Voltage vs Li/Li⁺ (V)", color="#e6edf3")
    ax2.set_ylabel("|dQ/dV| (a.u.)", color="#e6edf3")
    ax2.set_title("Differential Capacity (dQ/dV)", color="#e6edf3", fontsize=11)
    ax2.tick_params(colors="#8b949e")
    ax2.spines[:].set_color("#30363d")
    ax2.legend(facecolor="#161b22", labelcolor="#e6edf3")
    ax2.set_xlim(3.0, 4.4)
    ax2.grid(True, color="#30363d", alpha=0.5)

    plt.tight_layout(pad=2.0)
    plt.savefig(out_path, dpi=110, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_path


def generate_electrode_process_diagram(topic_slug: str) -> str | None:
    """Bar/flow diagram for electrode manufacturing topics."""
    out_path = _cached_path(f"proc_{topic_slug}")
    if os.path.exists(out_path):
        return out_path

    steps = [
        ("Mixing\n(Slurry)", "#58a6ff"),
        ("Coating\n(Slot Die)", "#3fb950"),
        ("Drying\n(Oven)", "#d29922"),
        ("Calendering\n(Roll Press)", "#d2a8ff"),
        ("Slitting\n(Laser/Mech)", "#f85149"),
        ("Assembly\n(Cell)", "#79c0ff"),
    ]
    params = [85, 92, 97, 95, 99, 90]  # illustrative yield %

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(11, 7))
    fig.patch.set_facecolor("#0d1117")

    # Flow diagram (top)
    ax1.set_facecolor("#0d1117")
    ax1.set_xlim(0, len(steps))
    ax1.set_ylim(0, 1)
    ax1.axis("off")
    for i, (label, color) in enumerate(steps):
        rect = mpatches.FancyBboxPatch(
            (i + 0.05, 0.2), 0.75, 0.6,
            boxstyle="round,pad=0.05", facecolor=color, alpha=0.85,
            edgecolor="white", linewidth=1.2
        )
        ax1.add_patch(rect)
        ax1.text(i + 0.43, 0.5, label, ha="center", va="center",
                 fontsize=8.5, color="white", fontweight="bold")
        if i < len(steps) - 1:
            ax1.annotate("", xy=(i + 0.95, 0.5), xytext=(i + 0.82, 0.5),
                         arrowprops=dict(arrowstyle="->", color="white", lw=1.5))
    ax1.set_title("Electrode Manufacturing Flow — Yield by Stage",
                  color="#e6edf3", fontsize=11, pad=5)

    # Yield bar chart (bottom)
    ax2.set_facecolor("#161b22")
    colors = [s[1] for s in steps]
    bars = ax2.bar([s[0].replace("\n", " ") for s in steps], params,
                   color=colors, alpha=0.9, edgecolor="#30363d")
    ax2.set_ylim(70, 102)
    ax2.set_ylabel("Illustrative Step Yield (%)", color="#e6edf3")
    ax2.tick_params(axis="x", colors="#8b949e", rotation=15)
    ax2.tick_params(axis="y", colors="#8b949e")
    ax2.spines[:].set_color("#30363d")
    ax2.grid(True, axis="y", color="#30363d", alpha=0.5)
    ax2.axhline(95, color="#f85149", ls="--", lw=1.0, label="95% target")
    ax2.legend(facecolor="#161b22", labelcolor="#e6edf3")
    for bar, val in zip(bars, params):
        ax2.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.2,
                 f"{val}%", ha="center", va="bottom", fontsize=9, color="#e6edf3")

    plt.tight_layout(pad=2.0)
    plt.savefig(out_path, dpi=110, bbox_inches="tight",
                facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_path


def get_diagram_for_topic(topic_slug: str, stage: str) -> str | None:
    """Pick the most relevant diagram type for the topic."""
    ec_topics = {
        "butler_volmer", "dfn_model", "single_particle_model", "lfp_phase_transition",
        "lithium_plating_mechanism", "intercalation_thermodynamics",
        "differential_voltage_analysis", "overpotential_components",
        "capacity_fade_modes", "rate_capability_pore_model",
        "sei_composition_analysis", "electrode_tortuosity_measurement"
    }
    mfg_stages = {"Electrode Manufacturing", "Cell Assembly", "Formation & Aging"}

    if any(k in topic_slug for k in ["voltage", "discharge", "charge", "sei",
                                      "plating", "phase", "dqdv", "overpotential"]) \
            or topic_slug in ec_topics:
        return generate_voltage_profile(topic_slug)
    elif stage in mfg_stages or any(k in topic_slug for k in
                                     ["coating", "slurry", "calendering",
                                      "drying", "mixing", "electrode"]):
        return generate_electrode_process_diagram(topic_slug)
    return None
