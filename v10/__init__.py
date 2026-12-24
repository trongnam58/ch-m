"""v10.2: from the text of the law to the next step for a person. Beside v9.0, never inside it."""

from pathlib import Path

VERSION = "10.2"
# The outputs of v10.0 and v10.1, among them the one run on 3,000 cases, stay in results/loan/v10.
RESULTS = Path(__file__).resolve().parents[1] / "results" / "loan" / "v10.2"
