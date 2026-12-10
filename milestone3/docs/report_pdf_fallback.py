"""Render the Markdown report on A4 portrait pages with embedded figures."""

from __future__ import annotations

import re
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.patches import Rectangle


PAGE_WIDTH, PAGE_HEIGHT = 595, 842  # A4 in points
LEFT, RIGHT, TOP, BOTTOM = 42, 553, 794, 47
RED = "#a51d2d"
INK = "#17212d"


def _plain(text: str) -> str:
    text = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", text)
    return text.replace("**", "").replace("`", "")


def _wrap(text: str, width: int) -> list[str]:
    return textwrap.wrap(_plain(text), width=max(width, 10), break_long_words=True) or [""]


def _widths(header: list[str]) -> list[float]:
    if header[0] == "Intent":
        return [0.24, 0.18, 0.26, 0.32]
    if header[0] == "Classifier":
        return [0.16, 0.16, 0.16, 0.52]
    if header[0] == "Groq model" and len(header) == 6:
        return [0.25, 0.13, 0.08, 0.18, 0.18, 0.18]
    if header[0] == "Model" and len(header) == 7:
        return [0.25, 0.12, 0.09, 0.135, 0.135, 0.135, 0.135]
    if header[0] == "Stage":
        return [0.17, 0.42, 0.41]
    if header[0] == "Case, driver and race":
        return [0.22, 0.13, 0.12, 0.10, 0.22, 0.21]
    if header[0] == "Fluency score":
        return [0.25, 0.75]
    count = len(header)
    if count == 4:
        return [0.37, 0.18, 0.22, 0.23]
    return [1 / count] * count


class Writer:
    def __init__(self, pdf: PdfPages, preceding_pages: int = 0) -> None:
        self.pdf = pdf
        self.page_number = preceding_pages
        self.fig = None
        self.ax = None
        self.y = TOP
        self.new_page()

    def new_page(self) -> None:
        if self.fig is not None:
            self.pdf.savefig(self.fig)
            plt.close(self.fig)
        self.page_number += 1
        self.fig = plt.figure(figsize=(PAGE_WIDTH / 72, PAGE_HEIGHT / 72))
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.ax.set_xlim(0, PAGE_WIDTH)
        self.ax.set_ylim(0, PAGE_HEIGHT)
        self.ax.axis("off")
        self.ax.text(LEFT, 815, "MILESTONE 3  /  FORMULA 1 GRAPH QA AND PREDICTION", fontsize=7.8, color=RED, weight="bold")
        self.ax.plot([LEFT, RIGHT], [807, 807], color="#c7cfd6", linewidth=0.7)
        self.ax.text(RIGHT, 26, str(self.page_number), fontsize=8, color="#6c7784", ha="right")
        self.y = TOP

    def ensure(self, height: float) -> None:
        if self.y - height < BOTTOM:
            self.new_page()

    def heading(self, text: str, level: int) -> None:
        size = {1: 21, 2: 13.8, 3: 11.2}.get(level, 10)
        height = {1: 44, 2: 31, 3: 25}.get(level, 21)
        self.ensure(height + 65)
        self.ax.text(LEFT, self.y, _plain(text), fontsize=size, color=RED if level <= 2 else "#263c55", weight="bold", va="top")
        self.y -= height

    def paragraph(self, text: str) -> None:
        lines = _wrap(" ".join(text.split()), 97)
        height = len(lines) * 13.4 + 8
        self.ensure(height)
        for line in lines:
            self.ax.text(LEFT, self.y, line, fontsize=9.25, color=INK, va="top", family="DejaVu Sans")
            self.y -= 13.4
        self.y -= 8

    def image(self, path: Path, caption: str) -> None:
        image = plt.imread(path)
        width = RIGHT - LEFT
        height = width * image.shape[0] / image.shape[1]
        self.ensure(height + 27)
        self.ax.imshow(
            image,
            extent=(LEFT, RIGHT, self.y - height, self.y),
            aspect="auto",
            interpolation="antialiased",
        )
        self.y -= height + 5
        self.ax.text(LEFT, self.y, caption, fontsize=8, color="#263c55", va="top")
        self.y -= 20

    def table(self, rows: list[list[str]]) -> None:
        if len(rows) < 2:
            return
        header, body = rows[0], rows[1:]
        fractions = _widths(header)
        widths = [fraction * (RIGHT - LEFT) for fraction in fractions]
        if abs(sum(widths) - (RIGHT - LEFT)) > 1:
            raise ValueError("Invalid PDF table widths")

        def draw_row(cells: list[str], is_header: bool) -> float:
            size = 7.25 if len(cells) >= 6 else 7.7
            wrapped = [_wrap(cell, int((width - 8) / (size * 0.51))) for cell, width in zip(cells, widths)]
            height = max(len(lines) for lines in wrapped) * 10.3 + 8
            self.ensure(height)
            x = LEFT
            for cell_lines, width in zip(wrapped, widths):
                self.ax.add_patch(Rectangle((x, self.y - height), width, height, facecolor="#e9edf1" if is_header else "white", edgecolor="#b9c3cd", linewidth=0.5))
                for line_index, line in enumerate(cell_lines):
                    self.ax.text(x + 4, self.y - 4 - line_index * 10.3, line, fontsize=size, weight="bold" if is_header else "normal", va="top", color=INK)
                x += width
            self.y -= height
            return height

        self.ensure(45)
        draw_row(header, True)
        for row in body:
            size = 7.25 if len(row) >= 6 else 7.7
            expected_height = max(len(_wrap(cell, int((width - 8) / (size * 0.51)))) for cell, width in zip(row, widths)) * 10.3 + 8
            if self.y - expected_height < BOTTOM:
                self.new_page()
                draw_row(header, True)
            draw_row(row, False)
        self.y -= 11

    def matrix(self, title: str, path: Path) -> None:
        self.new_page()
        self.heading(title, 2)
        image_ax = self.fig.add_axes([0.06, 0.16, 0.88, 0.72])
        image_ax.imshow(plt.imread(path))
        image_ax.axis("off")

    def finish(self) -> None:
        self.pdf.savefig(self.fig)
        plt.close(self.fig)


def render(source: Path, output: Path) -> None:
    lines = source.read_text(encoding="utf-8").splitlines()
    with PdfPages(output, metadata={"Title": "Milestone 3 report", "Author": "ML F1 ACL2 team"}) as pdf:
        architecture = source.parent / "architecture_system.png"
        if not architecture.is_file():
            raise FileNotFoundError(f"Architecture image is missing: {architecture}")
        writer = Writer(pdf)
        index = 0
        while index < len(lines):
            line = lines[index].strip()
            if not line:
                index += 1
                continue
            heading = re.match(r"^(#{1,3})\s+(.+)$", line)
            if heading:
                writer.heading(heading.group(2), len(heading.group(1)))
                index += 1
                continue
            if line.startswith("!["):
                match = re.fullmatch(r"!\[([^]]+)\]\(([^)]+)\)", line)
                if not match:
                    raise ValueError(f"Invalid Markdown image: {line}")
                image_path = (source.parent / match.group(2)).resolve()
                if image_path != architecture.resolve():
                    raise ValueError(f"Unexpected report image: {image_path}")
                writer.image(image_path, "Figure 1. System architecture; empty results branch after retrieval.")
                index += 1
                continue
            if line.startswith("|"):
                table_lines = []
                while index < len(lines) and lines[index].strip().startswith("|"):
                    cells = [cell.strip() for cell in lines[index].strip().strip("|").split("|")]
                    if not all(re.fullmatch(r":?-{3,}:?", cell) for cell in cells):
                        table_lines.append(cells)
                    index += 1
                writer.table(table_lines)
                continue
            paragraph = []
            while index < len(lines) and lines[index].strip() and not lines[index].startswith("#") and not lines[index].strip().startswith("|"):
                paragraph.append(lines[index].strip())
                index += 1
            writer.paragraph(" ".join(paragraph))

        for label, filename in [
            ("Rule classifier - final 60-question set", "rule_final_confusion_matrix.png"),
            ("BGE embedding classifier - final 60-question set", "embedding_final_confusion_matrix.png"),
            ("Hybrid classifier - final 60-question set", "hybrid_final_confusion_matrix.png"),
        ]:
            writer.matrix(label, source.parent.parent / "member1" / "results" / filename)
        writer.finish()
