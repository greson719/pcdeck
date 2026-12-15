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
    versionCode: 280,
    versionName: "2.8.0",
    exeSize: "37.5 MB",
    apkSize: "983 KB",
    apkUrl: "https://getpcdeck.com/PCDeck.apk",
    websiteUrl: "https://getpcdeck.com",
    playStoreUrl: "",
    msStoreUrl: "https://apps.microsoft.com/detail/9P4BK16LBGLS",
    msStoreDirectUrl: "https://get.microsoft.com/installer/download/9P4BK16LBGLS",
    releaseNotes: "• High-Refresh Screen Mirroring: Optimized display pipeline with V-SYNC frame pacing and adaptive flow control\n• Responsive Touch Scrolling: Accelerated kinetic momentum and calibrated scroll sensitivity\n• Reliable File Transfers: Upgraded local network socket handling with intelligent auto-retry\n• Resilient Pro Licensing: Automatic lowercase UUID normalization and instant local Wi-Fi auto-unlock\n• Clean Multi-PC Switcher: Intelligent device deduplication for dynamic IP networks",
    minVersionCode: 1,
    publishedAt: "2026-11-07"
  });
}
