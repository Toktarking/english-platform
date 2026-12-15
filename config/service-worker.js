/* GRADIVO PWA V1 */

self.addEventListener("install", (event) => {
    event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
    event.waitUntil(self.clients.claim());
});

// No offline caching.
// Learning pages always use the network.
