from __future__ import annotations
from pathlib import Path
import numpy as np
import pandas as pd
from .analysis.correlation import lagged_correlations


def create_demo_data(root: str | Path):
    root = Path(root)
    (root / "data/demo").mkdir(parents=True, exist_ok=True)
    dates = pd.date_range("2022-01-01", periods=48, freq="MS")
    rng = np.random.default_rng(21)
    energy = 100 + 6*np.sin(np.arange(48)*2*np.pi/12) + rng.normal(0, 2, 48)
    # Rupture d'énergie synthétique au mois 26, puis retour progressif.
    energy[26:32] *= 0.72
    tungsten = 50 + 0.25*(energy - 100) + rng.normal(0, 1.2, 48)
    # Effet synthétique décalé de 2 mois, uniquement pour tester le pipeline.
    tungsten[28:34] *= 0.78
    pd.DataFrame({"region": "Jiangxi", "date": dates, "energy_value": energy,
                  "energy_metric": "DEMO_generation_index", "energy_units": "index", "energy_source": "synthetic"}).to_csv(root / "data/demo/demo_energy.csv", index=False)
    pd.DataFrame({"region": "Jiangxi", "date": dates, "metric": "DEMO_tungsten_output_index",
                  "value": tungsten, "unit": "index", "data_level": "province", "source": "synthetic"}).to_csv(root / "data/demo/demo_tungsten.csv", index=False)


def run_demo(root: str | Path):
    root = Path(root)
    create_demo_data(root)
    energy = pd.read_csv(root / "data/demo/demo_energy.csv", parse_dates=["date"])
    tungsten = pd.read_csv(root / "data/demo/demo_tungsten.csv", parse_dates=["date"])
    results = lagged_correlations(energy, tungsten, min_observations=18, lags=(0,1,2,3,4,5,6))
    (root / "reports").mkdir(exist_ok=True)
    results.to_csv(root / "reports/demo_correlations_SYNTHETIC.csv", index=False)
    try:
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(11, 5))
        ax.plot(energy.date, energy.energy_value / energy.energy_value.mean() * 100, label="Énergie (indice, normalisé)")
        ax.plot(tungsten.date, tungsten.value / tungsten.value.mean() * 100, label="Production tungstène (indice, normalisé)")
        ax.set_title("DÉMO SYNTHÉTIQUE — relation énergie / tungstène (données fictives)")
        ax.set_ylabel("Indice (moyenne = 100)")
        ax.grid(True, alpha=.25)
        ax.legend()
        fig.tight_layout()
        fig.savefig(root / "reports/demo_energy_tungsten_SYNTHETIC.png", dpi=160)
        plt.close(fig)
    except ImportError:
        pass
    return results
