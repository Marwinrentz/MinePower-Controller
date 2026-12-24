/** Schalter zwischen zwei Ansichten, mit gleitendem Feld (Übersicht und Wand). */
import { useI18n } from "../i18n";

export function ViewSwitch<V extends string>({ view, options, onChange }: {
  view: V; options: [{ value: V; label: string }, { value: V; label: string }]; onChange: (v: V) => void;
}) {
  const { t } = useI18n();
  return (
    <div className={`vsw ${view === options[1].value ? "second" : ""}`} role="radiogroup" aria-label={t("home.view")}>
      <span className="vsw-thumb" aria-hidden="true" />
      {options.map((o) => (
        <button key={o.value} type="button" role="radio" aria-checked={o.value === view} onClick={() => onChange(o.value)}>{o.label}</button>
      ))}
    </div>
  );
}
