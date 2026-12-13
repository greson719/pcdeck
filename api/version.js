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
    versionCode: 281,
    versionName: "2.8.1",
    exeSize: "36.8 MB",
    apkSize: "920 KB",
    apkUrl: "https://getpcdeck.com/PCDeck.apk",
    websiteUrl: "https://getpcdeck.com",
    playStoreUrl: "",
    msStoreUrl: "https://apps.microsoft.com/detail/9P4BK16LBGLS",
    msStoreDirectUrl: "https://get.microsoft.com/installer/download/9P4BK16LBGLS",
    releaseNotes: "• Adaptive System Theme & Unified Design: Clean System Light/Dark UI paired with crisp Frutiger Aero & Pro previews\n• Rock-Solid Screen Mirroring: Eliminated stale desktop capture frames and TCP bufferbloat for smoother live output\n• Faster Wi-Fi Media & APK Transfers: Upgraded 256 KB streaming chunks, HTTP media fallback, and resumable APK verification\n• Refined Pro Upgrade Flow: Clear Free vs Pro capability table with 3-min Free Preview\n• Reliability Fixes: Resolved mobile browser HTTPS edge cases and startup stability hangs",
    minVersionCode: 1,
    publishedAt: "2026-12-14"
  });
}
