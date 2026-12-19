"""FeuerON-Zugangsdaten in der Windows-Anmeldeinformationsverwaltung (optional).

Benutzername und Passwort liegen verschlüsselt beim Windows-Konto, nicht in einer Datei des Programms.
"""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

ZIEL = "HydraCheck/FeuerON"
_GENERIC, _PERSIST_LOCAL = 1, 2
_NICHT_GEFUNDEN = 1168


class _CRED(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD), ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
        ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


def verfuegbar() -> bool:
    return sys.platform == "win32"


def _api():
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CRED))]
    a.CredWriteW.argtypes = [ctypes.POINTER(_CRED), wintypes.DWORD]
    a.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    a.CredFree.argtypes = [ctypes.c_void_p]
    return a


def lesen() -> tuple[str, str] | None:
    """(Benutzername, Passwort) oder None, wenn nichts gespeichert ist."""
    if not verfuegbar():
        return None
    a = _api()
    p = ctypes.POINTER(_CRED)()
    if not a.CredReadW(ZIEL, _GENERIC, 0, ctypes.byref(p)):
        return None
    try:
        c = p.contents
        roh = ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)
        return c.UserName or "", roh.decode("utf-16-le")
    finally:
        a.CredFree(p)


def fuer_anmeldung(organisation: str) -> tuple[str, str, str] | None:
    """(Organisation, Benutzername, Passwort) für die automatische Anmeldung, sonst None."""
    if not organisation:
        return None
    try:
        daten = lesen()
    except OSError:
        return None
    return (organisation, *daten) if daten and daten[0] and daten[1] else None


def hinweis(daten: tuple | None) -> str:
    """Hinweis für die FeuerON-Fenster."""
    if daten:
        return ("Nach dem Start öffnet sich ein Browserfenster. Das Programm meldet sich mit den gespeicherten "
                "Zugangsdaten an – klappt das nicht, dort selbst bei FeuerON anmelden.")
    return ("Nach dem Start öffnet sich ein Browserfenster. Dort selbst bei FeuerON anmelden "
            "(Zugangsdaten lassen sich optional unter „Einstellungen…“ speichern).")


def speichern(benutzer: str, passwort: str) -> None:
    if not verfuegbar():
        raise OSError("Nur unter Windows möglich.")
    daten = passwort.encode("utf-16-le")
    puffer = (ctypes.c_ubyte * len(daten)).from_buffer_copy(daten) if daten else None
    c = _CRED(Type=_GENERIC, TargetName=ZIEL, Comment="HydraCheck – Anmeldung bei FeuerON",
              CredentialBlobSize=len(daten), Persist=_PERSIST_LOCAL, UserName=benutzer)
    if puffer is not None:
        c.CredentialBlob = ctypes.cast(puffer, ctypes.POINTER(ctypes.c_ubyte))
    if not _api().CredWriteW(ctypes.byref(c), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def loeschen() -> None:
    if not verfuegbar():
        return
    if not _api().CredDeleteW(ZIEL, _GENERIC, 0):
        fehler = ctypes.get_last_error()
        if fehler != _NICHT_GEFUNDEN:
            raise ctypes.WinError(fehler)
