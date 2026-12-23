import MinePowerKit
import SwiftUI
import UIKit

/// Haus mit allen eingerichteten Geräten und laufendem Stromfluss
/// (wie `HomeScene.tsx`, dieselben Bilder und Leitungswege).
struct HomeSceneView: View {
    let snapshot: Snapshot
    var onSelect: (AppSection) -> Void
    var onHouse: () -> Void

    var body: some View {
        let scene = HomeScene(snapshot)
        let fmt = Fmt()
        let grid = snapshot.gridPower ?? 0
        VStack(spacing: 0) {
            HStack(alignment: .top) {
                tag(.sun, Loc.t("Sonne", "Solar"), snapshot.pv, Palette.pv, leading: true)
                Spacer(minLength: Space.s)
                Button { onSelect(.tariff) } label: {
                    tag(.grid, Loc.t("Netz", "Grid"), abs(grid), grid < -20 ? Palette.gridExport : Palette.gridImport,
                        sub: grid > 20 ? Loc.t("Bezug", "Import") : grid < -20 ? Loc.t("Einspeisung", "Export")
                            : Loc.t("ausgeglichen", "balanced"), leading: false)
                }
            }
            art(scene)
                .aspectRatio(HomeScene.view[2] / HomeScene.view[3], contentMode: .fit)
                .contentShape(.rect)
                .onTapGesture(perform: onHouse)
                .accessibilityElement()
                .accessibilityLabel(Text(verbatim: summary(fmt)))
                .accessibilityAddTraits(.isButton)
            HStack(alignment: .bottom) {
                tag(.house, Loc.t("Haus", "House"), snapshot.house, Palette.house, leading: true)
                Spacer(minLength: Space.s)
                if let battery = snapshot.battery {
                    let power = battery.power ?? 0
                    Button { onSelect(.battery) } label: {
                        tag(.battery, "\(Loc.t("Batterie", "Battery")) \(fmt.percent(battery.soc))", abs(power), Palette.battery,
                            sub: power > 20 ? Loc.t("lädt", "charging") : power < -20 ? Loc.t("entlädt", "discharging") : nil,
                            leading: false)
                    }
                }
            }
        }
        .buttonStyle(.plain)
        .dynamicTypeSize(...DynamicTypeSize.xxLarge)
    }

    private func summary(_ fmt: Fmt) -> String {
        "\(Loc.t("Energiefluss", "Energy flow")): \(Loc.t("Sonne", "Solar")) \(fmt.watts(snapshot.pv)), "
            + "\(Loc.t("Haus", "House")) \(fmt.watts(snapshot.house))"
    }

    private func tag(_ icon: WebIcon, _ label: String, _ watts: Double, _ tone: DomainColor, sub: String? = nil,
                     leading: Bool) -> some View {
        VStack(alignment: leading ? .leading : .trailing, spacing: 1) {
            HStack(spacing: 5) {
                Icon(icon, size: 15).foregroundStyle(tone.fill)
                Text(verbatim: label).font(Typo.footnote).foregroundStyle(Web.textDim)
            }
            Text(verbatim: Fmt().watts(watts)).font(Typo.title).foregroundStyle(Web.textStrong)
                .monospacedDigit().contentTransition(.numericText())
            if let sub { Text(verbatim: sub).font(Typo.footnote).foregroundStyle(watts > 20 ? tone.ink : Web.textDim) }
        }
        .lineLimit(1)
        .frame(minHeight: 48, alignment: leading ? .leading : .trailing)
        .contentShape(.rect)
        .accessibilityElement(children: .combine)
    }

    private func art(_ scene: HomeScene) -> some View {
        GeometryReader { geo in
            let scale = geo.size.width / HomeScene.view[2]
            ZStack(alignment: .topLeading) {
                picture("base", HomeScene.base, scene.night, scale)
                FlowLines(flows: scene.flows)
                ForEach(scene.parts, id: \.self) { part in
                    picture(part.rawValue, part.box, scene.night, scale)
                        .transition(.opacity)
                }
            }
            .animation(.easeInOut(duration: 0.7), value: scene.parts)
        }
    }

    private func picture(_ name: String, _ box: [Double], _ night: Bool, _ scale: Double) -> some View {
        ZStack {
            if let image = HomeArt.image("\(name)_\(night ? "night" : "day")") {
                Image(uiImage: image).resizable()
                    .id(night)
                    .transition(.opacity)
            }
        }
        .animation(.easeInOut(duration: 1.4), value: night)
        .frame(width: box[2] * scale, height: box[3] * scale)
        .offset(x: (box[0] - HomeScene.view[0]) * scale, y: (box[1] - HomeScene.view[1]) * scale)
        .allowsHitTesting(false)
    }
}

/// Leitungen: ruhende grau, aktive in der Energiefarbe mit laufendem Lichtimpuls.
private struct FlowLines: View {
    let flows: [HomeScene.Flow]
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        let active = flows.contains { $0.direction != 0 }
        TimelineView(.animation(minimumInterval: 1 / 30, paused: reduceMotion || !active)) { timeline in
            Canvas { context, size in
                let time = timeline.date.timeIntervalSinceReferenceDate
                let box = CGRect(x: HomeScene.view[0], y: HomeScene.view[1], width: HomeScene.view[2], height: HomeScene.view[3])
                let scale = size.width / box.width
                for flow in flows.sorted(by: { abs($0.direction) < abs($1.direction) }) {
                    let path = SVGShape(flow.path, viewBox: box).path(in: CGRect(origin: .zero, size: size))
                    let color = Self.tone(flow.tone).fill
                    let width = max(0.5, min(0.92, 0.5 + log10(max(flow.watts, 50) / 50) * 0.19)) * scale
                    guard flow.direction != 0 else {
                        context.stroke(path, with: .color(Web.lineStrong.opacity(0.7)), style: .init(lineWidth: 0.5 * scale, lineCap: .round))
                        continue
                    }
                    context.stroke(path, with: .color(color.opacity(0.55)), style: .init(lineWidth: width, lineCap: .round))
                    guard !reduceMotion else { continue }
                    let gap = 30.0, speed = 9 + min(16, flow.watts / 500)
                    let shift = (time * speed).truncatingRemainder(dividingBy: gap)
                    let phase = (flow.direction > 0 ? -shift : shift) * scale
                    var glow = context
                    glow.addFilter(.blur(radius: 0.5 * scale))
                    glow.stroke(path, with: .color(color), style: .init(lineWidth: width * 2.2, lineCap: .round,
                                                                       dash: [6 * scale, (gap - 6) * scale], dashPhase: phase))
                    context.stroke(path, with: .color(.white.opacity(0.85)), style: .init(lineWidth: width * 0.8, lineCap: .round,
                                                                                         dash: [4 * scale, (gap - 4) * scale], dashPhase: phase))
                }
            }
        }
        .allowsHitTesting(false)
        .accessibilityHidden(true)
    }

    private static func tone(_ tone: HomeScene.Tone) -> DomainColor {
        switch tone {
        case .pv: Palette.pv
        case .gridImport: Palette.gridImport
        case .gridExport: Palette.gridExport
        case .battery: Palette.battery
        case .car: Palette.car
        case .heat(let kind): Palette.heat(kind)
        }
    }
}

/// Bilder der Szene (`Resources/Home`, dieselben WebP-Dateien wie im Web).
@MainActor
enum HomeArt {
    private static var cache: [String: UIImage] = [:]

    static func image(_ name: String) -> UIImage? {
        if let hit = cache[name] { return hit }
        #if SWIFT_PACKAGE
        let bundles = [Bundle.module, .main]
        #else
        let bundles = [Bundle.main]
        #endif
        for bundle in bundles {
            guard let url = bundle.url(forResource: name, withExtension: "webp", subdirectory: "Home")
                    ?? bundle.url(forResource: name, withExtension: "webp"),
                  let image = UIImage(contentsOfFile: url.path) else { continue }
            cache[name] = image
            return image
        }
        return nil
    }
}
