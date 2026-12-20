"""Live evaluation adapter for the v6.9 internal benchmark."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/loan/v69_live"
SOURCE = ROOT / "data/interim/neuron_symbolic_MDE/benchmark_items.json"
MODEL = "gpt-oss-120b"
