"""Gera packaging/SilkDraw-Manual.pdf (usado no empacotamento .deb)."""

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.main_window import write_manual_pdf  # noqa: E402


def main() -> None:
    app = QApplication.instance() or QApplication([])
    output = Path(__file__).resolve().parents[1] / "packaging" / "SilkDraw-Manual.pdf"
    write_manual_pdf(output)
    print(output)


if __name__ == "__main__":
    main()
