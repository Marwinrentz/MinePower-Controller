import Foundation

/// Auswahl der Auto-Karte: vier Plätze wie im Web. Läuft eine seltenere
/// Betriebsart (Minimum, Zielladung), steht sie an zweiter Stelle.
public enum CarChoice: String, Sendable, Identifiable {
    case pvOnly = "pv_only", minPv = "min_pv", pvPrice = "pv_price", target, fast, off
    public var id: String { rawValue }

    public var title: String {
        switch self {
        case .fast: Loc.t("Sofort voll", "Full now")
        case .off: Loc.t("Aus", "Off")
        default: WallboxMode(rawValue: rawValue)?.title ?? rawValue
        }
    }

    public static func current(_ d: SnapshotDevice) -> CarChoice {
        switch d.override {
        case "fast": .fast
        case "stop": .off
        default: d.mode.flatMap(CarChoice.init(rawValue:)) ?? .pvOnly
        }
    }

    public static func options(_ d: SnapshotDevice) -> [CarChoice] {
        let mode = d.mode.flatMap(CarChoice.init(rawValue:))
        return [.pvOnly, mode == .minPv || mode == .target ? mode! : .pvPrice, .fast, .off]
    }

    /// Befehle, die vom jetzigen Zustand zur Auswahl führen.
    public func actions(from d: SnapshotDevice) -> [DeviceAction] {
        switch self {
        case .off: return [.stop]
        case .fast: return [.fast]
        default:
            var out: [DeviceAction] = []
            if d.override != nil { out.append(.auto) }
            if d.mode != rawValue { out.append(.setMode(rawValue)) }
            return out
        }
    }
}

public extension WaterMode {
    /// Reihenfolge der Auswahl im Web (`HEAT_MODES`).
    static let choices: [WaterMode] = [.pvOnly, .pvPrice, .schedule, .off]
}

public extension Snapshot {
    /// Mit einem Tipp steuerbar: genau ein Speicher, dessen Steuerung frei ist.
    var batterySteerable: Bool {
        let list = devices(.battery)
        return list.count == 1 && list[0].controlEnabled != false && list[0].controlCapable != false
    }

    var batteryChoice: BatteryCommand.Action {
        guard let m = batteryManual else { return .auto }
        if let action = m.intent.flatMap(BatteryCommand.Action.init(rawValue:)) { return action }
        return m.mode == "force_charge" ? .charge : m.mode == "force_discharge" ? .discharge : .hold
    }

    /// Normal, Laden und als Drittes Halten bzw. das gerade laufende seltenere Kommando.
    var batteryChoices: [BatteryCommand.Action] {
        let now = batteryChoice
        return [.auto, .charge, now == .discharge || now == .hold ? now : .noDischarge]
    }

    func batteryStatusText(fmt: Fmt = Fmt()) -> String {
        if let m = batteryManual {
            let left = fmt.duration(m.remainingS)
            return "\(batteryChoice.shortTitle) · " + Loc.t("noch \(left)", "\(left) left")
        }
        if let plan = batteryPlan, plan.intent != "auto" { return plan.reason }
        let power = battery?.power ?? 0
        return power > 30 ? Loc.t("Lädt", "Charging") : power < -30 ? Loc.t("Versorgt das Haus", "Powering the house") : Loc.t("Ruht", "Idle")
    }
}

public extension BatteryCommand.Action {
    /// Kurze Namen für die Auswahl auf der Übersicht.
    var shortTitle: String {
        switch self {
        case .auto: Loc.t("Normal", "Normal")
        case .charge: Loc.t("Laden", "Charge")
        case .discharge: Loc.t("Entladen", "Discharge")
        case .noDischarge: Loc.t("Halten", "Hold")
        case .hold: Loc.t("Gesperrt", "Locked")
        }
    }
}
