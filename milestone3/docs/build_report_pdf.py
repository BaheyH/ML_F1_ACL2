"""Build the Milestone 3 PDF from the versioned report and architecture image.

Run from the repository root: python -m milestone3.docs.build_report_pdf
The renderer needs Matplotlib, which is already in the root requirements.txt.
"""

from pathlib import Path

from .report_pdf_fallback import render


DOCS = Path(__file__).resolve().parent
SOURCE = DOCS / "report.md"
OUTPUT = DOCS / "Milestone3_Report.pdf"


def main() -> None:
    render(SOURCE, OUTPUT)
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
