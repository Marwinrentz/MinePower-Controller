/** App-Rahmen – eine Oberfläche für alle Bildschirme (Geräteart: lib/device.ts).
 *
 *  • Desktop: Seitenleiste links.
 *  • Tablet, hoch und quer: wie am Handy, nur breiter. Die Tab-Leiste zeigt
 *    zwei Ziele mehr.
 *  • Handy hochkant: Tab-Leiste unten in der Daumenzone, daneben „Mehr“.
 *  • Handy quer: schmale Symbolleiste links – eine Leiste unten würde dort ein
 *    Viertel der ohnehin knappen Höhe kosten.
 *
 *  Alle teilen sich dieselben Seiten.
 */
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useI18n } from "../i18n";
import { useLayout } from "../lib/device";
import { preloadCharts } from "../lib/loadCharts";
import { leavePush, resyncPush } from "../lib/push";
import { holdUpdates } from "../lib/quiet";
import { APP_VERSION, useServerVersion } from "../lib/useVersion";
import { useAuth } from "../store/auth";
import { useLive } from "../store/live";
import { useTheme, type ThemeMode } from "../store/theme";
import { GITHUB_URL } from "../lib/links";
import { useToasts } from "../store/toast";
import { Icon, type IconName } from "./icons";
import { ConfirmHost } from "./Confirm";
import { Logo } from "./Logo";
import { QuickBar } from "./QuickBar";
import { Sheet } from "./Sheet";
import { TabBar } from "./TabBar";
import { UpdatePopup } from "./UpdatePopup";

type NavItem = { to: string; icon: IconName; key: string; /** steht in der Tab-Leiste: überall oder nur am Tablet */ tab?: "all" | "tablet" };

const NAV: NavItem[] = [
  { to: "/", icon: "dashboard", key: "dashboard", tab: "all" },
  { to: "/auto", icon: "car", key: "vehicle", tab: "all" },
  { to: "/warmwasser", icon: "thermo", key: "water", tab: "all" },
  { to: "/batterie", icon: "battery", key: "battery", tab: "all" },
  { to: "/tarif", icon: "price", key: "tariff", tab: "tablet" },
  { to: "/statistik", icon: "statistics", key: "statistics", tab: "tablet" },
  { to: "/diagnose", icon: "pulse", key: "diagnose" },
  { to: "/einstellungen", icon: "settings", key: "settings" },
  { to: "/changelog", icon: "events", key: "changelog" },
];

const WALL: NavItem = { to: "/wall", icon: "fullscreen", key: "wall" };

/** Abmelden: Danach soll dieses Gerät auch keine Mitteilungen mehr bekommen.
 *  Höchstens zwei Sekunden darauf warten, etwa wenn der Server weg ist. */
async function signOut(logout: () => void) {
  await Promise.race([leavePush().catch(() => undefined), new Promise((r) => window.setTimeout(r, 2000))]);
  logout();
}

function LiveDot({ connected, stale }: { connected: boolean; stale: boolean }) {
  const { t } = useI18n();
  const ok = connected && !stale;
  return (
    <span className={`live ${ok ? "ok" : "off"}`} role="status" aria-live="polite">
      <span className={`dot ${ok ? "online" : "offline"}`} />
      <span className="live-label">{ok ? t("shell.live") : t("shell.connecting")}</span>
    </span>
  );
}

function ThemeButton({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n();
  const { mode, setMode } = useTheme();
  const next: Record<ThemeMode, ThemeMode> = { dark: "light", light: "system", system: "dark" };
  const icon: IconName = mode === "dark" ? "moon" : mode === "light" ? "sun" : "display";
  const label = t(mode === "dark" ? "shell.themeDark" : mode === "light" ? "shell.themeLight" : "shell.themeSystem");
  return (
    <button type="button" className={compact ? "btn ghost icon" : "btn"} onClick={() => setMode(next[mode])}
            title={`${t("shell.theme")}: ${label}`} aria-label={`${t("shell.theme")}: ${label}`}>
      <Icon name={icon} size={18} />
      {!compact && <span>{label}</span>}
    </button>
  );
}

function Toaster() {
  const toasts = useToasts((s) => s.toasts);
  const dismiss = useToasts((s) => s.dismiss);
  return (
    <div className="toaster" aria-live="polite" aria-atomic="false">
      {toasts.map((t) => t.action ? (
        <div key={t.id} className={`toast ${t.tone} has-action`} role="status">
          <Icon name="check" size={18} />
          <span>{t.text}</span>
          <button type="button" className="toast-action" onClick={() => { t.action?.run(); dismiss(t.id); }}>
            {t.action.label}
          </button>
        </div>
      ) : (
        <button key={t.id} type="button" className={`toast ${t.tone}`} onClick={() => dismiss(t.id)}>
          <Icon name={t.tone === "err" ? "warning" : t.tone === "ok" ? "check" : "info"} size={18} />
          <span>{t.text}</span>
        </button>
      ))}
    </div>
  );
}

/** Brücke der Android-App (android/), im Browser nicht vorhanden. */
const androidApp = () => (window as { MinePowerApp?: { postMessage(message: string): void } }).MinePowerApp;

/** Blatt „Mehr“: Schnellzugriff, die übrigen Seiten, Darstellung und Abmelden.
 *  Sprache und GitHub stehen in den Einstellungen. */
function MoreSheet({ open, onClose, items }: { open: boolean; onClose: () => void; items: NavItem[] }) {
  const { t } = useI18n();
  const { logout, user } = useAuth();
  return (
    <Sheet open={open} onClose={onClose} label={t("nav.more")} className="more-sheet" keep>
      <section className="sheet-quick" aria-label={t("home.quick")}>
        <h2 className="sheet-title">{t("home.quick")}</h2>
        <QuickBar live={open} />
      </section>
      <nav className="set-list" aria-label={t("nav.more")}>
        {[...items, WALL].map((n) => (
          <NavLink key={n.to} to={n.to} className="set-list-item sheet-item" onClick={onClose}>
            <span className="set-list-icon"><Icon name={n.icon} size={20} /></span>
            <span className="set-list-title">{t(`nav.${n.key}`)}</span>
            <Icon name="chevron" size={16} />
          </NavLink>
        ))}
      </nav>
      <div className="sheet-row">
        <ThemeButton />
        <button type="button" className="btn" onClick={() => { onClose(); void signOut(logout); }} title={user?.email}>
          <Icon name="power" size={18} /> {t("nav.logout")}
        </button>
        {androidApp() && (
          <button type="button" className="btn wide" onClick={() => { onClose(); androidApp()?.postMessage('{"type":"server"}'); }}>
            {t("nav.changeServer")}
          </button>
        )}
      </div>
      <p className="sheet-version">{t("shell.version", { version: APP_VERSION })}</p>
    </Sheet>
  );
}

/** Tab-Leiste und das Blatt „Mehr“. Eigene Komponente: Beim Öffnen rechnet
 *  React nur diese beiden neu, nicht den ganzen Rahmen. */
function PhoneNav() {
  const { t } = useI18n();
  const { pathname } = useLocation();
  const layout = useLayout();
  const [more, setMore] = useState(false);
  useEffect(() => { setMore(false); }, [pathname]);
  if (layout === "desktop") return null;
  const inBar = (n: NavItem) => n.tab === "all" || (n.tab === "tablet" && layout === "tablet");
  const rest = NAV.filter((n) => !inBar(n));
  return (
    <>
      <TabBar items={NAV.filter(inBar).map((n) => ({ to: n.to, icon: n.icon, label: t(`nav.${n.key}`) }))}
              label={t("nav.main")} moreLabel={t("nav.more")} moreOpen={more} onMore={() => setMore(true)}
              moreActive={rest.some((n) => pathname.startsWith(n.to))} />
      <MoreSheet open={more} onClose={() => setMore(false)} items={rest} />
    </>
  );
}

export function AppShell() {
  const { t, lang, setLang } = useI18n();
  const { user, logout } = useAuth();
  const connect = useLive((s) => s.connect);
  const disconnect = useLive((s) => s.disconnect);
  const connected = useLive((s) => s.connected);
  const stale = useLive((s) => s.stale);
  const { server, outdated } = useServerVersion();
  const location = useLocation();

  useEffect(() => {
    connect();
    void resyncPush();
    const stop = preloadCharts();
    return () => { stop(); disconnect(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Beim Seitenwechsel nach oben – sonst landet man auf einer neuen Seite
  // mitten im Inhalt, weil die alte weit nach unten gescrollt war.
  useEffect(() => {
    window.scrollTo({ top: 0 });
    holdUpdates(400);           // erst die neue Seite, dann neue Messwerte
  }, [location.pathname]);

  return (
    <div className="shell">
      <a className="skip-link" href="#main">{t("shell.skip")}</a>

      {/* Seitenleiste (breit) und Symbolleiste (Handy quer) – per CSS umgeschaltet */}
      <aside className="sidebar" aria-label={t("nav.main")}>
        <div className="brand">
          <Logo size={28} />
          <span className="brand-name">MinePower</span>
        </div>
        <nav className="side-nav">
          {NAV.map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}
                     className={({ isActive }) => `side-item ${isActive ? "active" : ""}`}
                     title={t(`nav.${n.key}`)}>
              {({ isActive }) => (
                <>
                  <Icon name={n.icon} size={21} filled={isActive} />
                  <span className="side-label">{t(`nav.${n.key}`)}</span>
                </>
              )}
            </NavLink>
          ))}
        </nav>
        <div className="side-foot">
          <LiveDot connected={connected} stale={stale} />
          <div className="side-tools">
            <ThemeButton compact />
            <button type="button" className="btn ghost icon" onClick={() => setLang(lang === "de" ? "en" : "de")}
                    title={t("shell.language")} aria-label={t("shell.language")}>
              <span className="lang-code">{lang.toUpperCase()}</span>
            </button>
            <NavLink to="/wall" className="btn ghost icon" title={t("nav.wall")} aria-label={t("nav.wall")}>
              <Icon name="fullscreen" size={18} />
            </NavLink>
            <button type="button" className="btn ghost icon" onClick={() => void signOut(logout)}
                    title={`${t("nav.logout")} (${user?.email ?? ""})`} aria-label={t("nav.logout")}>
              <Icon name="power" size={18} />
            </button>
          </div>
          <a className="side-link" href={GITHUB_URL} target="_blank" rel="noopener noreferrer"
             title={t("shell.github")} aria-label={t("shell.github")}>
            <Icon name="github" size={18} />
            <span className="side-label">{t("shell.github")}</span>
          </a>
          <span className="side-version">{APP_VERSION}</span>
        </div>
      </aside>

      <main id="main" className="main" tabIndex={-1}>
        {outdated && (
          <div className="banner info update-banner" role="status">
            <span className="banner-icon"><Icon name="refresh" size={18} /></span>
            <div className="banner-text">
              <strong>{t("shell.updateTitle")}</strong>
              <span>{t("shell.updateText", { version: server ?? "" })}</span>
            </div>
            <div className="banner-actions">
              <button type="button" className="btn primary" onClick={() => window.location.reload()}>
                {t("shell.reload")}
              </button>
            </div>
          </div>
        )}
        {!connected && (
          <div className="banner warn conn-banner" role="status">
            <span className="banner-icon"><Icon name="warning" size={18} /></span>
            <div className="banner-text">
              <strong>{t("shell.offline")}</strong>
              <span>{t("shell.offlineText")}</span>
            </div>
          </div>
        )}
        <Outlet />
      </main>

      <PhoneNav />
      <ConfirmHost />
      <UpdatePopup />
      <Toaster />
    </div>
  );
}
