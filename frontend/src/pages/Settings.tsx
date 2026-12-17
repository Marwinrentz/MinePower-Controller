/** Einstellungen – in Bereiche geteilt statt einer langen Seite.
 *
 *  Der gewählte Bereich steht in der Adresse (?tab=battery), damit Links von
 *  anderen Seiten ('Batterie-Einstellungen") direkt dorthin führen.
 *  Ungespeicherte Änderungen zeigt die Leiste am unteren Rand.
 *
 *  Handy (seit 3.7): Ohne ?tab zeigt die Seite eine gruppierte Liste aller
 *  Bereiche mit Symbol und kurzer Beschreibung – wie die Einstellungen am
 *  Telefon. Ein Tipp öffnet den Bereich, oben führt „Einstellungen" zurück.
 *  Desktop: Leiste mit allen Bereichen über dem Inhalt (wie bisher).
 */
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Icon, type IconName } from "../components/icons";
import { SaveBar } from "../components/SaveBar";
import { PageHead } from "../components/ui";
import { useI18n } from "../i18n";
import { useAuth } from "../store/auth";
import { useSettings } from "../store/settings";
import { BatterySettings } from "./settings/BatterySettings";
import { DevicesPanel } from "./settings/DevicesPanel";
import {
  AccountSettings, AppearanceSettings, BackupSettings, InfoSettings, NotificationSettings, PrioritySettings,
  StatisticsSettings, UsersSettings,
} from "./settings/OtherSettings";
import { McpSettings } from "./settings/McpSettings";
import { RegulationSettings } from "./settings/RegulationSettings";

type Tab = "regulation" | "battery" | "priority" | "devices" | "notifications" | "statistics" | "users" | "account"
  | "appearance" | "backup" | "mcp" | "info";

type TabDef = { key: Tab; icon: IconName; admin?: boolean; group: "energy" | "app" | "access" };

const TABS: TabDef[] = [
  { key: "regulation", icon: "auto", group: "energy" },
  { key: "battery", icon: "battery", group: "energy" },
  { key: "priority", icon: "events", group: "energy" },
  { key: "devices", icon: "devices", group: "energy" },
  { key: "notifications", icon: "info", group: "app" },
  { key: "statistics", icon: "statistics", group: "app" },
  { key: "appearance", icon: "display", group: "app" },
  { key: "mcp", icon: "ai", group: "app" },
  { key: "account", icon: "lock", group: "access" },
  { key: "users", icon: "lock", admin: true, group: "access" },
  { key: "backup", icon: "download", admin: true, group: "access" },
  { key: "info", icon: "info", group: "access" },
];

const GROUPS = ["energy", "app", "access"] as const;

function useNarrow(): boolean {
  const q = "(max-width: 719px)";
  const [m, setM] = useState(() => typeof window !== "undefined" && !!window.matchMedia && window.matchMedia(q).matches);
  useEffect(() => {
    if (!window.matchMedia) return;
    const mql = window.matchMedia(q);
    const on = () => setM(mql.matches);
    mql.addEventListener("change", on);
    return () => mql.removeEventListener("change", on);
  }, []);
  return m;
}

export function Settings() {
  const { t } = useI18n();
  const [params, setParams] = useSearchParams();
  const isAdmin = useAuth((s) => s.user?.role === "admin");
  const loaded = useSettings((s) => s.loaded);
  const load = useSettings((s) => s.load);
  useEffect(() => { void load(); }, [load]);
  const narrow = useNarrow();

  const tabs = TABS.filter((x) => !x.admin || isAdmin);
  const requested = tabs.find((x) => x.key === params.get("tab"))?.key;
  // Handy ohne gewählten Bereich: Übersichtsliste
  const showList = narrow && !requested;
  const tab = (requested ?? "regulation") as Tab;
  // Gewählten Bereich in der wischbaren Leiste sichtbar halten
  const navRef = useRef<HTMLElement>(null);
  useEffect(() => {
    navRef.current?.querySelector(".active")?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [tab]);
  useEffect(() => { if (narrow) window.scrollTo({ top: 0 }); }, [narrow, requested]);

  if (showList) {
    return (
      <div className="page settings">
        <PageHead title={t("set.title")} sub={t("set.sub")} />
        {GROUPS.map((g) => {
          const items = tabs.filter((x) => x.group === g);
          if (!items.length) return null;
          return (
            <section key={g} className="set-group" aria-label={t(`set.group.${g}`)}>
              <h2 className="set-group-title">{t(`set.group.${g}`)}</h2>
              <ul className="set-list">
                {items.map((x) => (
                  <li key={x.key}>
                    <button type="button" className="set-list-item" onClick={() => setParams({ tab: x.key })}>
                      <span className={`set-list-icon g-${g}`}><Icon name={x.icon} size={18} /></span>
                      <span className="set-list-text">
                        <span className="set-list-title">{t(`set.sec.${x.key}`)}</span>
                        <span className="set-list-hint">{t(`set.secHint.${x.key}`)}</span>
                      </span>
                      <Icon name="chevron" size={16} />
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          );
        })}
        <SaveBar />
      </div>
    );
  }

  return (
    <div className="page settings">
      {narrow ? (
        <div className="set-back-head">
          <button type="button" className="set-back" onClick={() => setParams({})}>
            <Icon name="chevron" size={16} /> {t("set.title")}
          </button>
          <h1 className="set-section-title">{t(`set.sec.${tab}`)}</h1>
        </div>
      ) : (
        <>
          <PageHead title={t("set.title")} sub={t("set.sub")} />
          <nav ref={navRef} className="subnav" aria-label={t("set.title")}>
            {tabs.map((x) => (
              <button key={x.key} type="button" className={`subnav-item ${tab === x.key ? "active" : ""}`}
                      aria-current={tab === x.key ? "page" : undefined}
                      onClick={() => setParams({ tab: x.key }, { replace: true })}>
                <Icon name={x.icon} size={18} />
                <span>{t(`set.sec.${x.key}`)}</span>
              </button>
            ))}
          </nav>
        </>
      )}
      {!loaded && tab !== "devices" ? <div className="skeleton" style={{ height: 300 }} /> : (
        <div className="settings-body">
          {tab === "regulation" && <RegulationSettings />}
          {tab === "battery" && <BatterySettings />}
          {tab === "priority" && <PrioritySettings />}
          {tab === "devices" && <DevicesPanel />}
          {tab === "notifications" && <NotificationSettings />}
          {tab === "statistics" && <StatisticsSettings />}
          {tab === "users" && <UsersSettings />}
          {tab === "account" && <AccountSettings />}
          {tab === "appearance" && <AppearanceSettings />}
          {tab === "backup" && <BackupSettings />}
          {tab === "mcp" && <McpSettings />}
          {tab === "info" && <InfoSettings />}
        </div>
      )}
      <SaveBar />
    </div>
  );
}
