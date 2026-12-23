import Foundation

/// Hausszene der Übersicht: was zu sehen ist und wo die Leitungen laufen.
/// Spiegel von `frontend/src/components/HomeScene.tsx` und `scenes/layout.json`.
public struct HomeScene: Sendable, Equatable {
    public enum Part: String, Sendable, CaseIterable {
        // Zeichenreihenfolge: hinten zuerst
        case ac, battery, water, hp, car

        /// Ausschnitt des Renderings: x, y, Breite, Höhe.
        public var box: [Double] {
            switch self {
            case .ac: [109.958, 45.933, 18.958, 16.575]
            case .battery: [95.983, 62.508, 15.167, 24.483]
            case .water: [111.15, 62.508, 24.808, 24.483]
            case .hp: [79.408, 75.4, 24.05, 29.033]
            case .car: [21.992, 58.933, 54.492, 34.017]
            }
        }
    }

    public enum Line: Sendable, Hashable { case pv, grid, part(Part) }

    public struct Flow: Sendable, Equatable, Identifiable {
        public var line: Line
        public var watts: Double
        /// 1: vom Hausanschluss weg gezeichnet, −1: Gegenrichtung, 0: ruht
        public var direction: Int
        public var tone: Tone
        public var id: Line { line }
        public var path: String { HomeScene.paths[line] ?? "" }
    }

    public enum Tone: Sendable, Equatable { case pv, gridImport, gridExport, battery, car, heat(HeatKind) }

    public static let base: [Double] = [0, 0, 156, 132]
    /// Sichtbarer Ausschnitt: x, y, Breite, Höhe.
    public static let view: [Double] = [5, 7, 151, 119]

    public var night: Bool
    public var parts: [Part]
    public var flows: [Flow]

    public init(_ s: Snapshot, calendar: Calendar = .current) {
        // Mittags bleibt es Tag, auch wenn der Wechselrichter einmal nichts meldet.
        let hour = calendar.component(.hour, from: s.time ?? .now)
        night = s.pv < 15 && (hour >= 16 || hour < 9)

        let grid = s.gridPower ?? 0
        var flows = [
            Flow(line: .pv, watts: s.pv, direction: s.pv > 20 ? 1 : 0, tone: .pv),
            Flow(line: .grid, watts: abs(grid), direction: grid > 20 ? -1 : grid < -20 ? 1 : 0, tone: grid < -20 ? .gridExport : .gridImport),
        ]
        var shown: Set<Part> = []
        if let battery = s.battery {
            let p = battery.power ?? 0
            shown.insert(.battery)
            flows.append(Flow(line: .part(.battery), watts: abs(p), direction: p > 20 ? 1 : p < -20 ? -1 : 0, tone: .battery))
        }
        func add(_ part: Part, _ list: [SnapshotDevice], _ tone: Tone) {
            guard !list.isEmpty else { return }
            let watts = list.reduce(0) { $0 + ($1.values.double("power") ?? 0) }
            shown.insert(part)
            flows.append(Flow(line: .part(part), watts: watts, direction: watts > 20 ? 1 : 0, tone: tone))
        }
        add(.car, s.devices(.wallbox).filter { CarState($0) != .away }, .car)
        let heat = s.devices(.waterHeater)
        let pumps = heat.filter { [.heatPump, .heating].contains($0.heatKind) }
        add(.water, heat.filter { $0.heatKind == .water }, .heat(.water))
        add(.hp, pumps, .heat(pumps.first?.heatKind ?? .heatPump))
        add(.ac, heat.filter { $0.heatKind == .climate }, .heat(.climate))
        self.flows = flows
        parts = Part.allCases.filter(shown.contains)
    }

    // MARK: - Leitungen

    /// 3D-Punkte in Bildkoordinaten (Isometrie des Renderings).
    static func project(_ p: [Double]) -> (x: Double, y: Double) {
        (78 + (p[0] - p[1]) * 0.866, 78 + (p[0] + p[1]) * 0.5 - p[2])
    }

    /// Leitungszug mit weich gerundeten Ecken.
    static func route(_ points: [[Double]], radius: Double = 2.4) -> String {
        let p = points.map(project)
        func f(_ x: Double, _ y: Double) -> String {
            "\((x * 100).rounded() / 100) \((y * 100).rounded() / 100)"
        }
        var d = "M \(f(p[0].x, p[0].y))"
        for i in 1..<p.count {
            let a = p[i - 1], b = p[i]
            guard i + 1 < p.count else { d += " L \(f(b.x, b.y))"; break }
            let c = p[i + 1]
            let ab = hypot(b.x - a.x, b.y - a.y), bc = hypot(c.x - b.x, c.y - b.y)
            let k = min(radius, ab / 2, bc / 2)
            guard ab > 0, bc > 0 else { d += " L \(f(b.x, b.y))"; continue }
            d += " L \(f(b.x + (a.x - b.x) * k / ab, b.y + (a.y - b.y) * k / ab))"
            d += " Q \(f(b.x, b.y)) \(f(b.x + (c.x - b.x) * k / bc, b.y + (c.y - b.y) * k / bc))"
        }
        return d
    }

    private static let g = 0.4
    static let paths: [Line: String] = [
        .pv: route([[7.4, -17, 35.6], [7.4, -3.9, 20.2], [7.4, -4.9, 17.5], [7.4, -4.9, 9.4], [6.9, -4.9, 9.4]]),
        .part(.battery): route([[6.4, -4.9, 6], [6.4, -4.6, g], [9.4, -4.6, g], [9.4, -10.9, g], [13.5, -10.9, g], [13.5, -14.6, 1.2]]),
        .part(.water): route([[5.6, -4.9, 6], [5.6, -3.6, g], [10.4, -3.6, g], [10.4, -9.3, g], [23.5, -9.3, g], [23.5, -14.4, 1.2]]),
        .grid: route([[4.8, -4.9, 6], [4.8, -2.6, g], [11.4, -2.6, g], [11.4, -7.7, g], [36, -7.7, g], [36, -30.4, g], [36, -30.4, 26]]),
        .part(.hp): route([[4.0, -4.9, 6], [4.0, -1.6, g], [13.5, -1.6, g], [13.5, 9.5, g], [18.5, 9.5, 1.5]]),
        .part(.car): route([[3.6, -4.9, 6.4], [3.6, 6.6, g], [-34, 6.6, g], [-34, 23.2, g], [-34, 23.4, 5]]),
        .part(.ac): route([[7.0, -4.9, 7], [7.9, -5.2, 7], [8.5, -11.6, 9], [8.5, -11.7, 19.2], [24, -13.5, 19.3], [24, -19.8, 20.2]]),
    ]
}
