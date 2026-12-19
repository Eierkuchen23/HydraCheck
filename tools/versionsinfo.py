"""Erzeugt die Versionsangaben für die Windows-exe (PyInstaller --version-file) aus hydracheck/__version__.

Aufruf vor dem Bauen:  python tools/versionsinfo.py   → schreibt build/versionsinfo.txt
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

WURZEL = Path(__file__).resolve().parent.parent
ZIEL = WURZEL / "build" / "versionsinfo.txt"

VORLAGE = """# Automatisch erzeugt von tools/versionsinfo.py – nicht von Hand ändern.
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers={tupel},
    prodvers={tupel},
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable('040704B0', [
        StringStruct('FileDescription', 'HydraCheck – Hydranten- und Löschbrunnenprüfung'),
        StringStruct('FileVersion', '{version}'),
        StringStruct('InternalName', 'HydraCheck'),
        StringStruct('LegalCopyright', 'EUPL-1.2'),
        StringStruct('OriginalFilename', 'HydraCheck.exe'),
        StringStruct('ProductName', 'HydraCheck'),
        StringStruct('ProductVersion', '{version}')
      ])
    ]),
    VarFileInfo([VarStruct('Translation', [0x0407, 1200])])
  ]
)
"""


def version() -> str:
    text = (WURZEL / "hydracheck" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'^__version__ = "(\d+(?:\.\d+){0,3})"', text, re.M)
    if not m:
        sys.exit("__version__ in hydracheck/__init__.py nicht gefunden oder kein Format wie 1.2.3")
    return m.group(1)


def main() -> None:
    v = version()
    teile = [int(t) for t in v.split(".")]
    tupel = tuple(teile + [0] * (4 - len(teile)))
    ZIEL.parent.mkdir(parents=True, exist_ok=True)
    ZIEL.write_text(VORLAGE.format(version=v, tupel=tupel), encoding="utf-8")
    print(f"{ZIEL.relative_to(WURZEL)}: Version {v}")


if __name__ == "__main__":
    main()
