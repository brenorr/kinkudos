const DEFAULT_NOTIFICATION_TITLE = "KinKudos";
const DEFAULT_NOTIFICATION_BODY = "There is an update.";

self.addEventListener("install", () => {
  self.skipWaiting();
});

self.addEventListener("fetch", event => {
  const { request } = event;
  if (request.method !== "GET" || request.mode !== "navigate"
      || new URL(request.url).origin !== self.location.origin) return;
  // Always fetch authenticated pages from the network. The fallback is generic.
  event.respondWith(fetch(request, { cache: "no-store" }).catch(() => new Response(
    "{{ offline_document|escapejs }}",
    { status: 503, headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "no-store" } },
  )));
});

self.addEventListener("activate", event => {
  event.waitUntil(self.clients.claim());
});

function notifyOpenClients() {
  return self.clients.matchAll({ type: "window", includeUncontrolled: true }).then(windows =>
    Promise.all(
      windows.map(client =>
        Promise.resolve().then(() => client.postMessage({ type: "kinkudos-state-changed" })).catch(() => {})
      )
    )
  );
}

self.addEventListener("push", event => {
  let data = {
    title: DEFAULT_NOTIFICATION_TITLE,
    body: DEFAULT_NOTIFICATION_BODY,
    url: "{% url 'parent_dashboard' %}",
  };
  if (event.data) {
    try { data = { ...data, ...event.data.json() }; } catch (_) {}
  }
  event.waitUntil(
    Promise.all([
      self.registration.showNotification(data.title, {
        body: data.body,
        icon: "/static/icons/icon-192.png?v={{ app_version }}",
        badge: "/static/icons/badge-96.png?v={{ app_version }}",
        tag: data.tag || "family-app",
        data: { url: data.url }
      }),
      notifyOpenClients()
    ])
  );
});

self.addEventListener("notificationclick", event => {
  event.notification.close();
  event.waitUntil(openNotificationTarget(event.notification.data?.url));
});

async function openNotificationTarget(path) {
  const fallback = new URL("{% url 'parent_dashboard' %}", self.location.origin);
  const candidate = new URL(path || fallback.href, self.location.origin);
  const target = candidate.origin === self.location.origin ? candidate : fallback;
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
  const client = windows.find(window => {
    const current = new URL(window.url);
    return current.origin === target.origin && current.pathname === target.pathname
      && current.search === target.search;
  });
  if (client) {
    const destination = client.url === target.href ? client : await client.navigate(target.href).catch(() => null);
    if (destination) return destination.focus();
  }
  return self.clients.openWindow(target.href);
}
