import Foundation

/// Art einer Wärmelast (Spiegel von `frontend/src/lib/heat.ts`). Das Backend
/// kennt nur eine Kategorie; Symbol, Farbe und Texte hängen an der Art.
public enum HeatKind: String, Sendable, CaseIterable {
    case water, heatPump = "heat_pump", climate, heating

    public var title: String {
        switch self {
        case .water: Loc.t("Warmwasser", "Hot water")
        case .heatPump: Loc.t("Wärmepumpe", "Heat pump")
        case .climate: Loc.t("Klimaanlage", "Air conditioner")
        case .heating: Loc.t("Heizung", "Heating")
        }
    }
}

public extension SnapshotDevice {
    var heatKind: HeatKind {
        if let kind = kind.flatMap(HeatKind.init(rawValue:)) { return kind }
        if can("heat_pump") { return .heatPump }
        return can("climate") ? .climate : .water
    }

    var isSelfRegulating: Bool { selfRegulating == true }

    /// Gibt MinePower gerade Leistung frei? (Selbstregler entscheiden dann allein.)
    var isReleased: Bool { (decision?.double("power_w") ?? 0) > 0 }

    /// Kurzer Zustand für die Gerätekarte: Leistung und Temperatur stehen dort
    /// schon als Zahl, der Text nennt nur die Ursache.
    func shortStatus(fmt: Fmt = Fmt()) -> (text: String, tone: Explanation.Tone) {
        category == .wallbox ? carStatus(fmt) : isSelfRegulating ? pumpStatus(fmt) : waterStatus(fmt)
    }

    private var power: Double { values.double("power") ?? 0 }

    private func carStatus(_ fmt: Fmt) -> (String, Explanation.Tone) {
        let sentence = Explanation.carSentence(self, fmt: fmt)
        let reason = reason ?? ""
        switch CarState(self) {
        case .charging where override == "fast": return (Loc.t("Lädt mit voller Leistung", "Charging at full power"), sentence.tone)
        case .charging where reason.contains("Netzladen"):
            return (Loc.t("Lädt günstig aus dem Netz", "Charging on cheap grid power"), sentence.tone)
        case .charging: return (Loc.t("Lädt mit Sonnenstrom", "Charging on solar"), sentence.tone)
        case .waiting where override != "stop" && !reason.contains("Vorrang") && Explanation.startIn(reason) == nil
            && (reason.contains("warte auf Überschuss") || reason.contains("Überschuss zu gering")):
            return (Loc.t("Wartet auf Überschuss", "Waiting for surplus"), sentence.tone)
        default: return (Self.withoutName(sentence.text, [name, "Auto", "Car"]), sentence.tone)
        }
    }

    private func waterStatus(_ fmt: Fmt) -> (String, Explanation.Tone) {
        let sentence = Explanation.waterSentence(self, fmt: fmt)
        let reason = reason ?? ""
        let own = !(values.string("device_mode") ?? "").isEmpty
        let text: String? = !online ? nil
            : own ? Loc.t("Heizt per Geräteprogramm", "Heating on its own program")
            : boost == true ? boostStatus(fmt)
            : reason.contains("Wärmepuffer voll") ? nil
            : reason.contains("Wärmepuffer") ? Loc.t("Heizt als Wärmepuffer", "Heating as a buffer")
            : reason.contains("Zieltemperatur") ? Loc.t("Zieltemperatur erreicht", "Target temperature reached")
            : power > 50 ? (reason.contains("Netzladen") ? Loc.t("Heizt günstig aus dem Netz", "Heating on cheap grid power")
                            : Loc.t("Heizt mit Überschuss", "Heating on surplus"))
            : nil
        return (text ?? Self.withoutName(sentence.text, [name, "Warmwasser", "Hot water"]), sentence.tone)
    }

    private func boostStatus(_ fmt: Fmt) -> String {
        if let left = boostState?.remainingS, boostState?.endMode != "temp" {
            return Loc.t("Boost, noch \(fmt.duration(left))", "Boost, \(fmt.duration(left)) left")
        }
        let temp = fmt.celsius(boostState?.targetTempC ?? boostTempC)
        return Loc.t("Boost bis \(temp)", "Boost up to \(temp)")
    }

    /// Wärmepumpe und Klima regeln selbst; MinePower gibt nur frei.
    private func pumpStatus(_ fmt: Fmt) -> (String, Explanation.Tone) {
        let reason = reason ?? ""
        if !online { return (Loc.t("Keine Verbindung", "No connection"), .error) }
        if boost == true {
            let left = fmt.duration(boostState?.remainingS)
            return (Loc.t("Freigegeben, noch \(left)", "Released, \(left) left"), .water)
        }
        let guardTime = reason.firstMatch(of: /(Mindestlaufzeit|Mindestpause) – noch (\d+) min/)
        if let g = guardTime, g.1 == "Mindestlaufzeit" {
            return (Loc.t("Läuft weiter, noch \(g.2) min", "Keeps running, \(g.2) min left"), .pv)
        }
        if isReleased {
            if reason.contains("Netzladen") || reason.contains("Zeitfenster") {
                return (Loc.t("Läuft mit günstigem Netzstrom", "Running on cheap grid power"), .gridImport)
            }
            return power > 50 ? (Loc.t("Läuft mit Überschuss", "Running on surplus"), .pv) : (Loc.t("Freigegeben", "Released"), .pv)
        }
        if let g = guardTime { return (Loc.t("Pause, noch \(g.2) min", "Pausing, \(g.2) min left"), .idle) }
        if mode == "off" { return (Loc.t("Steuerung aus", "Control off"), .idle) }
        if reason.contains("Vorrang") { return (Loc.t("Wartet: Batterie hat Vorrang", "Waits: battery has priority"), .battery) }
        if let s = Explanation.startIn(reason) { return (Loc.t("Freigabe in \(s) s", "Release in \(s) s"), .pv) }
        if power > 50 { return (Loc.t("Läuft im eigenen Betrieb", "Running on its own"), .idle) }
        return (Loc.t("Wartet auf Überschuss", "Waiting for surplus"), .idle)
    }

    /// "Auto wartet: …" → "Wartet: …"; ohne Punkt am Ende.
    static func withoutName(_ text: String, _ names: [String]) -> String {
        var out = text
        for name in names where !name.isEmpty && out.hasPrefix(name) {
            let rest = out.dropFirst(name.count)
            guard let next = rest.first, " :,".contains(next) else { continue }
            let trimmed = rest.drop { " :,".contains($0) }
            if let first = trimmed.first { out = first.uppercased() + trimmed.dropFirst(); break }
        }
        return out.hasSuffix(".") ? String(out.dropLast()) : out
    }
}
