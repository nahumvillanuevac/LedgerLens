"""Create a single-file, standard-library Python application."""
from pathlib import Path
from zipfile import ZipFile, ZipInfo

if __name__ == "__main__":
    root = Path(__file__).parent
    with ZipFile(root / "LedgerLens.pyz", "w") as archive:
        archive.writestr(ZipInfo("__main__.py"), (root / "ledger.py").read_bytes())
