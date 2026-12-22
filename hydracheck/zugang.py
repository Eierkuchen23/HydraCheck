"""FeuerON-Zugangsdaten im Passwortspeicher des Systems (optional).

Windows: Anmeldeinformationsverwaltung. Linux: Schlüsselbund über Secret Service (GNOME-Schlüsselbund,
KWallet) mit dem Paket `keyring`. Benutzername und Passwort liegen verschlüsselt beim Benutzerkonto,
nicht in einer Datei des Programms.
"""
from __future__ import annotations

import ctypes
import json
import sys
from ctypes import wintypes

WINDOWS = sys.platform == "win32"
SPEICHERORT = ("in der Windows-Anmeldeinformationsverwaltung, nur für dieses Windows-Konto" if WINDOWS
               else "im Schlüsselbund des Systems (z. B. GNOME-Schlüsselbund oder KWallet), nur für dieses Konto")
_KR_NAME = "zugang"   # Schlüsselbund: ein Eintrag (Dienst ZIEL, Name „zugang“), Inhalt JSON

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


def _schluesselbund():
    """keyring-Backend (Linux) oder None, wenn kein Schlüsselbund nutzbar ist."""
    try:
        import keyring
        kr = keyring.get_keyring()
    except Exception:  # noqa: BLE001 – Paket fehlt oder Backend defekt
        return None
    return kr if getattr(kr, "priority", 0) > 0 else None


def verfuegbar() -> bool:
    return WINDOWS or _schluesselbund() is not None


def _kr_aufruf(fn, *args):
    """Schlüsselbund-Fehler (gesperrt, abgelehnt …) als OSError weitergeben."""
    try:
        return fn(*args)
    except Exception as ex:  # noqa: BLE001 – keyring.errors.* und D-Bus-Fehler
        raise OSError(f"Schlüsselbund: {ex}") from ex


def _api():
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(_CRED))]
    a.CredWriteW.argtypes = [ctypes.POINTER(_CRED), wintypes.DWORD]
    a.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    a.CredFree.argtypes = [ctypes.c_void_p]
    return a


def lesen() -> tuple[str, str] | None:
    """(Benutzername, Passwort) oder None, wenn nichts gespeichert ist."""
    if not WINDOWS:
        kr = _schluesselbund()
        roh = kr and _kr_aufruf(kr.get_password, ZIEL, _KR_NAME)
        if not roh:
            return None
        try:
            d = json.loads(roh)
            return str(d["benutzer"]), str(d["passwort"])
        except (ValueError, KeyError, TypeError):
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
        return ("Das Programm meldet sich mit den gespeicherten Zugangsdaten bei FeuerON an. Ist „Browser unsichtbar“ "
                "abgeschaltet, öffnet sich ein Browserfenster – klappt die Anmeldung nicht, dort selbst anmelden.")
    return ("Nach dem Start öffnet sich ein Browserfenster. Dort selbst bei FeuerON anmelden "
            "(Zugangsdaten lassen sich optional unter „Einstellungen…“ speichern).")


def speichern(benutzer: str, passwort: str) -> None:
    if not WINDOWS:
        kr = _schluesselbund()
        if kr is None:
            raise OSError("Kein Schlüsselbund gefunden (Paket „keyring“ und GNOME-Schlüsselbund oder KWallet nötig).")
        _kr_aufruf(kr.set_password, ZIEL, _KR_NAME, json.dumps({"benutzer": benutzer, "passwort": passwort}))
        return
    daten = passwort.encode("utf-16-le")
    puffer = (ctypes.c_ubyte * len(daten)).from_buffer_copy(daten) if daten else None
    c = _CRED(Type=_GENERIC, TargetName=ZIEL, Comment="HydraCheck – Anmeldung bei FeuerON",
              CredentialBlobSize=len(daten), Persist=_PERSIST_LOCAL, UserName=benutzer)
    if puffer is not None:
        c.CredentialBlob = ctypes.cast(puffer, ctypes.POINTER(ctypes.c_ubyte))
    if not _api().CredWriteW(ctypes.byref(c), 0):
        raise ctypes.WinError(ctypes.get_last_error())


def loeschen() -> None:
    if not WINDOWS:
        kr = _schluesselbund()
        if kr is not None and _kr_aufruf(kr.get_password, ZIEL, _KR_NAME) is not None:
            _kr_aufruf(kr.delete_password, ZIEL, _KR_NAME)
        return
    if not _api().CredDeleteW(ZIEL, _GENERIC, 0):
        fehler = ctypes.get_last_error()
        if fehler != _NICHT_GEFUNDEN:
            raise ctypes.WinError(fehler)
