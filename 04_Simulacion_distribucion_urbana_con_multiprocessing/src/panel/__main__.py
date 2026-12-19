"""Desde Practica04: uv run --extra panel python -m src.panel."""

from pathlib import Path
import sys


def main():
    from PySide6.QtWidgets import QApplication, QMessageBox
    from src.configuracion import cargar_caso
    from .ventana import Ventana

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    try:
        caso = cargar_caso(Path(__file__).resolve().parents[2] / "caso_distribucion.json")
    except (ValueError, OSError) as error:
        QMessageBox.critical(None, "Datos del caso", str(error))
        return 1
    ventana = Ventana(caso)
    ventana.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
