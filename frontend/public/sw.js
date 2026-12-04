/* PrepCompass service worker.
 * Cache only versioned static assets. Never cache authenticated API responses,
 * HTML pages, or user study data in this worker.
 */
const CACHE_PREFIX = "prepcompass-static-";
const CACHE_NAME = CACHE_PREFIX + "v1";
const STATIC_ASSETS = ["/icons/prepcompass.svg"];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(STATIC_ASSETS)));
});

self.addEventListener("activate", event => {
  event.waitUntil(
    caches.keys().then(keys => Promise.all(
      keys.filter(key => key.startsWith(CACHE_PREFIX) && key !== CACHE_NAME).map(key => caches.delete(key))
    )).then(() => self.clients.claim())
  );
});

self.addEventListener("message", event => {
  if (event.data?.type === "SKIP_WAITING") self.skipWaiting();
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/_next/data/")) return;
  if (url.pathname.startsWith("/_next/static/") || url.pathname.startsWith("/icons/")) {
    event.respondWith(
      caches.match(request).then(cached => cached || fetch(request).then(response => {
        if (response.ok) {
          const copy = response.clone();
          caches.open(CACHE_NAME).then(cache => cache.put(request, copy));
        }
        return response;
      }))
    );
  }
});


self.addEventListener("push", event => {
  let payload = {};
  try { payload = event.data ? event.data.json() : {}; } catch { payload = { body: event.data?.text() || "" }; }
  const title = payload.title || "PrepCompass update";
  const options = {
    body: payload.body || "You have a new preparation update.",
    icon: "/icons/prepcompass.svg",
    badge: "/icons/prepcompass.svg",
    data: { url: payload.url || "/notifications" },
    tag: payload.tag || "prepcompass-update"
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  const destination = event.notification.data?.url || "/notifications";
  const safe = destination.startsWith("/") ? new URL(destination,self.location.origin).href :
    (destination.startsWith("https://") ? destination : new URL("/notifications",self.location.origin).href);
  event.waitUntil(self.clients.matchAll({type:"window",includeUncontrolled:true}).then(clients => {
    for (const client of clients) {
      if (client.url.startsWith(self.location.origin) && "focus" in client) {
        client.navigate(safe);
        return client.focus();
      }
    }
    return self.clients.openWindow(safe);
  }));
});
