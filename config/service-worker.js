/* GRADIVO PUSH V2 */

self.addEventListener("install", event => {
    event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", event => {
    event.waitUntil(self.clients.claim());
});

self.addEventListener("push", event => {
    let data = {};

    try {
        data = event.data ? event.data.json() : {};
    } catch (error) {}

    data = data || {};

    event.waitUntil(
        self.registration.showNotification(
            data.title || "Gradivo",
            {
                body: data.body || "Пора заниматься английским!",
                icon: data.icon || "/static/grammar/pwa/icon-192.png",
                tag: data.tag || "gradivo-reminder",
                data: {url: "/learn/"}
            }
        )
    );
});

self.addEventListener("notificationclick", event => {
    event.notification.close();

    event.waitUntil((async () => {
        const target = new URL("/learn/", self.location.origin).href;

        const windows = await self.clients.matchAll({
            type: "window",
            includeUncontrolled: true
        });

        for (const client of windows) {
            if (client.url === target) {
                return client.focus();
            }
        }

        return self.clients.openWindow(target);
    })());
});
