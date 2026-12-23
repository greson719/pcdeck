export default function handler(req, res) {
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, OPTIONS');
  res.setHeader('Cache-Control', 'no-store, no-cache, must-revalidate, proxy-revalidate');

  if (req.method === 'OPTIONS') {
    return res.status(200).end();
  }

  const userAgent = req.headers['user-agent'] || 'unknown';
  const country = req.headers['x-vercel-ip-country'] || 'unknown';
  console.log(`[PCDeck Ping] Client: ${userAgent} | Country: ${country}`);

  return res.status(200).json({
    versionCode: 282,
    versionName: "2.8.2",
    exeSize: "40.9 MB",
    apkSize: "927 KB",
    apkUrl: "https://getpcdeck.com/PCDeck.apk",
    websiteUrl: "https://getpcdeck.com",
    playStoreUrl: "",
    msStoreUrl: "https://apps.microsoft.com/detail/9P4BK16LBGLS",
    msStoreDirectUrl: "https://get.microsoft.com/installer/download/9P4BK16LBGLS",
    releaseNotes: "• Smoother PC Audio Streaming: Instant first-tap playback on mobile HTTPS browsers, adaptive buffering, and automatic WebSocket retry\n• Cleaner Mic & Webcam Streams: Dedicated off-thread mic processing, automatic 44.1/48 kHz resampling, and smoother latest-frame camera capture\n• Faster Screen Mirroring & QR Connect: Reduced startup frame overhead, quicker handshake recovery, and automatic stale-socket cleanup\n• Improved HTTPS Mode: Built-in timeout detection with one-tap Retry or HTTP fallback\n• Stability & Reliability Fixes: Backgrounded Wi-Fi mode changes and improved audio engine restart safety",
    minVersionCode: 1,
    publishedAt: "2026-12-20"
  });
}
