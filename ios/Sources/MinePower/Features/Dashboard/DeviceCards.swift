import MinePowerKit
import SwiftUI

/// Geräteliste der Übersicht (`HomeDevices.tsx`): eine Karte je Gerät, alle
/// gleich gebaut. Oben Gerät und Zustand, darunter Leistung und Füllstand mit
/// Ziel, unten die echten Betriebsarten.
struct DeviceCards: View {
    let snapshot: Snapshot

    var body: some View {
        VStack(alignment: .leading, spacing: Space.m) {
            Text(verbatim: Loc.t("Geräte", "Devices"))
                .font(Typo.title3).foregroundStyle(Web.textStrong).accessibilityAddTraits(.isHeader)
            LazyVGrid(columns: [GridItem(.adaptive(minimum: 320), spacing: Space.m, alignment: .top)], spacing: Space.m) {
                ForEach(snapshot.devices(.wallbox)) { CarCard(device: $0) }
                ForEach(snapshot.devices(.waterHeater)) { HeatCard(device: $0) }
                if snapshot.battery != nil { BatteryCard(snapshot: snapshot) }
            }
        }
    }
}

private struct DeviceCard<Controls: View>: View {
    var icon: WebIcon
    var tone: DomainColor
    var title: String
    var status: String
    var statusTone: Explanation.Tone = .idle
    var watts: Double
    var value: String?
    var target: String?
    var level: Double?
    var mark: Double?
    var online = true
    var section: AppSection
    @ViewBuilder var controls: Controls
    @Environment(Router.self) private var router

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: Space.m) {
                Button { router.show(section) } label: {
                    HStack(spacing: Space.m) {
                        Icon(icon, size: 22, filled: true)
                            .foregroundStyle(watts > 20 ? tone.fill : Web.textDim)
                            .frame(width: 42, height: 42)
                            .background(Web.surface3, in: .rect(cornerRadius: Radius.medium, style: .continuous))
                        VStack(alignment: .leading, spacing: 1) {
                            Text(verbatim: title).font(Typo.headline).foregroundStyle(Web.textStrong).lineLimit(1)
                            Text(verbatim: status).font(Typo.subheadline).foregroundStyle(statusColor)
                                .multilineTextAlignment(.leading)
                        }
                        Spacer(minLength: 0)
                        Icon(.chevron, size: 16).foregroundStyle(Web.textDim)
                    }
                    .frame(minHeight: 48)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                HStack(alignment: .firstTextBaseline, spacing: Space.s) {
                    Text(verbatim: Fmt().watts(watts)).font(Typo.title).foregroundStyle(Web.textStrong)
                        .contentTransition(.numericText())
                    Spacer(minLength: 0)
                    if let target { Text(verbatim: target).font(Typo.subheadline).foregroundStyle(Web.textDim) }
                    if let value { Text(verbatim: value).font(Typo.headline).foregroundStyle(Web.textStrong) }
                }
                .monospacedDigit()
                .opacity(online ? 1 : 0.5)
                if let level { LevelBar(level: level, mark: mark, color: tone.fill, active: watts > 20) }
                controls
            }
        }
    }

    private var statusColor: Color {
        switch statusTone {
        case .error: Palette.error.ink
        case .warn: Palette.warn.ink
        case .pv: Palette.pv.ink
        default: Web.textDim
        }
    }
}

/// `.hd-bar`: Füllstand mit Zielmarke, Werte in Prozent.
private struct LevelBar: View {
    var level: Double
    var mark: Double?
    var color: Color
    var active: Bool

    var body: some View {
        GeometryReader { geo in
            ZStack(alignment: .leading) {
                Capsule().fill(Web.surface3)
                Capsule().fill(color.opacity(active ? 1 : 0.7)).frame(width: geo.size.width * share(level))
                if let mark {
                    RoundedRectangle(cornerRadius: 1).fill(Web.textStrong).frame(width: 2, height: 12)
                        .offset(x: geo.size.width * share(mark) - 1)
                }
            }
        }
        .frame(height: 6)
        .animation(.smooth(duration: 0.8), value: level)
        .accessibilityHidden(true)
    }

    private func share(_ value: Double) -> Double { max(0, min(1, value / 100)) }
}

// MARK: - Auto

private struct CarCard: View {
    let device: SnapshotDevice
    @Environment(AppSession.self) private var session
    @State private var wanted: CarChoice?
    @State private var confirmFast = false

    var body: some View {
        let fmt = Fmt()
        let status = device.shortStatus()
        let soc = device.soc
        DeviceCard(icon: .car, tone: Palette.car, title: device.name, status: status.text, statusTone: status.tone,
                   watts: device.displayPower, value: soc.map { fmt.percent($0) },
                   target: soc == nil ? nil : device.chargeLimitSoc.map { Loc.t("Grenze \(fmt.percent($0))", "Limit \(fmt.percent($0))") },
                   level: soc, mark: device.chargeLimitSoc, online: device.online, section: .car) {
            if session.canControl {
                ModeSegment(options: CarChoice.options(device).map { .init(value: $0, title: $0.title, icon: $0.webIcon) },
                            selection: wanted ?? .current(device), pending: wanted) { choice in
                    if choice == .fast { confirmFast = true } else { send(choice) }
                }
            }
        }
        .confirmationDialog("Sofort laden?", isPresented: $confirmFast, titleVisibility: .visible) {
            Button("Sofort voll") { send(.fast) }
        } message: {
            Text("Volle Leistung aus PV und Netz. Endet bei voll, beim Abstecken oder nach Zeitablauf.")
        }
    }

    private func send(_ choice: CarChoice) {
        guard wanted == nil, choice != .current(device) else { return }
        wanted = choice
        let actions = choice.actions(from: device), id = device.id
        Task {
            do {
                for action in actions { try await session.live.perform(action, device: id) }
            } catch { session.handle(error) }
            wanted = nil
        }
    }
}

// MARK: - Warmwasser, Wärmepumpe, Klima

private struct HeatCard: View {
    let device: SnapshotDevice
    @Environment(AppSession.self) private var session
    @State private var wanted: WaterMode?
    @State private var confirmBoost = false

    var body: some View {
        let fmt = Fmt()
        let kind = device.heatKind
        let status = device.shortStatus()
        let own = device.isSelfRegulating
        DeviceCard(icon: kind.webIcon, tone: Palette.heat(kind), title: device.name.isEmpty ? kind.title : device.name,
                   status: status.text, statusTone: status.tone, watts: device.displayPower,
                   value: device.temperatureC.map { fmt.celsius($0) },
                   target: own ? nil : device.targetTempC.map { Loc.t("Ziel \(fmt.celsius($0))", "Target \(fmt.celsius($0))") },
                   level: own ? nil : device.temperatureC.map(Self.share), mark: own ? nil : device.targetTempC.map(Self.share),
                   online: device.online, section: .water) {
            if session.canControl {
                VStack(spacing: Space.s) {
                    ModeSegment(options: WaterMode.choices.map { .init(value: $0, title: $0.title, icon: $0.webIcon) },
                                selection: wanted ?? device.waterMode ?? .pvOnly, pending: wanted, onSelect: choose)
                    boostButton(own: own)
                }
            }
        }
        .confirmationDialog(own ? Loc.t("Jetzt freigeben?", "Release now?") : Loc.t("Boost starten?", "Start boost?"),
                            isPresented: $confirmBoost, titleVisibility: .visible) {
            Button(own ? Loc.t("Jetzt freigeben", "Release now") : Loc.t("Boost starten", "Start boost")) { send(.boost) }
        } message: {
            Text(verbatim: device.boostPlan())
        }
    }

    private func boostButton(own: Bool) -> some View {
        let on = device.boost == true
        return Button {
            if on { send(.boostOff) } else { confirmBoost = true }
        } label: {
            HStack(spacing: Space.s) {
                Icon(on ? .stop : .boost, size: 18)
                Text(verbatim: on ? (own ? Loc.t("Freigabe beenden", "End release") : Loc.t("Boost beenden", "End boost"))
                    : (own ? Loc.t("Jetzt freigeben", "Release now") : Loc.t("Boost starten", "Start boost")))
            }
        }
        .buttonStyle(.web(on ? .soft : .normal))
        .disabled(session.live.pending.contains(device.id) || (!on && (!device.online || device.boostWouldBePointless)))
    }

    /// Speicher 15–80 °C als Füllstand.
    private static func share(_ celsius: Double) -> Double { (celsius - 15) / 65 * 100 }

    private func choose(_ mode: WaterMode) {
        guard wanted == nil, mode != device.waterMode else { return }
        wanted = mode
        let id = device.id
        Task {
            do { try await session.live.perform(.setMode(mode.rawValue), device: id) } catch { session.handle(error) }
            wanted = nil
        }
    }

    private func send(_ action: DeviceAction) {
        let id = device.id
        Task { do { try await session.live.perform(action, device: id) } catch { session.handle(error) } }
    }
}

// MARK: - Batterie

private struct BatteryCard: View {
    let snapshot: Snapshot
    @Environment(AppSession.self) private var session
    @State private var wanted: BatteryCommand.Action?
    @State private var asked: BatteryCommand.Action?

    var body: some View {
        let fmt = Fmt()
        let reserve = snapshot.batteryReserveSoc
        DeviceCard(icon: .battery, tone: Palette.battery, title: Loc.t("Batterie", "Battery"), status: snapshot.batteryStatusText(),
                   watts: abs(snapshot.battery?.power ?? 0), value: (snapshot.battery?.soc).map { fmt.percent($0) },
                   target: reserve.map { Loc.t("Reserve \(fmt.percent($0))", "Reserve \(fmt.percent($0))") },
                   level: snapshot.battery?.soc, mark: reserve, section: .battery) {
            if session.canControl, snapshot.batterySteerable {
                ModeSegment(options: snapshot.batteryChoices.map { .init(value: $0, title: $0.shortTitle, icon: $0.webIcon) },
                            selection: wanted ?? snapshot.batteryChoice, pending: wanted) { action in
                    if action == .auto { send(action) } else if action != snapshot.batteryChoice { asked = action }
                }
            }
        }
        .confirmationDialog(Text(verbatim: (asked?.shortTitle ?? "") + "?"),
                            isPresented: Binding(get: { asked != nil }, set: { if !$0 { asked = nil } }),
                            titleVisibility: .visible, presenting: asked) { action in
            Button(action.shortTitle) { send(action) }
        } message: { _ in
            Text(verbatim: Loc.t("Für 1 Stunde, danach wieder normal.", "For 1 hour, then back to normal."))
        }
    }

    private func send(_ action: BatteryCommand.Action) {
        guard wanted == nil, action != snapshot.batteryChoice else { return }
        wanted = action
        Task {
            do {
                _ = try await session.api.batteryCommand(BatteryCommand(action: action, minutes: action == .auto ? nil : 60))
                try? await session.live.refresh()
            } catch { session.handle(error) }
            wanted = nil
        }
    }
}

// MARK: - Auswahl

/// `.segment-icons`: Symbol oben, Text darunter, alle Felder gleich breit.
struct ModeSegment<Value: Hashable>: View {
    struct Option {
        var value: Value
        var title: String
        var icon: WebIcon
    }

    var options: [Option]
    var selection: Value
    var pending: Value?
    var onSelect: (Value) -> Void
    @Environment(\.dynamicTypeSize) private var typeSize

    var body: some View {
        // Bei sehr großer Schrift untereinander, sonst brechen die Texte um
        let layout = typeSize.isAccessibilitySize ? AnyLayout(VStackLayout(spacing: 2)) : AnyLayout(HStackLayout(spacing: 2))
        layout {
            ForEach(options, id: \.value) { option in
                let active = option.value == selection
                Button { onSelect(option.value) } label: {
                    VStack(spacing: Space.xs) {
                        Icon(option.icon, size: 20, filled: active)
                        Text(verbatim: option.title).font(Typo.footnote.weight(.semibold))
                            .multilineTextAlignment(.center).lineLimit(2).minimumScaleFactor(0.8)
                    }
                    .foregroundStyle(active ? Web.textStrong : Web.textDim)
                    .padding(.horizontal, 2)
                    .padding(.vertical, 7)
                    .frame(maxWidth: .infinity, minHeight: 60, maxHeight: .infinity, alignment: .top)
                    .background(active ? Web.thumb : .clear, in: .rect(cornerRadius: 10, style: .continuous))
                    .opacity(pending == option.value ? 0.6 : 1)
                    .contentShape(.rect)
                }
                .buttonStyle(.plain)
                .accessibilityAddTraits(active ? .isSelected : [])
            }
        }
        .fixedSize(horizontal: false, vertical: true)
        .padding(2)
        .background(Web.track, in: .rect(cornerRadius: Radius.medium, style: .continuous))
        .disabled(pending != nil)
        .sensoryFeedback(.selection, trigger: selection)
    }
}

private extension CarChoice {
    var webIcon: WebIcon {
        switch self {
        case .pvOnly: .sun
        case .minPv: .plug
        case .pvPrice: .price
        case .target: .clock
        case .fast: .bolt
        case .off: .power
        }
    }
}

private extension WaterMode {
    var webIcon: WebIcon {
        switch self {
        case .pvOnly: .sun
        case .pvPrice: .price
        case .schedule: .clock
        case .off: .power
        }
    }
}

extension HeatKind {
    var webIcon: WebIcon {
        switch self {
        case .water: .water
        case .heatPump: .heatpump
        case .climate: .snow
        case .heating: .flame
        }
    }
}

private extension BatteryCommand.Action {
    var webIcon: WebIcon {
        switch self {
        case .auto: .battery
        case .charge: .bolt
        case .discharge: .arrowDown
        case .noDischarge: .shield
        case .hold: .lock
        }
    }
}
