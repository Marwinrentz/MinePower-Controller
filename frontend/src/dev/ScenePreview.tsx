/** Nur für die Entwicklung (vite: /scenes.html): alle Gerätebilder in
 *  mehreren Zuständen nebeneinander. Nicht Teil des Builds. */
import { createRoot } from "react-dom/client";
import "../theme.css";
import { BatteryScene, CarScene, ClimateScene, HeatPumpScene, WaterScene } from "../components/SceneArt";

const cell = (title: string, node: JSX.Element) => (
  <figure key={title} style={{ margin: 0, background: "var(--surface, #fff)", borderRadius: 16, padding: 12 }}>
    <figcaption style={{ font: "600 13px system-ui", marginBottom: 6 }}>{title}</figcaption>
    {node}
  </figure>
);

function App() {
  const q = new URLSearchParams(location.search);
  const only = q.get("only");
  const items: [string, JSX.Element][] = [
    ["car charging 64", <CarScene state="charging" soc={64} />],
    ["car waiting 90", <CarScene state="waiting" soc={90} />],
    ["car asleep 12", <CarScene state="asleep" soc={12} />],
    ["car away", <CarScene state="away" soc={null} />],
    ["water heating 52", <WaterScene temp={52} power={2400} maxPower={3000} marks={[{ temp: 60, kind: "target" }]} />],
    ["water idle 38", <WaterScene temp={38} power={0} maxPower={3000} />],
    ["heatpump on 47", <HeatPumpScene temp={47} power={1800} maxPower={3000} />],
    ["heatpump off 31", <HeatPumpScene temp={31} power={0} maxPower={3000} />],
    ["climate cooling 26→22", <ClimateScene temp={26} target={22} power={900} cooling />],
    ["climate heating 18→21", <ClimateScene temp={18} target={21} power={900} cooling={false} />],
    ["battery charging 72", <BatteryScene soc={72} power={2500} />],
    ["battery discharging 18", <BatteryScene soc={18} power={-1200} />],
    ["battery idle 100", <BatteryScene soc={100} power={0} />],
  ];
  return (
    <div style={{ display: "grid", gridTemplateColumns: `repeat(${q.get("cols") ?? 4}, 1fr)`, gap: 12, padding: 12,
                  background: "var(--bg, #eef1f5)", minHeight: "100vh" }}>
      {items.filter(([t]) => !only || t.startsWith(only)).map(([t, n]) => cell(t, n))}
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<App />);
