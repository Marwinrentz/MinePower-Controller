#!/usr/bin/env python3
"""Web-Symbole (frontend/src/components/icons.tsx) nach iOS übernehmen.

    python3 ios/tools/sync-web-icons.py

Schreibt ios/Sources/MinePower/Design/WebIconPaths.swift neu. Die App zeichnet
die Pfade im selben 256er-Raster wie das Web.
"""
import pathlib
import re

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "frontend/src/components/icons.tsx"
OUT = ROOT / "ios/Sources/MinePower/Design/WebIconPaths.swift"
RENAME = {"import": "importArrow"}  # Swift-Schlüsselwort


def main() -> None:
    src = SRC.read_text()

    def table(name: str) -> list[tuple[str, str]]:
        start = src.index(f"const {name}")
        return re.findall(r'^\s*(\w+):\s*"([^"]+)"', src[start:src.index("};", start)], re.M)

    pylon = re.search(r'const PYLON = "([^"]+)"', src).group(1)
    pairs = [*table("PATHS"), ("grid", pylon)]
    filled = table("FILLED")
    cases = ", ".join(RENAME.get(k, k) for k, _ in pairs)
    lines = "\n".join(f'        case .{RENAME.get(k, k)}: "{v}"' for k, v in pairs)
    solid = "\n".join(f'        case .{RENAME.get(k, k)}: "{v}"' for k, v in filled)
    OUT.write_text(f'''import MinePowerKit
import SwiftUI
#if canImport(UIKit)
import UIKit
#endif

/// Die Symbole der Weboberfläche (`frontend/src/components/icons.tsx`),
/// gleiche Pfade, gleiches 256er-Raster. Formen aus Phosphor Icons 2.1 (MIT).
///
/// Erzeugt mit `ios/tools/sync-web-icons.py`; bei neuen Web-Symbolen erneut ausführen.
enum WebIcon: String, CaseIterable, Sendable {{
    case {cases}

    var pathData: String {{
        switch self {{
{lines}
        }}
    }}

    /// Gefüllte Form (ausgewählter Tab, Kennung der Gerätekarten), falls vorhanden.
    var filledData: String? {{
        switch self {{
{solid}
        default: nil
        }}
    }}

    /// Wiedergabe-Zeichen sind immer gefüllt (wie `SOLID` im Web).
    var isSolid: Bool {{ self == .play || self == .stop }}
    /// Nur der Strommast ist als Linie gezeichnet.
    var isStroked: Bool {{ self == .grid }}
}}
''')
    print(f"{len(pairs)} Symbole -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
