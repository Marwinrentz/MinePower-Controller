import MinePowerKit
import SwiftUI

/// Übersicht – Aufbau wie `Dashboard.tsx` 3.7.8: Haus oder Energiefluss, die
/// Aussage mit Begründung, Hinweise, je Gerät eine Karte, Tageswerte, Verlauf.
struct DashboardView: View {
    @Environment(AppSession.self) private var session
    @Environment(Router.self) private var router
    @State private var stats: Resource<Statistics>?
    @State private var forecast: Resource<Forecast>?
    @State private var stage = StageMode.house

    var body: some View {
        Group {
            if let snapshot = session.live.snapshot {
                content(snapshot)
            } else if session.isOffline || session.live.connection == .offline {
                Page { ErrorState(error: .unreachable("")) { try? await session.live.refresh() } }
            } else {
                Page {
                    SkeletonCards(count: 1, height: 180)
                    SkeletonCards(count: 1, height: 340)
                }
            }
        }
        .navigationTitle("Übersicht")
        .toolbar { BrandToolbar() }
        .task { await loadExtras() }
    }

    @ViewBuilder
    private func content(_ snapshot: Snapshot) -> some View {
        let devices = snapshot.enabledDevices
        if devices.isEmpty {
            Page {
                Card {
                    EmptyState(icon: .devices, title: "Noch keine Geräte",
                               message: "Wechselrichter und Netzzähler einrichten") {
                        if session.canConfigure {
                            Button("Assistent starten") { router.showWizard = true }
                                .buttonStyle(.web(.primary, fullWidth: false))
                        }
                    }
                }
            }
        } else {
            overview(snapshot)
        }
    }

    private func overview(_ snapshot: Snapshot) -> some View {
        ScrollView {
            ViewThatFits(in: .horizontal) {
                WidthThreshold(1024) {
                    HomeColumns(spacing: Space.xxl) {
                        VStack(spacing: Space.l) {
                            stageView(snapshot)
                            StageSwitch(stage: $stage)
                            today(snapshot)
                            HistoryCard()
                        }
                        VStack(spacing: Space.l) {
                            HeadCard(snapshot: snapshot, explanation: Explanation(snapshot))
                            DashboardBanners(snapshot: snapshot)
                            DeviceCards(snapshot: snapshot)
                        }
                    }
                }
                VStack(spacing: Space.l) {
                    // Das Haus zieht langsamer als die Karten und verschwindet hinter ihnen
                    stageView(snapshot)
                        .visualEffect { content, proxy in
                            content.offset(y: max(0, -proxy.frame(in: .scrollView).minY) * 0.45)
                        }
                        .zIndex(0)
                    VStack(spacing: Space.l) {
                        StageSwitch(stage: $stage)
                        HeadCard(snapshot: snapshot, explanation: Explanation(snapshot))
                        DashboardBanners(snapshot: snapshot)
                        DeviceCards(snapshot: snapshot)
                        today(snapshot)
                        HistoryCard()
                    }
                    .background { Web.bg.padding(.horizontal, -Space.l) }
                    .zIndex(1)
                }
            }
            .padding(.horizontal, Space.l)
            .padding(.bottom, Space.section)
            .frame(maxWidth: 1320)
            .frame(maxWidth: .infinity)
        }
        .background { AppBackground() }
        .softScrollEdges()
        .refreshable { await refresh() }
        .navigationBarTitleDisplayMode(.inline)
    }

    private func stageView(_ snapshot: Snapshot) -> some View {
        ZStack {
            switch stage {
            case .house:
                HomeSceneView(snapshot: snapshot, onSelect: { router.show($0) }, onHouse: { stage = .flow })
                    .transition(.scale(scale: 0.4).combined(with: .opacity))
            case .flow:
                PowerFlowView(snapshot: snapshot) { router.show($0) }
                    .transition(.scale(scale: 1.7).combined(with: .opacity))
            }
        }
        // Beide Ansichten gleich hoch: der Schalter bleibt beim Wechsel stehen
        .frame(maxWidth: 620)
        .frame(height: 430)
        .animation(.smooth(duration: 0.42), value: stage)
        .simultaneousGesture(DragGesture(minimumDistance: 24).onEnded { drag in
            let dx = drag.translation.width, dy = drag.translation.height
            if abs(dx) > 48, abs(dx) > 1.6 * abs(dy) { stage = dx < 0 ? .flow : .house }
        })
    }

    private func today(_ snapshot: Snapshot) -> some View {
        TodayCard(snapshot: snapshot, stats: stats?.value, forecast: forecast?.value)
    }

    private func loadExtras() async {
        if stats == nil {
            let api = session.api
            stats = Resource { try await api.statistics(.day) }
            forecast = Resource { try await api.forecast() }
        }
        // Wie im Web: Tageszahlen jede Minute nachziehen, solange die Seite sichtbar ist.
        while !Task.isCancelled {
            async let a: Void = stats?.reload() ?? ()
            async let b: Void = forecast?.reload() ?? ()
            _ = await (a, b)
            try? await Task.sleep(for: .seconds(60))
        }
    }

    private func refresh() async {
        try? await session.live.refresh()
        await stats?.reload()
        await forecast?.reload()
    }
}

// MARK: - Haus oder Energiefluss

enum StageMode: Hashable { case house, flow }

/// `.vsw`: Haus | Energiefluss
private struct StageSwitch: View {
    @Binding var stage: StageMode
    @Namespace private var thumb

    var body: some View {
        HStack(spacing: 0) {
            option(.house, Loc.t("Haus", "Home"))
            option(.flow, Loc.t("Energiefluss", "Energy flow"))
        }
        .padding(2)
        .background(Web.track, in: .rect(cornerRadius: Radius.medium, style: .continuous))
        .frame(maxWidth: 320)
        .frame(maxWidth: .infinity)
        .sensoryFeedback(.selection, trigger: stage)
    }

    private func option(_ value: StageMode, _ title: String) -> some View {
        Button {
            withAnimation(.smooth(duration: 0.3)) { stage = value }
        } label: {
            Text(verbatim: title).font(Typo.bodyMedium)
                .foregroundStyle(stage == value ? Web.textStrong : Web.textDim)
                .frame(maxWidth: .infinity, minHeight: 44)
                .background {
                    if stage == value {
                        RoundedRectangle(cornerRadius: 10, style: .continuous).fill(Web.thumb)
                            .shadow(color: Web.shadow, radius: 1, y: 1)
                            .matchedGeometryEffect(id: "thumb", in: thumb)
                    }
                }
                .contentShape(.rect)
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(stage == value ? .isSelected : [])
    }
}

/// Meldet als Idealbreite genau die Schwelle, sonst die angebotene Breite.
private struct WidthThreshold: Layout {
    let minimum: CGFloat

    init(_ minimum: CGFloat) { self.minimum = minimum }

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        let width = proposal.width ?? minimum
        let height = subviews.map { $0.sizeThatFits(.init(width: width, height: nil)).height }.max() ?? 0
        return CGSize(width: width, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        for subview in subviews {
            subview.place(at: bounds.origin, proposal: .init(width: bounds.width, height: nil))
        }
    }
}

/// Zwei Spalten im Verhältnis 1,3 : 1, die rechte mindestens 340 pt breit.
private struct HomeColumns: Layout {
    var spacing: CGFloat

    func sizeThatFits(proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) -> CGSize {
        guard subviews.count == 2 else { return .zero }
        let width = proposal.width ?? 1024
        let (left, right) = widths(width)
        let height = max(subviews[0].sizeThatFits(.init(width: left, height: nil)).height,
                         subviews[1].sizeThatFits(.init(width: right, height: nil)).height)
        return CGSize(width: width, height: height)
    }

    func placeSubviews(in bounds: CGRect, proposal: ProposedViewSize, subviews: Subviews, cache: inout ()) {
        guard subviews.count == 2 else { return }
        let (left, right) = widths(bounds.width)
        subviews[0].place(at: bounds.origin, proposal: .init(width: left, height: nil))
        subviews[1].place(at: CGPoint(x: bounds.minX + left + spacing, y: bounds.minY), proposal: .init(width: right, height: nil))
    }

    private func widths(_ total: CGFloat) -> (CGFloat, CGFloat) {
        let right = max(340, (total - spacing) / 2.3)
        return (max(0, total - spacing - right), right)
    }
}

// MARK: - Kopf

/// `.hm-head`: Aussage in Alltagssprache, erster Grund (+ weitere), Anhalten.
private struct HeadCard: View {
    let snapshot: Snapshot
    let explanation: Explanation
    @Environment(AppSession.self) private var session
    @State private var showAll = false
    @State private var confirmPause = false

    var body: some View {
        Card {
            VStack(alignment: .leading, spacing: Space.l) {
                HStack(alignment: .top, spacing: Space.m) {
                    Text(explanation.headline)
                        .font(Typo.hero)
                        .foregroundStyle(Web.textStrong)
                        .fixedSize(horizontal: false, vertical: true)
                        .accessibilityAddTraits(.isHeader)
                    Spacer(minLength: 0)
                    if session.canControl {
                        Button {
                            if snapshot.isPaused { setPaused(false) } else { confirmPause = true }
                        } label: {
                            Icon(snapshot.isPaused ? .play : .pause, size: 18)
                                .frame(width: 8)
                        }
                        .buttonStyle(.web(snapshot.isPaused ? .primary : .normal, fullWidth: false))
                        .accessibilityLabel(Text(snapshot.isPaused ? "Fortsetzen" : "Anhalten"))
                        .accessibilityIdentifier("pause")
                    }
                }
                reasons
            }
        }
        .confirmationDialog("Regelung pausieren?", isPresented: $confirmPause, titleVisibility: .visible) {
            Button("Pausieren", role: .destructive) { setPaused(true) }
        } message: {
            Text("Auto und Warmwasser werden abgeschaltet.")
        }
    }

    /// Handy: erster Grund und "+n weitere"; breit: Liste mit Überschrift "Warum?".
    @ViewBuilder
    private var reasons: some View {
        let list = explanation.reasons
        if showAll {
            VStack(alignment: .leading, spacing: Space.s) {
                ForEach(list) { ReasonRow(reason: $0) }
            }
        } else if let first = list.first {
            Button {
                withAnimation(.smooth(duration: 0.25)) { showAll = true }
            } label: {
                HStack(alignment: .firstTextBaseline, spacing: Space.s) {
                    Text(first.text).font(Typo.body).foregroundStyle(Web.text)
                        .multilineTextAlignment(.leading)
                    Spacer(minLength: 0)
                    if list.count > 1 {
                        Text("+\(list.count - 1) weitere").font(Typo.subheadlineMedium).foregroundStyle(Palette.accent)
                    }
                }
            }
            .buttonStyle(.plain)
            .disabled(list.count < 2)
        }
    }

    private func setPaused(_ paused: Bool) {
        Task {
            do { try await session.live.setPaused(paused) } catch { session.handle(error) }
        }
    }
}

private struct ReasonRow: View {
    let reason: Explanation.Reason

    var body: some View {
        HStack(alignment: .top, spacing: Space.m) {
            Icon(reason.symbol.webIcon, size: 18)
                .foregroundStyle(reason.tone == .idle ? Web.textDim : reason.tone.domain.fill)
                .padding(.top, 2)
            Text(reason.text)
                .font(Typo.body)
                .foregroundStyle(reason.tone == .error ? Palette.error.ink : Web.text)
                .fixedSize(horizontal: false, vertical: true)
        }
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Hinweise oben

private struct DashboardBanners: View {
    let snapshot: Snapshot
    @Environment(AppSession.self) private var session
    @State private var dismissed: Set<String> = []

    var body: some View {
        let offline = snapshot.offlineDevices
        let failing = snapshot.failingDevices
        let warnings = snapshot.warnings ?? []
        // Schlüssel aus den Inhalten: Ein neues Problem erscheint wieder (wie im Web).
        let offlineKey = "off:" + offline.map { String($0.id) }.joined(separator: ",")
        let failingKey = "cmd:" + failing.map { "\($0.id)=\($0.commandError ?? "")" }.joined(separator: "|")
        let warnKey = "warn:" + warnings.joined(separator: "|")
        VStack(spacing: Space.m) {
            if snapshot.isPaused {
                Callout(tone: .warn, title: String(localized: "Regelung angehalten"),
                        text: String(localized: "Auto und Warmwasser sind aus."), icon: .pause) {
                    if session.canControl {
                        Button {
                            Task { do { try await session.live.setPaused(false) } catch { session.handle(error) } }
                        } label: {
                            HStack(spacing: 4) { Icon(.play, size: 14); Text("Fortsetzen") }
                        }
                        .buttonStyle(.web(.primary, size: .small, fullWidth: false))
                    }
                }
            }
            if let safety = snapshot.safety {
                Callout(.error, String(localized: "Sicherheitsstopp"), text: safety)
            }
            if !offline.isEmpty, !dismissed.contains(offlineKey) {
                Callout(tone: .warn, title: String(localized: "Gerät nicht erreichbar"),
                        text: offline.map(\.name).joined(separator: ", ")) { close(offlineKey) }
            }
            if !failing.isEmpty, !dismissed.contains(failingKey) {
                Callout(tone: .error, title: String(localized: "Befehl nicht übernommen"),
                        text: failing.map { "\($0.name): \($0.commandError ?? "")" }.joined(separator: "\n")) { close(failingKey) }
            }
            if !warnings.isEmpty, !dismissed.contains(warnKey) {
                Callout(tone: .warn, title: String(localized: "Hinweise"), text: warnings.joined(separator: "\n")) { close(warnKey) }
            }
        }
    }

    private func close(_ key: String) -> some View {
        Button {
            withAnimation { _ = dismissed.insert(key) }
        } label: {
            Icon(.close, size: 16).foregroundStyle(Web.textDim).frame(width: 44, height: 44)
        }
        .buttonStyle(.plain)
        .accessibilityLabel(Text("Schließen"))
    }
}

// MARK: - Tageswerte

/// `.hm-today`: die letzten 24 Stunden, dazu Prognose und Strompreis.
private struct TodayCard: View {
    let snapshot: Snapshot
    let stats: Statistics?
    let forecast: Forecast?

    var body: some View {
        let fmt = Fmt()
        Card {
            VStack(alignment: .leading, spacing: Space.m) {
                Text(verbatim: Loc.t("Letzte 24 Stunden", "Last 24 hours"))
                    .font(Typo.title3).foregroundStyle(Web.textStrong).accessibilityAddTraits(.isHeader)
                LazyVGrid(columns: [GridItem(.adaptive(minimum: 92), spacing: Space.l, alignment: .topLeading)],
                          alignment: .leading, spacing: Space.l) {
                    figure(Loc.t("Erzeugt", "Produced"), stats.map { fmt.kwh($0.pvKwh) }, Palette.pv.ink)
                    figure(Loc.t("Verbraucht", "Used"), stats.map { fmt.kwh($0.consumptionKwh) })
                    figure(Loc.t("Autarkie", "Autarky"), stats.map { fmt.percent($0.autarkyPct) })
                    figure(Loc.t("Verschenkt", "Wasted"), stats?.wastedKwh.map { fmt.kwh($0) },
                           (stats?.wastedKwh ?? 0) > 1 ? Palette.waste.ink : Web.textStrong)
                    if let today = forecast?.todayKwh { figure(Loc.t("Prognose heute", "Forecast today"), fmt.kwh(today)) }
                    if let price = snapshot.priceCt {
                        figure(Loc.t("Strompreis", "Power price"), fmt.cents(price),
                               snapshot.priceCheap == true ? Palette.pv.ink : Web.textStrong)
                    }
                }
            }
        }
    }

    private func figure(_ label: String, _ value: String?, _ color: Color = Web.textStrong) -> some View {
        VStack(alignment: .leading, spacing: 2) {
            Text(verbatim: label).font(Typo.footnote).foregroundStyle(Web.textDim)
            Text(verbatim: value ?? "–").font(Typo.title3).foregroundStyle(color).monospacedDigit()
                .contentTransition(.numericText())
        }
        .accessibilityElement(children: .combine)
    }
}

// MARK: - Verlauf

/// Am Handy eingeklappt, damit die Seite kurz bleibt (wie im Web).
private struct HistoryCard: View {
    @Environment(\.horizontalSizeClass) private var sizeClass

    var body: some View {
        Card(padding: sizeClass == .regular ? nil : 0) {
            if sizeClass == .regular {
                VStack(alignment: .leading, spacing: Space.m) {
                    PowerHistoryChart(showsHeader: true)
                }
            } else {
                Disclosure(title: "Verlauf") {
                    PowerHistoryChart(showsHeader: false)
                }
                .padding(.horizontal, Space.l)
            }
        }
    }
}

// MARK: - Zuordnungen

extension Explanation.Tone {
    /// Sonne grün, Warnung und Fehler farbig, sonst normal.
    var textColor: Color {
        switch self {
        case .pv: Palette.pv.ink
        case .warn: Palette.warn.ink
        case .error: Palette.error.ink
        default: Web.text
        }
    }

    var domain: DomainColor {
        switch self {
        case .pv: Palette.pv
        case .gridImport: Palette.gridImport
        case .gridExport: Palette.waste
        case .battery: Palette.battery
        case .car: Palette.car
        case .water: Palette.water
        case .warn: Palette.warn
        case .idle: Palette.house
        case .error: Palette.error
        }
    }
}

extension Explanation.Symbol {
    var webIcon: WebIcon {
        switch self {
        case .pause: .pause
        case .warning: .warning
        case .battery: .battery
        case .price: .price
        case .car: .car
        case .water: .water
        case .export: .export
        }
    }
}
