"""Execute M1 code cells in order and create the Milestone 3 inference bundle.

The final M1 notebook cell performs the actual export. This runner preserves
the notebook source and avoids relying on a manually open Jupyter kernel.
"""

from __future__ import annotations

import json
import os
from pathlib import Path


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
NOTEBOOK_PATH = REPOSITORY_ROOT / "milestone1" / "notebooks" / "Formula1_Podium_Prediction_Milestone1.ipynb"
REQUIRED_ARTIFACTS = (
    "podium_model.joblib",
    "preprocessing.joblib",
    "model_metadata.json",
    "feature_spec.json",
    "shap_background.npy",
    "shap_global_importance.json",
    "known_prediction.json",
)


def _discard_display(*_args: object, **_kwargs: object) -> None:
    """Avoid rendering notebook tables while retaining the variables they use."""


def main() -> None:
    """Run M1 code cells and verify the final exporter wrote every artifact."""
    os.environ.setdefault("MPLBACKEND", "Agg")
    notebook = json.loads(NOTEBOOK_PATH.read_text(encoding="utf-8"))
    namespace: dict[str, object] = {
        "__name__": "__main__",
        "__file__": str(NOTEBOOK_PATH),
        "display": _discard_display,
    }

    code_cells = [cell for cell in notebook["cells"] if cell["cell_type"] == "code"]
    for position, cell in enumerate(code_cells, start=1):
        source = "".join(cell.get("source", []))
        print(f"Running M1 code cell {position}/{len(code_cells)}")
        exec(compile(source, f"{NOTEBOOK_PATH}::cell-{position}", "exec"), namespace)

    artifact_dir = REPOSITORY_ROOT / "milestone3" / "artifacts"
    missing = [name for name in REQUIRED_ARTIFACTS if not (artifact_dir / name).is_file()]
    if missing:
        raise RuntimeError(f"M1 export did not create: {', '.join(missing)}")

    print(f"Verified {len(REQUIRED_ARTIFACTS)} exported artifacts in {artifact_dir}")


if __name__ == "__main__":
    main()
