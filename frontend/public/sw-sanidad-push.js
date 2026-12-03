/* Service Worker mínimo para avisos de Sanidad en el celular (TB09 · Web Push). */

self.addEventListener("push", (event) => {
  let data = { title: "La Herencia · Sanidad", body: "Tenés un aviso nuevo en el Tablero de Sanidad.", url: "/ganaderia/sanidad/tablero" };
  if (event.data) {
    try {
      const parsed = event.data.json();
      data = { ...data, ...parsed };
    } catch {
      data.body = event.data.text() || data.body;
    }
  }
  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      tag: data.tag || "sanidad-tablero",
      data: { url: data.url || "/ganaderia/sanidad/tablero" },
    })
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const destino = (event.notification.data && event.notification.data.url) || "/ganaderia/sanidad/tablero";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientes) => {
      for (const c of clientes) {
        if ("focus" in c && c.url.includes(destino)) return c.focus();
      }
      if (self.clients.openWindow) return self.clients.openWindow(destino);
    })
  );
});
