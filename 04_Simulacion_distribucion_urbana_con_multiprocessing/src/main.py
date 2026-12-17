"""Ejecutar desde la raíz del proyecto con python -m src.main."""

import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from src.configuracion import cargar_caso
from src.interfaz import Interfaz
from src.motor import Motor

ARCHIVO_CASO = Path(__file__).resolve().parents[1] / "caso_distribucion.json"


def crear_aplicacion(raiz, ruta=ARCHIVO_CASO):
    return Interfaz(raiz, cargar_caso(ruta), Motor())


def main():
    raiz = tk.Tk()
    raiz.withdraw()
    try:
        crear_aplicacion(raiz)
    except (OSError, ValueError) as error:
        messagebox.showerror("No se pudo cargar el caso", str(error), parent=raiz)
        raiz.destroy()
        return 1
    raiz.deiconify()
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
