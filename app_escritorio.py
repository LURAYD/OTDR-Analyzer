"""Arranque local desde cualquier directorio, sin instalar el paquete."""
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
    try:
        from imloptic.interfaz.ventana import iniciar
    except ModuleNotFoundError as error:
        sys.exit(f"Falta {error.name}. Instale las dependencias del proyecto y PySide6.")
    sys.exit(iniciar())
    