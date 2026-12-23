"""Jeder deutsche Text, den das Backend an die Oberfläche schickt, braucht eine
englische Fassung in frontend/src/i18n/server.en.ts.

Gesammelt wird per ast: Texte in bekannten Feldern (label, help, detail …) und
Aufrufen (HTTPException, log_event …) immer, alles andere, sobald es deutsch
aussieht. f-Strings werden wie im Wörterbuch mit {} je eingesetztem Wert
geschrieben. Schlägt der Test an: Text in server.en.ts eintragen oder, wenn ihn
wirklich niemand zu sehen bekommt, unten mit Begründung ausnehmen.
"""

from __future__ import annotations

import ast
import json
import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
APP = BACKEND / "app"
DICTIONARY = BACKEND.parent / "frontend" / "src" / "i18n" / "server.en.ts"

# Ganze Dateien, deren Texte nicht in der Oberfläche landen
SKIP_FILES = {
    "api/mcp.py": "Texte für KI-Assistenten",
    "services/push.py": "Push-Texte, dort selbst zweisprachig",
    "core/webpush.py": "Push-Versand, Fehler werden dort übersetzt",
    "services/mqtt.py": "Entitätsnamen für Home Assistant, nicht für die Oberfläche",
}

# Einzelne Texte, die deutsch aussehen oder in einem sichtbaren Feld stehen
SKIP_TEXTS: dict[str, str] = {
    # Suchwörter in services/diagnostics.py: finden Ereignisse und Gründe, werden nie angezeigt
    **dict.fromkeys((
        "zieltemperatur",
        "startschwelle",
        "Fahrzeug antwortet nicht mehr: ",
        " antwortet nicht (",
        " heizt im eigenen Programm",
        " heizt per Geräteprogramm",
        " hat selbst angefangen zu laden",
        " startet selbst",
        "nicht ladebereit",
        "pause nach stopp",
        " folgt der Regelung nicht",
        "Gerät offline: ",
    ), "Suchwort der Diagnose"),
    "http://{}/cm?cmnd=Status%200": "Adresse einer Abfrage",
    "Aufbewahrung": "startup.py, nur im Containerlog",
    "Demo": "Name des Demo-Kontos, in beiden Sprachen gleich",
}

# Felder und Aufrufe, deren Texte Nutzer immer sehen
VISIBLE_FIELDS = {
    "label", "help", "description", "notes", "name", "placeholder", "message", "detail", "hint",
    "reason", "title", "what", "text", "own_program_hint", "scale_hint", "source", "unit", "sent",
}
VISIBLE_CALLS = {
    "HTTPException", "log_event", "_finding", "DeviceRejected", "ConnectionProblem", "DriverError",
    "CommandNotApplied", "_s", "_err", "append", "Check",
}
# Aufrufe, deren Texte nur verglichen, zerlegt oder technisch verwendet werden
TECHNICAL_CALLS = {
    "startswith", "endswith", "replace", "split", "compile", "sub", "match", "search", "fullmatch",
    "getattr", "hasattr", "strftime", "get_json", "text", "execute", "encode", "decode",
}

GERMAN = re.compile(
    r"[äöüÄÖÜß]|\b(nicht|und|oder|der|die|das|den|dem|ist|sind|wird|Uhr|kein\w*|bis|aus|für|mit|im|von|zu|zum|zur"
    r"|bei|nur|noch|ohne|nach|per|auf|am|an|ab|ein|sein|jetzt|manuell\w*|gegen|muss|selbst|meist|unbekannte?r?"
    r"|\w*(ung|ungen|leistung|strom|spannung|ladestand|zeit|fehler|adresse|passwort|benutzer|temperatur|betrieb"
    r"|last|plan|anschluss|stand|netz|speicher|daten|haus|laden|sonne|phasen|soll|warte[nt]?|heizt?|takt|aktiv"
    r"|grenze|stufe|richter|pumpe|anlage|kosten|nutzer|wasser|wert|puffer|bezug|pfad|sperre|gesperrt|schwelle"
    r"|dauer|treiber|ziel|erreicht|automatik|batterie|zuerst|beendet|vermutlich|gestoppt|vorrang|ausgeglichen"
    r"|betriebsart|fahrzeug|ertrag|pause|wechsel|wechselhaft|schreiben|abgeschlossen|hersteller|ladelimit|entfeuchten"
    r"|lüften|externes|fehlercode|schaltaktor|stecker|energie|stabil|frei|bereit|pausiert|reserviert"
    r"|entladen|gestartet|geladen|warnung|\w+-(wallbox|status|register)|ruhe|verdichter|befehl|freigabe|stopp|hinweis|verbrauch|modus|pausiert"
    r"|gesendet|angenommen|startet|anteil|ende|geraet|transaktion|vermeidbar|modelle|hochlauf))\b",
    re.IGNORECASE,
)
SQL = re.compile(r"\b(SELECT|INSERT|DELETE FROM|UPDATE|PRAGMA|CREATE|ALTER|PARTITION|julianday|date_trunc|strftime"
                 r"|date_bin|INTERVAL|epoch FROM)\b")


def _text(node: ast.AST | None) -> str | None:
    """Text eines Knotens, eingesetzte Werte als {}; None, wenn es keiner ist."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(str(v.value) if isinstance(v, ast.Constant) else "{}" for v in node.values)
    return None


def _called(call: ast.Call) -> str:
    return call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")


def _ignored(tree: ast.AST) -> set[int]:
    """Docstrings, Log-Ausgaben und die Einzelteile von f-Strings."""
    ids: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            ids.add(id(node.value))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name) and node.func.value.id in ("log", "logger")):
            ids |= {id(x) for x in ast.walk(node)}
        elif isinstance(node, ast.JoinedStr):
            for part in node.values:
                if isinstance(part, ast.Constant):
                    ids.add(id(part))
                elif part.format_spec:
                    ids |= {id(x) for x in ast.walk(part.format_spec)}
    return ids


def collect(source: str) -> list[tuple[int, str]]:
    """Alle für Nutzer sichtbaren Texte einer Python-Datei mit Zeilennummer."""
    tree = ast.parse(source)
    ignored = _ignored(tree)
    parents = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    found = []
    for node in ast.walk(tree):
        text = _text(node)
        if text is None or id(node) in ignored or SQL.search(text):
            continue
        if not re.search(r"[^\W\d_]{2}", text):
            continue
        # Klein und ohne Leerzeichen ist es ein Bezeichner („grid_power“), außer es ist ein deutsches Wort
        if not re.search(r"[A-ZÄÖÜäöüß ]", text) and ("_" in text or not GERMAN.fullmatch(text)):
            continue
        child, parent = node, parents[id(node)]
        while isinstance(parent, (ast.IfExp, ast.BinOp, ast.BoolOp)):
            child, parent = parent, parents[id(parent)]
        visible = False
        if isinstance(parent, ast.Compare):
            continue
        if isinstance(parent, ast.keyword):
            if parent.arg == "en":  # steht schon englisch daneben
                continue
            visible = parent.arg in VISIBLE_FIELDS
        elif isinstance(parent, ast.Call):
            if _called(parent) in TECHNICAL_CALLS or (_called(parent) == "get" and parent.args[0] is child):
                continue
            visible = _called(parent) in VISIBLE_CALLS
        elif isinstance(parent, ast.Dict):
            visible = any(v is child and _text(k) in VISIBLE_FIELDS for k, v in zip(parent.keys, parent.values))
        if visible or GERMAN.search(text):
            found.append((node.lineno, text))
    return found


def _entries() -> list[tuple[str, str]]:
    string = r'"(?:[^"\\]|\\.)*"'
    pairs = re.findall(rf"^\s*({string}):\s*({string}),?\s*$", DICTIONARY.read_text(encoding="utf-8"), re.MULTILINE)
    return [(json.loads(de), json.loads(en)) for de, en in pairs]


@pytest.fixture(scope="module")
def entries() -> list[tuple[str, str]]:
    if not DICTIONARY.exists():
        pytest.skip("Frontend liegt nicht daneben (nur Backend ausgecheckt)")
    return _entries()


def test_every_german_text_has_an_english_version(entries):
    known = {de for de, _ in entries}
    missing = []
    for path in sorted(APP.rglob("*.py")):
        name = path.relative_to(APP).as_posix()
        if name in SKIP_FILES:
            continue
        for line, text in collect(path.read_text(encoding="utf-8")):
            if text not in known and text not in SKIP_TEXTS:
                missing.append(f"{name}:{line}  {json.dumps(text, ensure_ascii=False)}")
    assert not missing, f"{len(missing)} Texte fehlen in server.en.ts:\n" + "\n".join(missing)


def test_translations_only_use_existing_placeholders(entries):
    wrong = []
    for de, en in entries:
        allowed = set(range(1, de.count("{}") + 1))
        used = {int(n) for n in re.findall(r"\{(\d+)\}", en)}
        if not used <= allowed or "{}" in en:
            wrong.append(f"{de!r} -> {en!r}")
    assert not wrong, "Falsche Platzhalter:\n" + "\n".join(wrong)


def test_dictionary_is_well_formed(entries):
    lines = [ln for ln in DICTIONARY.read_text(encoding="utf-8").splitlines() if re.match(r'\s*"', ln)]
    assert len(lines) == len(entries), "Eintrag nicht lesbar: je Zeile genau ein \"deutsch\": \"englisch\","
    keys = [de for de, _ in entries]
    assert len(keys) == len(set(keys)), f"Doppelt: {sorted({k for k in keys if keys.count(k) > 1})}"
    assert not [de for de, en in entries if not en.strip()], "Leere Übersetzung"


def test_collector_finds_the_usual_places():
    source = '''
"""Modulbeschreibung für niemanden."""
FIELD = Field(label="Leistung", help="Teil eins "
              "und zwei")
def f(x):
    log.info("Gerät %s startet", x)
    raise HTTPException(400, f"{x.name} antwortet nicht ({x:.1f})")
def g(x):
    return "günstig" if x == "Größe" else "grid_power"
'''
    assert {text for _, text in collect(source)} == {
        "Leistung", "Teil eins und zwei", "{} antwortet nicht ({})", "günstig"}
