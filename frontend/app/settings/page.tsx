"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BellRing, Clock3, Monitor, Moon, ShieldCheck, Sun, UserRound } from "lucide-react";
import AppShell from "@/components/AppShell";
import { useTheme, type Theme } from "@/components/ThemeProvider";
import {
  getCurrentUser, getNotificationPreferences, saveNotificationPreferences,
  getNotificationContact, requestNotificationPhoneVerification, verifyNotificationPhone, saveNotificationContactConsent,
  getNotificationPushPublicKey, saveNotificationPushSubscription, removeNotificationPushSubscription,
  type User, type NotificationPreferences, type NotificationContact,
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
  const [contact,setContact] = useState<NotificationContact|null>(null);
  const [phone,setPhone] = useState("");
  const [otp,setOtp] = useState("");
  const [consentSms,setConsentSms] = useState(false);
  const [consentWhatsapp,setConsentWhatsapp] = useState(false);
  const [verificationSent,setVerificationSent] = useState(false);
  const [contactBusy,setContactBusy] = useState(false);
  const [pushBusy,setPushBusy] = useState(false);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([getCurrentUser(), getNotificationPreferences(), getNotificationContact()])
      .then(([account, preferences, notificationContact]) => { setUser(account); setPrefs(preferences); setContact(notificationContact); setPhone(notificationContact.phone_e164); setConsentSms(notificationContact.consent_sms); setConsentWhatsapp(notificationContact.consent_whatsapp); })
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

  function vapidKeyBytes(value:string):Uint8Array {
    const padding="=".repeat((4-value.length%4)%4);
    const base64=(value+padding).replace(/-/g,"+").replace(/_/g,"/");
    const raw=window.atob(base64);
    return Uint8Array.from(Array.from(raw).map(char => char.charCodeAt(0)));
  }

  async function enableBrowserPush() {
    setPushBusy(true); setMessage(""); setError("");
    try {
      if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
        throw new Error("This browser does not support web push notifications.");
      }
      const permission=await Notification.requestPermission();
      if (permission!=="granted") throw new Error("Allow browser notifications to enable push alerts.");
      const {public_key}=await getNotificationPushPublicKey();
      const registration=await navigator.serviceWorker.register("/sw.js",{scope:"/"});
      const subscription=await registration.pushManager.subscribe({
        userVisibleOnly:true,
        applicationServerKey:vapidKeyBytes(public_key) as BufferSource
      });
      const json=subscription.toJSON();
      if (!json.endpoint || !json.keys?.p256dh || !json.keys?.auth) throw new Error("Browser returned an incomplete push subscription.");
      await saveNotificationPushSubscription({endpoint:json.endpoint,keys:{p256dh:json.keys.p256dh,auth:json.keys.auth}});
      const updated=await saveNotificationPreferences({...prefs!,channels:{...prefs!.channels,push:true}});
      setPrefs(updated);
      setMessage("Browser push notifications enabled on this device.");
    } catch(err) { setError(err instanceof Error ? err.message : "Could not enable browser push."); }
    finally { setPushBusy(false); }
  }

  async function disableBrowserPush() {
    setPushBusy(true); setMessage(""); setError("");
    try {
      const registration=await navigator.serviceWorker.getRegistration("/");
      const subscription=await registration?.pushManager.getSubscription();
      if (subscription) {
        await removeNotificationPushSubscription(subscription.endpoint);
        await subscription.unsubscribe();
      }
      const updated=await saveNotificationPreferences({...prefs!,channels:{...prefs!.channels,push:false}});
      setPrefs(updated);
      setMessage("Browser push notifications disabled on this device.");
    } catch(err) { setError(err instanceof Error ? err.message : "Could not disable browser push."); }
    finally { setPushBusy(false); }
  }

  async function requestPhoneCode() {
    setContactBusy(true); setMessage(""); setError("");
    try {
      const result=await requestNotificationPhoneVerification({phone_e164:phone,consent_sms:consentSms,consent_whatsapp:consentWhatsapp});
      setVerificationSent(true);
      setMessage(`Verification code sent. It expires in ${Math.round(result.expires_in_seconds/60)} minutes.`);
    } catch(err) { setError(err instanceof Error ? err.message : "Could not send verification code."); }
    finally { setContactBusy(false); }
  }

  async function saveMessagingConsent() {
    setContactBusy(true); setMessage(""); setError("");
    try {
      const updated=await saveNotificationContactConsent({consent_sms:consentSms,consent_whatsapp:consentWhatsapp});
      setContact(updated);
      if (prefs) setPrefs({...prefs,channels:{...prefs.channels,
        sms:consentSms ? prefs.channels.sms : false,
        whatsapp:consentWhatsapp ? prefs.channels.whatsapp : false}});
      setMessage("Messaging consent preferences updated. Withdrawn channels have been disabled.");
    } catch(err) { setError(err instanceof Error ? err.message : "Could not update messaging consent."); }
    finally { setContactBusy(false); }
  }

  async function confirmPhoneCode() {
    setContactBusy(true); setMessage(""); setError("");
    try {
      const result=await verifyNotificationPhone(otp);
      setContact(result); setPhone(result.phone_e164); setVerificationSent(false); setOtp("");
      setMessage("Phone number verified. You can now enable the messaging channels for which you gave consent.");
    } catch(err) { setError(err instanceof Error ? err.message : "Phone verification failed."); }
    finally { setContactBusy(false); }
  }

  async function save() {
    if (!prefs) return;
    setSaving(true); setMessage(""); setError("");
    try {
      const result = await saveNotificationPreferences(prefs);
      setPrefs(result); setMessage("Notification preferences saved.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save notification preferences.");
    } finally { setSaving(false); }
  }

  function toggleExam(id: string) {
    if (!prefs) return;
    const selected = new Set(prefs.exam_ids);
    if (selected.has(id)) selected.delete(id); else selected.add(id);
    update("exam_ids", Array.from(selected));
  }

  function toggleReminder(day: number) {
    if (!prefs) return;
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
          <div className="pc-account-detail"><span>VERIFIED PHONE NUMBER</span><b>{contact?.phone_verified_at ? `Verified: ${contact.phone_e164}` : "Verification required for SMS / WhatsApp"}</b></div>
          <div className="pc-notification-options">
            <label>Phone number in international format <input type="tel" value={phone} onChange={e => setPhone(e.target.value)} placeholder="+919876543210" /></label>
            <label><input type="checkbox" checked={consentSms} onChange={e => setConsentSms(e.target.checked)} /> I consent to receive PrepCompass service notifications by SMS</label>
            <label><input type="checkbox" checked={consentWhatsapp} onChange={e => setConsentWhatsapp(e.target.checked)} /> I consent to receive PrepCompass service notifications by WhatsApp</label>
            <button type="button" className="pc-notification-refresh" disabled={contactBusy || !consentSms || !phone} onClick={requestPhoneCode}>{contactBusy ? "Please wait…" : "Send verification code"}</button>
            {contact?.phone_verified_at && <button type="button" className="pc-notification-refresh" disabled={contactBusy} onClick={saveMessagingConsent}>Save messaging consent</button>}
            {verificationSent && <><label>Six-digit verification code <input inputMode="numeric" maxLength={6} value={otp} onChange={e => setOtp(e.target.value.replace(/\D/g,"").slice(0,6))} placeholder="000000" /></label><button type="button" className="pc-notification-refresh" disabled={contactBusy || otp.length!==6} onClick={confirmPhoneCode}>Verify phone number</button></>}
          </div>
          <div className="pc-account-detail"><span>SMS DELIVERY</span><label className="pc-notification-toggle"><input type="checkbox" checked={prefs.channels.sms} disabled={!contact?.phone_verified_at || !contact.consent_sms} onChange={e => update("channels",{...prefs.channels,sms:e.target.checked})} /> Enable SMS alerts</label></div>
          <div className="pc-account-detail"><span>WHATSAPP DELIVERY</span><label className="pc-notification-toggle"><input type="checkbox" checked={prefs.channels.whatsapp} disabled={!contact?.phone_verified_at || !contact.consent_whatsapp} onChange={e => update("channels",{...prefs.channels,whatsapp:e.target.checked})} /> Enable WhatsApp alerts</label></div>
          <p className="pc-settings-note">SMS requires Twilio credentials. WhatsApp requires Meta Business approval, an approved template and credentials. Browser push can be enabled below after server VAPID setup. Native Android/iOS push still needs FCM/APNs integration.</p>
          <div className="pc-account-detail"><span>BROWSER PUSH NOTIFICATIONS</span><b>{prefs.channels.push ? "Enabled for this browser" : "Optional device-level alerts"}</b></div>
          <p className="pc-settings-note">Browser push requires HTTPS (or localhost), permission from your browser and server VAPID keys. Each browser must subscribe separately.</p>
          <button type="button" className="pc-notification-refresh" disabled={pushBusy} onClick={prefs.channels.push ? disableBrowserPush : enableBrowserPush}>{pushBusy ? "Please wait…" : prefs.channels.push ? "Disable browser push" : "Enable browser push on this device"}</button>
          <div className="pc-account-detail"><span>NATIVE ANDROID / IOS PUSH</span><b>FCM / APNs integration pending</b></div>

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
            <label><input type="checkbox" checked={prefs.daily_digest} onChange={e => update("daily_digest",e.target.checked)} /> Daily preparation summary</label>
            <label><input type="checkbox" checked={prefs.weekly_digest} onChange={e => update("weekly_digest",e.target.checked)} /> Weekly progress report</label>
            <label><input type="checkbox" checked={prefs.monthly_digest} onChange={e => update("monthly_digest",e.target.checked)} /> Monthly preparation report</label>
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
