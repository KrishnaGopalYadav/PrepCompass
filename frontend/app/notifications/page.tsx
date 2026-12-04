"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { BellRing, Check, ExternalLink } from "lucide-react";
import AppShell from "@/components/AppShell";
import { getCurrentUser, getNotifications, markNotificationRead, type AppNotification, type User } from "@/lib/api";

export default function NotificationsPage() {
  const router = useRouter();
  const [user,setUser] = useState<User|null>(null);
  const [items,setItems] = useState<AppNotification[]>([]);
  const [loading,setLoading] = useState(true);
  const [error,setError] = useState("");

  const refresh = useCallback(async () => {
    try {
      const result = await getNotifications(100);
      setItems(result.items);
      setError("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load notifications.");
    } finally { setLoading(false); }
  }, []);

  useEffect(() => {
    getCurrentUser().then(setUser).catch(() => router.replace("/login"));
    refresh();
  }, [refresh,router]);

  async function markRead(id:number) {
    try {
      await markNotificationRead(id);
      setItems(current => current.map(item => item.id === id ? {...item,read_at:new Date().toISOString()} : item));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update notification.");
    }
  }

  if (!user) return <main className="auth-loading">Loading notifications…</main>;

  return <AppShell userName={user.display_name} title="Notification inbox">
    <div className="pc-page-heading">
      <div><div className="pc-kicker">YOUR UPDATES</div><h1>Notification inbox</h1><p>Official exam notices, deadlines and preparation progress updates.</p></div>
      <button type="button" className="pc-notification-refresh" onClick={refresh}>Refresh</button>
    </div>
    {error && <p role="alert" className="pc-settings-note">{error}</p>}
    {loading ? <section className="pc-panel">Loading your notifications…</section> :
      items.length === 0 ? <section className="pc-panel pc-empty-state"><BellRing size={26}/><h2>No notifications yet</h2><p>Approved exam notices and study milestones will appear here.</p></section> :
      <div className="pc-notification-list">{items.map(item => <article key={item.id} className={"pc-panel pc-notification-card"+(item.read_at ? " is-read" : "")}>
        <div className="pc-notification-card-top"><span className="pc-kicker">{item.category.replace(/_/g," ")}</span><span>{new Date(item.created_at).toLocaleString()}</span></div>
        <h2>{item.title}</h2><p>{item.body}</p>
        <div className="pc-notification-deliveries">{(item.deliveries || []).map(delivery => <span key={delivery.channel}>{delivery.channel}: {delivery.status}{delivery.attempt_count ? ` · ${delivery.attempt_count} attempt(s)` : ""}{delivery.last_error ? ` · ${delivery.last_error}` : ""}</span>)}</div>
        <div className="pc-notification-actions">
          {item.source_url && <a href={item.source_url} target="_blank" rel="noreferrer">Open official source <ExternalLink size={14}/></a>}
          {!item.read_at && <button type="button" className="pc-notification-refresh" onClick={() => markRead(item.id)}><Check size={14}/> Mark as read</button>}
          {item.read_at && <span className="pc-settings-note">Read</span>}
        </div>
      </article>)}</div>}
  </AppShell>;
}
