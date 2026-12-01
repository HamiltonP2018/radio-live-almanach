// Service worker de la app instalada. No guarda nada en caché: el overlay siempre viene del bot.
// Si el bot no está corriendo, en vez del error de Chrome se ve un aviso que se reintenta solo.
const AVISO = `<!doctype html><html lang="es"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Radio Almanach</title>
<body style="margin:0;height:100vh;display:grid;place-items:center;background:#1B1F5E;color:#F6F7FF;font:700 20px sans-serif;text-align:center;padding:24px;box-sizing:border-box">
<div>No encuentro el bot en el PC.<br><br><span style="font-weight:400;font-size:16px">Arráncalo con <b>--red</b> y revisa que el celular esté en el mismo Wi-Fi.<br>Reintentando…</span></div>
<script>setTimeout(() => location.reload(), 3000)</script>
</body></html>`;

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', e => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate') return;
  e.respondWith(fetch(e.request).catch(() => new Response(AVISO, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })));
});
