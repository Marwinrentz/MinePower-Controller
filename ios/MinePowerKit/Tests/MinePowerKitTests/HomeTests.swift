import Foundation
import Testing
@testable import MinePowerKit

@Suite("Übersicht 3.7.8")
struct HomeTests {
    func device(_ category: String, _ json: String) throws -> SnapshotDevice {
        var object = try JSONDecoder().decode(JSONObject.self, from: Data(json.utf8))
        object["id"] = 9
        object["name"] = object["name"] ?? .string("Gerät")
        object["category"] = .string(category)
        object["enabled"] = true
        object["online"] = object["online"] ?? true
        return try JSONDecoder.minePower().decode(SnapshotDevice.self, from: JSONEncoder().encode(object))
    }

    @Test func heatKinds() throws {
        #expect(try device("water_heater", #"{"kind": "climate"}"#).heatKind == .climate)
        #expect(try device("water_heater", #"{"capabilities": ["heat_pump"]}"#).heatKind == .heatPump)
        #expect(try device("water_heater", "{}").heatKind == .water)
    }

    @Test func carChoices() throws {
        let normal = try device("wallbox", #"{"mode": "pv_only"}"#)
        #expect(CarChoice.options(normal) == [.pvOnly, .pvPrice, .fast, .off])
        #expect(CarChoice.pvPrice.actions(from: normal) == [.setMode("pv_price")])
        #expect(CarChoice.pvOnly.actions(from: normal).isEmpty)
        let fast = try device("wallbox", #"{"mode": "target", "override": "fast"}"#)
        #expect(CarChoice.current(fast) == .fast)
        #expect(CarChoice.options(fast)[1] == .target)
        #expect(CarChoice.target.actions(from: fast) == [.auto])
        #expect(CarChoice.pvOnly.actions(from: fast) == [.auto, .setMode("pv_only")])
        #expect(CarChoice.off.actions(from: fast) == [.stop])
    }

    @Test func batteryChoices() {
        var s = Snapshot()
        #expect(s.batteryChoices == [.auto, .charge, .noDischarge])
        s.batteryManual = BatteryManual(intent: nil, mode: "force_discharge")
        #expect(s.batteryChoice == .discharge)
        #expect(s.batteryChoices == [.auto, .charge, .discharge])
        #expect(!s.batterySteerable)
    }

    @Test func shortStatus() throws {
        let pump = try device("water_heater", #"{"self_regulating": true, "decision": {"power_w": 0, "reason": ""}, "data": {"power": 900}}"#)
        #expect(pump.shortStatus(fmt: .de).tone == .idle)
        let released = try device("water_heater", #"{"self_regulating": true, "decision": {"power_w": 900, "reason": ""}, "data": {"power": 900}}"#)
        #expect(released.shortStatus(fmt: .de).tone == .pv)
        #expect(SnapshotDevice.withoutName("Auto wartet: Batterie hat Vorrang", ["Auto"]) == "Wartet: Batterie hat Vorrang")
        #expect(SnapshotDevice.withoutName("Autos.", ["Auto"]) == "Autos")
    }

    @Test func sceneFromDemo() {
        let scene = HomeScene(DemoBackend().snapshot())
        #expect(scene.parts.contains(.battery))
        #expect(scene.flows.allSatisfy { !SVGPath($0.path).commands.isEmpty })
    }

    /// Nie "Automatik" auf einer Gerätekachel.
    @Test func noAutomaticOnTiles() throws {
        let car = try device("wallbox", "{}")
        let titles = CarChoice.options(car).map(\.title) + WaterMode.choices.map(\.title)
            + Snapshot().batteryChoices.map(\.shortTitle)
        #expect(!titles.contains { $0.localizedCaseInsensitiveContains("automat") })
    }

    @Test func nightOnlyInTheEvening() throws {
        var utc = Calendar(identifier: .gregorian)
        utc.timeZone = TimeZone(identifier: "UTC")!
        var s = Snapshot()
        s.time = Date(timeIntervalSince1970: 12 * 3600)
        #expect(!HomeScene(s, calendar: utc).night)
        s.time = Date(timeIntervalSince1970: 22 * 3600)
        #expect(HomeScene(s, calendar: utc).night)
        s.pvPower = 200
        #expect(!HomeScene(s, calendar: utc).night)
    }
}
