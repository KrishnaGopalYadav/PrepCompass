"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BellRing, Clock3, Monitor, Moon, ShieldCheck, Sun, UserRound } from "lucide-react";
import AppShell from "@/components/AppShell";
import { useTheme, type Theme } from "@/components/ThemeProvider";
import {
  getCurrentUser, getNotificationPreferences, saveNotificationPreferences,
  type User, type NotificationPreferences,
} from "@/lib/api";

const exams = [
  ["upsc_cse","UPSC Civil Services Examination"],
  ["upsc_ifos","UPSC Indian Forest Service"],
  ["uppsc_pcs","UPPSC PCS"],
  ["uppsc_acf_rfo","UPPSC ACF / RFO"],
] as const;

export default function SettingsPage() {
  const router = useRouter();
  const { theme, setTheme } = useTheme();
  const [user, setUser] = useState<User | null>(null);
  const [prefs, setPrefs] = useState<NotificationPreferences | null>(null);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([getCurrentUser(), getNotificationPreferences()])
      .then(([account, preferences]) => { setUser(account); setPrefs(preferences); })
      .catch(() => router.replace("/login"));
  }, [router]);

  if (!user || !prefs) return <main className="auth-loading">Loading account settings…</main>;

  const choices: { value: Theme; label: string; description: string; icon: typeof Sun }[] = [
    { value: "light", label: "Light", description: "Bright surfaces and subtle borders", icon: Sun },
    { value: "dark", label: "Dark", description: "Low-glare surfaces for focused sessions", icon: Moon },
  ];

  function update<K extends keyof NotificationPreferences>(key: K, value: NotificationPreferences[K]) {
    setPrefs(current => current ? { ...current, [key]: value } : current);
  }

  async function save() {
    setSaving(true); setMessage(""); setError("");
    try {
      const result = await saveNotificationPreferences(prefs);
      setPrefs(result); setMessage("Notification preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save notification preferences.");
    } finally { setSaving(false); }
  }

  function toggleExam(id: string) {
    const selected = new Set(prefs.exam_ids);
    if (selected.has(id)) selected.delete(id); else selected.add(id);
    update("exam_ids", Array.from(selected));
  }

  function toggleReminder(day: number) {
    const selected = new Set(prefs.deadline_reminders);
    if (selected.has(day)) selected.delete(day); else selected.add(day);
    update("deadline_reminders", Array.from(selected).sort((a,b) => b-a));
  }

  return (
    <AppShell userName={user.display_name} title="Settings">
      <div className="pc-page-heading">
        <div><div className="pc-kicker">ACCOUNT & PREFERENCES</div><h1>Settings</h1><p>Manage your workspace, examination alerts and preparation updates.</p></div>
      </div>
      <div className="pc-settings-grid">
        <section className="pc-panel">
          <div className="pc-settings-heading"><span className="pc-action-icon"><Monitor size={19} /></span><div><h2>Appearance</h2><p>Choose how PrepCompass looks on this device.</p></div></div>
          <div className="pc-theme-choices" role="group" aria-label="Color theme">
            {choices.map(choice => {
              const Icon = choice.icon;
              const selected = theme === choice.value;
              return <button type="button" key={choice.value} className={"pc-theme-choice" + (selected ? " selected" : "")} onClick={() => setTheme(choice.value)} aria-pressed={selected}>
                <span className="pc-theme-choice-icon"><Icon size={19} /></span><span><b>{choice.label}</b><small>{choice.description}</small></span><span className="pc-theme-radio" aria-hidden="true">{selected ? "✓" : ""}</span>
              </button>;
            })}
          </div>
          <p className="pc-settings-note">Your theme preference is saved in this browser and applied across PrepCompass pages.</p>
        </section>

        <section className="pc-panel">
          <div className="pc-settings-heading"><span className="pc-action-icon"><BellRing size={19} /></span><div><h2>Notifications & reminders</h2><p>Choose which exam and study updates PrepCompass should prepare for you.</p></div></div>
          <div className="pc-account-detail"><span>IN-APP INBOX</span><b>Always on for your account</b></div>
          <div className="pc-account-detail">
            <span>PAUSE EXTERNAL NOTIFICATIONS</span>
            <label className="pc-notification-toggle"><input type="checkbox" checked={prefs.paused} onChange={e => update("paused",e.target.checked)} /> Pause email delivery</label>
          </div>
          <p className="pc-settings-note">The in-app inbox remains active while external delivery is paused.</p>
          <div className="pc-account-detail"><span>EMAIL DELIVERY</span>
            <label className="pc-notification-toggle"><input type="checkbox" checked={prefs.channels.email} onChange={e => update("channels",{...prefs.channels,email:e.target.checked})} /> Enable email alerts</label>
          </div>
          <p className="pc-settings-note">Email delivery requires SMTP settings on the PrepCompass server. No email is sent until that service is configured.</p>
          <div className="pc-account-detail"><span>SMS / WHATSAPP / PUSH</span><b>Provider and contact verification setup pending</b></div>
          <p className="pc-settings-note">SMS requires a verified phone number and messaging provider. WhatsApp requires Meta Business approval and templates. Browser/native push still needs subscription and VAPID setup.</p>

          <div className="pc-account-detail"><span>EXAM FILTER</span><b>Select the exams you want alerts for</b></div>
          <div className="pc-notification-options">
            {exams.map(([id,label]) => <label key={id}><input type="checkbox" checked={prefs.exam_ids.includes(id)} onChange={() => toggleExam(id)} /> {label}</label>)}
          </div>
          <p className="pc-settings-note">If no exam is selected here, alerts follow all exams in your preparation plan.</p>

          <div className="pc-account-detail"><span>DEADLINE REMINDERS</span><b>Notify before an official date</b></div>
          <div className="pc-notification-options horizontal">
            {[30,14,7,3,1].map(day => <label key={day}><input type="checkbox" checked={prefs.deadline_reminders.includes(day)} onChange={() => toggleReminder(day)} /> {day} days</label>)}
          </div>

          <div className="pc-account-detail"><span>PROGRESS REPORTS</span><b>Preparation summaries</b></div>
          <div className="pc-notification-options">
            <label><input type="checkbox" checked={prefs.daily_digest} onChange={e => update("daily_digest",e.target.checked)} /> Daily summary (preference saved; scheduled delivery pending)</label>
            <label><input type="checkbox" checked={prefs.weekly_digest} onChange={e => update("weekly_digest",e.target.checked)} /> Weekly progress report</label>
            <label><input type="checkbox" checked={prefs.monthly_digest} onChange={e => update("monthly_digest",e.target.checked)} /> Monthly progress report (scheduled delivery pending)</label>
          </div>

          <div className="pc-account-detail"><span><Clock3 size={14} /> QUIET HOURS</span><b>Pause non-urgent external delivery</b></div>
          <div className="pc-notification-options horizontal">
            <label>From <input aria-label="Quiet hours start" type="time" value={prefs.quiet_start} onChange={e => update("quiet_start",e.target.value)} /></label>
            <label>Until <input aria-label="Quiet hours end" type="time" value={prefs.quiet_end} onChange={e => update("quiet_end",e.target.value)} /></label>
          </div>
          {message && <p role="status" className="pc-settings-note">{message}</p>}
          {error && <p role="alert" className="pc-settings-note">{error}</p>}
          <button type="button" className="pc-notification-save" disabled={saving} onClick={save}>{saving ? "Saving…" : "Save notification preferences"}</button>
        </section>

        <section className="pc-panel">
          <div className="pc-settings-heading"><span className="pc-action-icon"><UserRound size={19} /></span><div><h2>Account profile</h2><p>Your signed-in account information.</p></div></div>
          <div className="pc-account-detail"><span>DISPLAY NAME</span><b>{user.display_name}</b></div>
          <div className="pc-account-detail"><span>EMAIL ADDRESS</span><b>{user.email}</b></div>
          <details className="pc-disclosure"><summary><span className="pc-disclosure-label"><ShieldCheck size={17} /> Privacy & local data</span></summary><div className="pc-disclosure-content">Study sessions, planner settings, diagnostics and notification preferences are associated with your account. Keep your device and database backups secure. External notification channels remain opt-in.</div></details>
        </section>
      </div>
    </AppShell>
  );
}
