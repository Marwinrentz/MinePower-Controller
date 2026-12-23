/** Einstellungen → Darstellung & Push: Mitteilungen für dieses Gerät. */
import { useEffect, useState } from "react";
import { ActionButton, Callout, Card, CardHead, ToggleRow } from "../../components/ui";
import { useI18n } from "../../i18n";
import { PUSH_TOPICS, leavePush, pushBlocker, readPush, savePush, testPush, type PushState, type PushTopic } from "../../lib/push";
import { toast } from "../../store/toast";

export function PushSettings() {
  const { t } = useI18n();
  const [blocker, setBlocker] = useState(pushBlocker);
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!blocker) readPush().then(setState).catch(() => setState({ subscribed: false, topics: [], quiet_night: true }));
  }, [blocker]);

  const run = async (work: () => Promise<PushState | void>) => {
    setBusy(true);
    try {
      const next = await work();
      if (next) setState(next);
    } catch (e) {
      setBlocker(pushBlocker());
      toast.err(e instanceof Error && e.message !== "denied" ? e.message : t("push.notAllowed"));
    } finally { setBusy(false); }
  };

  if (blocker) {
    return (
      <Card>
        <CardHead title={t("push.title")} />
        <Callout>{t(`push.blocked.${blocker}`)}</Callout>
      </Card>
    );
  }
  const on = state?.subscribed === true;
  const topics = state?.topics ?? [];
  const pick = (topic: PushTopic, want: boolean) =>
    void run(() => savePush(PUSH_TOPICS.filter((x) => (x === topic ? want : topics.includes(x))), state?.quiet_night ?? true));
  return (
    <Card className="push-card">
      <CardHead title={t("push.title")} />
      <ToggleRow label={t("push.device")} on={on} disabled={!state || busy}
                 help={busy && !on ? t("push.connecting") : undefined}
                 onChange={(want) => void run(async () => {
                   if (want) return savePush([...PUSH_TOPICS], true);
                   await leavePush();
                   return { subscribed: false, topics: [], quiet_night: true };
                 })} />
      {on && (
        <>
          {PUSH_TOPICS.map((x) => (
            <ToggleRow key={x} label={t(`push.topic.${x}`)} help={t(`push.help.${x}`)} on={topics.includes(x)} disabled={busy}
                       onChange={(want) => pick(x, want)} />
          ))}
          <ToggleRow label={t("push.quiet")} help={t("push.quietHelp")} on={state!.quiet_night} disabled={busy}
                     onChange={(want) => void run(() => savePush(topics, want))} />
          <ActionButton disabled={busy} onClick={() => void run(async () => { await testPush(); toast.ok(t("push.testSent")); })}>{t("push.test")}</ActionButton>
        </>
      )}
    </Card>
  );
}
