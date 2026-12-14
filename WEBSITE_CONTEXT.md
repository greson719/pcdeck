# PCDeck — Website Architecture & Web Context

> [!IMPORTANT]
> **MANDATORY REFERENCE FOR WEBSITE & LANDING PAGE WORK**:
> This document details the complete architecture, design tokens, routing rules, SEO standards, conversion mechanics, and verification protocols for the PCDeck public website hosted on Vercel at production domain (`https://getpcdeck.com/`) with permanent 308 legacy edge redirects from `https://pcdeck.vercel.app/`.

---

## 1. Hosting, Deployment & Mirror Architecture

- **Hosting Platform**: Vercel Serverless / Static Hosting.
- **Repository Structure & Production Mirror**:
  - Root directory contains deployment files (`index.html`, `guide.css`, `va.js`, `/es/`, `/pt/`, guides).
  - `website/` contains the mirror and build artifacts (`website/index.html`, `website/guide.css`, `website/PROJECT_CONTEXT.md`, etc.).
  - **Synchronization Invariant**: Changes made to web pages must be reflected across both deployment root and the `website/` directory.
- **Total Monitored Pages**: **62 HTML documents** covering:
  - Homepage (`/`, `/index.html`).
  - Multilingual portals (`/es/`, `/pt/`).
  - Dedicated OS & architecture download pages (`/download/`, `/download/windows/`, `/download/android/`, `/download/linux/`).
  - High-traffic technical guides (`/use-pc-without-mouse/`, `/connect-pc-to-pc-wifi/`, `/browser-pc-remote/`, `/control-linux-pc-from-phone/`, `/guides/`, etc.).
  - Diagnostics & tooling (`/analytics-console/`, `/connect`).
- **Routing Configuration (`vercel.json`)**:
  - `"trailingSlash": true`: Prevents 308 redirect loops between slash and non-slash canonical URLs.
  - Custom headers configured for MIME types, caching headers, and direct binary downloads (`.exe`, `.apk`, `.msix`).

---

## 2. Design System & Cyber-Neon Glassmorphism

- **Core Color Tokens (CSS Variables)**:
  - Background Canvas: `--bg: #07090e;` (Deep obsidian dark background).
  - Panel / Cards: `--paper: #0c1017;` / `--panel: #111722;` (Subtle elevated surfaces).
  - Primary Accent / Glow: `--signal: #1b44d8;` / `--accent: #00f0ff;` (Electric cyan & cobalt).
  - Foreground Text: `--fg: #e2e8f0;` / `--ink: #f8fafc;` (Crisp readable high-contrast typography).
  - Muted Text: `--muted: #94a3b8;` (Secondary metadata, instructions, and timestamps).
  - Grid Lines & Borders: `--grid: rgba(255, 255, 255, 0.08);` / `--line: #1e293b;`.
- **Typography**:
  - Headings: `var(--font-display)` (`Outfit`, sans-serif, 700/800 weight).
  - Code & Checksums: `var(--font-mono)` (`JetBrains Mono`, monospace).
  - Body: `var(--font-body)` (`Inter`, system-ui, sans-serif).
- **Responsive Grid Invariant**:
  - Card grids (`repeat(auto-fit, minmax(..., 1fr))`) must **never** hardcode `minmax` minimum width greater than `280px`.
  - Ensures clean rendering without horizontal overflow on narrow mobile screens (320px–360px).

---

## 3. Navigation Architecture & DOM Isolation Standards

- **Top Navigation Bar (`header.top`)**:
  - Sticky/fixed header with backdrop blur: `backdrop-filter: blur(12px)`.
  - Mobile Menu Toggle: `#nav-toggle` button with `#mobile-menu` slide-out drawer. Every page containing `header.top` must implement the toggle listener script.
- **DOM Isolation Invariant (No Nesting Inside Modals)**:
  - Modal backdrops with `position: fixed; inset: 0; opacity: 0; pointer-events: none;` (such as `#emergency-guide-modal`) must **never** encapsulate sibling sections.
  - Active page sections (such as `#download`, `#community`, `#faq`) must reside as direct children of `<main>`.
  - Modals must be placed outside `<main>` directly above `<footer>` or `</body>`.
- **Smooth-Scroll Navigation Handler (`scrollToTarget`)**:
  - Navigation anchors (`a[href="#download"]`, `a[href="#download-cards"]`, `a[href="#community"]`) use smooth scrolling.
  - Dynamically offsets fixed navbar height: `target.getBoundingClientRect().top + window.pageYOffset - navH - 8`.
  - Automatically handles deep-links on page load via `window.location.hash`.

---

## 4. Above-the-Fold Download Conversion Standard

- **Direct Anchor to Action Cards (`#download-cards`)**:
  - Hero and top navigation "Download" buttons point directly to `#download-cards`.
  - Action buttons (`Download PCDeck.exe` and `Download PCDeck.apk`) are centered above the fold upon arrival.
- **Compact Header Spacing**:
  - The `#download` section header maintains tight vertical padding (`padding: 36px 0 20px`).
  - Eliminates excessive dead space so users on laptops, monitors, tablets, and phones immediately see the download buttons.
- **Instant Golden 3-Step Flow**:
  1. Download & launch `PCDeck.exe` on Windows (zero drivers or setup).
  2. Scan the QR code with phone camera.
  3. Instant control over local Wi-Fi.
- **Strict 3-Card Layout Invariant (`#download-cards`)**:
  - The download cards grid must **strictly** contain exactly 3 primary action cards:
    1. **Windows Card (`#card-exe`)**: Primary glowing standalone executable (`PCDeck.exe`).
    2. **Android Card (`#card-apk`)**: Direct APK download (`PCDeck.apk`).
    3. **Linux Card (`#card-linux`)**: 1-line curl launcher script (`run_linux.sh`).
  - **Absolute Prohibition on 4th Offline ZIP Bundle (`PCDeck_Package.zip`)**:
    - `PCDeck.exe` already embeds `PCDeck.apk` directly and serves it to mobile devices over local LAN at `GET /PCDeck.apk` upon scanning the pairing QR code.
    - Never add `PCDeck_Package.zip` back to `#download-cards` or subpages. It caused confusion, layout clutter, and release bloat.
  - **Windows 2-Option Distribution Model & Prohibition on Setup Installers**:
    - Windows distribution is strictly governed by a 2-option model:
      1. **Microsoft Store (`PCDeck.msix` / Store Direct Web Installer)**: Default for installed usage. Auto-updating, signed with verified Microsoft publisher trust, and zero SmartScreen friction.
      2. **Standalone Portable (`PCDeck.exe`)**: For users seeking a zero-install binary that runs immediately from anywhere.
    - **Permanent Discontinuation of `PCDeck-Setup.exe`**: Inno Setup (`ISCC.exe` / `PCDeck_Setup.iss`) is permanently retired. Never add `PCDeck-Setup.exe` or traditional Win32 installer downloads back to the website.

---

## 5. Community, Suggestions & Direct Feedback Section (`#community`)

- **Location**: Direct child of `<main>` preceding `</main>`, styled with `scroll-margin-top: 74px;`.
- **Direct Support Channels**:
  - **Official Reddit Feedback Thread**: Community bug tracking, questions, and feature requests.
  - **1-Click Clipboard Email Copy**:
    - Copies `gresonparichha719@gmail.com` via `navigator.clipboard.writeText()`.
    - Shows dynamic visual confirmation toast (`✔ Copied to Clipboard!`).
    - Graceful fallback opens `mailto:gresonparichha719@gmail.com?subject=[PCDeck]%20Feedback`.
  - **Web Gmail Link**: Direct web compose URL for users without desktop mail clients.
- **Android WebView Compatibility**:
  - Native `MainActivity.java` intercepts `mailto:` and `reddit.com` URLs to open native device apps instead of throwing WebView navigation errors.

---

## 6. Technical Guides & Readability (Anti-Wall-of-Text Standard)

- **Scannable Visuals Invariant**:
  - Guides must never present unbroken walls of continuous prose.
  - Every technical guide must embed high-resolution product screenshots and diagrams:
    - `hero-suite.png`: Complete PCDeck ecosystem overview.
    - `qr-pairing.png`: Local Wi-Fi pairing and QR code scan demonstration.
    - `trackpad-phone.png`: Phone trackpad with multi-touch gestures and buttons.
    - `screen-stream.png`: Real-time PC screen streaming with floating toolbar.
    - `file-transfer.png`: High-speed local LAN file transfer interface.
  - Formatted using semantic `<figure class="guide-figure">` with dark borders, rounded corners (`border-radius: 10px`), and descriptive `<figcaption>`.
- **30-Second Rapid Connection Checklist**:
  - Every guide features a prominent boxed checklist (`.guide-quickstart-card`):
    1. **Download & Launch**: Run `PCDeck.exe` on Windows or 1-line script on Linux.
    2. **Same Local Wi-Fi**: Connect PC and phone to the same router or hotspot.
    3. **Scan QR Code**: Open phone camera to scan screen QR code.
    4. **Instant Control**: Immediate trackpad, keyboard, and screen mirror.

---

## 7. Search Engine Optimization (SEO) & Semantic Quality

- **Seobility Critical Error Prevention**:
  - Strictly avoid empty bold/strong tags (`<b></b>`, `<strong></strong>`) for layout shapes or monitor stand graphics.
  - All visual elements must use semantic `<span>` with CSS classes or pseudo-elements.
- **Meta Title & Description Bounds**:
  - Titles: Strictly **50–64 characters** (Bing & Google compliant).
  - Descriptions: Strictly **140–155 characters**.
- **Structured Data Standards**:
  - Guide templates include JSON-LD schemas (`TechArticle`, `HowTo`, `BreadcrumbList`, `FAQPage`).
  - Hash anchors (`#step-1`..`#step-4`) must match actual DOM IDs.
- **Multilingual Standards**:
  - Localized hubs: Spanish (`/es/`) and Portuguese (`/pt/`).
  - Bidirectional `<link rel="alternate" hreflang="..." href="...">` tags covering `en`, `es`, `pt`, and `x-default`.
- **Search Engine Indexing & IndexNow**:
  - Key: `2b967b3e45cd4a0cafab08e647e1fc47` (accessible at `/2b967b3e45cd4a0cafab08e647e1fc47.txt`).
  - Automated CI/CD ping pipeline via `.github/workflows/indexnow.yml` on HTML/sitemap changes.

---

## 8. Web Analytics & Conversion Event Tracking Pipeline (`va.js`)

- **Universal Script**: Included on all 62 HTML documents via `<script defer src="/va.js"></script>`.
- **Search Engine Bot & Crawler Preservation**:
  - Automated bot & headless scraper detection (`isBotEnvironment()`) excludes automated crawlers from analytics without interfering with SEO indexing.
- **Owner Self-Visit Exclusion**:
  - Multi-tier exclusion preventing testing traffic from skewing analytics:
    1. 10-Year Cookie: `pcdeck_analytics_optout=1`.
    2. LocalStorage: `pcdeck_analytics_optout = '1'`.
    3. URL Param: `?admin=1`, `?dev=1`, `?owner=1`, `?notrack=1` registers exclusion automatically.
    4. Management Console: `/analytics-console/` or `/ignore-my-visit/`.
    5. Footer Toggle: `#btn-analytics-toggle` displaying real-time status (`🛡️ Analytics: Excluded` or `Active`).
- **Automated Custom Event Dispatching (`window.va('event', ...)`)**:
  - Automatically intercepts interactive clicks across all pages and dispatches custom events to Vercel Web Analytics:
    1. `download_windows_msstore`: Primary Windows channel. Intercepts `get.microsoft.com`, `apps.microsoft.com`, `9p4bk16lbgls`, `ms-windows-store:`, and text containing `"MS Store"` / `"Microsoft Store"`.
    2. `download_windows_exe`: Secondary standalone `.exe` channel. Intercepts `pcdeck.exe`, `/download/windows`, and `"standalone .exe"`.
    3. `download_windows`: Universal aggregate event fired whenever either Windows channel is triggered.
    4. `download_android`: Intercepts `pcdeck.apk`, `/download/android`, and `"download apk"`.
    5. `download_linux`: Intercepts `run_linux.sh`, `install.sh`, `/download/linux`, and `"linux setup"`.
    6. `open_web_remote`: Intercepts `/connect/`, `/browser-pc-remote/`, and `"web remote"`.
    7. `mobile_bridge_email`: Intercepts `mailto:` links pre-filling PC download URLs for mobile visitors.
    8. `mobile_bridge_copy`: Intercepts 1-click clipboard copy of desktop download links on mobile.
    9. `guide_click`: Tracks technical guide readership and category engagement.
- **Direct Download Page Handlers**:
  - `/download/windows/index.html` and `/download/android/index.html` use `window.va('event', { name: ... })` (strictly avoiding deprecated/unsupported `va('track', ...)`).

---

## 9. Verification & Automated Quality Assurance

Run before committing any web changes:
```powershell
python tools/verify_website.py
```
**Verification Checklist**:
- [x] All 62 HTML files contain `<meta name="viewport">`.
- [x] Headers contain mobile menu toggles and script handlers.
- [x] Exact balance of `<header>`, `<main>`, and `<footer>` tags across all files.
- [x] `guide.css` and `index.html` define all required CSS design tokens.
- [x] Zero CSS grid minmax definitions with hardcoded widths exceeding 280px.
- [x] Root deployment files and `website/` mirror remain in 100% bit-for-bit parity.

---

## 10. Ground-Truth Acquisition & Funnel Performance (First 16 Days: Sep 23 – Oct 08, 2026)

To avoid erroneous optimization assumptions, all web decisions must align with verified telemetry across all 3 primary consoles:

### A. Microsoft Partner Center (Windows Store & MSIX Direct Installer — Published Sep 23, 2026)
- **First 16 Days Installs**: **86 successful installations** (15 complete telemetry days, ~5.73/day average; recent velocity **6.8–7.0 installs/day**).
- **Store Page Views**: **205 views**.
- **Store Conversion Rate**: **41.95%** (Industry standard for desktop utilities is 15–20%).
- **Install Success Rate**: **100.0%** (zero package deployment failures across all 86 installs).
- **Runtime Engagement**: **50 Monthly Active Devices (MAD - Opt-in)** across **77 active sessions** (~1.54 sessions/device).
- **User-Initiated Uninstalls**: **Only 2 uninstalls** out of 86 (**97.7% retention rate**).
- **Stickiness (DAD / MAD)**: **16.69%** (exceeds 8–12% standard desktop utility benchmark).
- **Technical Stability**: Crash-free stability patch prepared in v2.7.4.0.
- **Top Geographic Distribution**: India (19 active devices, 38%), France (7, 14%), United States (4, 8%), Japan (2, 4%), Sierra Leone (3), Qatar (1), Dominican Republic (2).

### B. Google Search Console (Organic Web Performance — Aug 25 – Oct 16, 2026)
- **Consolidated Telemetry**: **90 total clicks**, **2,140 impressions**, **4.21% average CTR**.
- **Sandbox Graduation & Traffic Scaling**: Average position surged from Page 6 (Pos 55–63) in August to consistent **Page 1 (Pos 4.2–8.5)** by mid-October. Daily velocity climbed from 0–1 clicks/day in August to sustained **4–9 clicks/day** in October (peak: 9 clicks, 80 impressions at Pos 4.2 on Oct 15).
- **Mobile Rank Super-Weapon**: Mobile searchers rank at **Position 6.33 with 5.66% CTR** (636 impressions, 36 clicks), outperforming Desktop (Pos 33.92, 1,479 impressions, 54 clicks) due to high mobile-intent queries ("control PC from phone").
- **Star Landing Page (`/browser-pc-remote/`)**: Primary traffic generator driving **58 clicks (64.4% of site traffic)**, 415 impressions, **13.98% CTR**, and Position 6.90. Confirms dominant product-market fit for zero-install browser remote queries.
- **Top Converting Queries**: `pcdeck` (brand: 6 clicks, Pos 5.08), `from browser` (Pos 1.0, 100% CTR), `online` (Pos 2.0), `without any software` (Pos 2.0), `free` (Pos 3.0).
- **High-Volume Search Clusters**:
  - `/control-linux-pc-from-phone/`: 513 impressions at **Position 7.08** (Page 1). Title and meta description streamlined to 57/148 chars with Steam Deck desktop mode targeting.
  - `/use-pc-without-mouse/`: 851 impressions (highest impression footprint on site) indexing over 100+ broken mouse / emergency keyboard navigation queries.
- **Top Click Geographies**: India (12 clicks, 216 imp), United States (10 clicks, 539 imp), Brazil (6 clicks, 12.8% CTR), Indonesia (5 clicks, 9.8% CTR).

### C. Bing Webmaster Tools (Windows Edge Searchers)
- **Desktop Search Growth**: Sustained volume of **50 to 71 impressions/day** with steady daily clicks (up to 10% CTR).
- **High Intent**: 100% desktop Windows users using default Microsoft Edge / Windows Search, directly driving primary MSIX Web Installer downloads.

---

## 11. Pro Monetization, Aesthetic Themes & Payment Strategy

### A. Value Proposition & Transparent Pricing
- **Model**: Single lifetime purchase ($3.99 one-time). No subscriptions, no ads, no cloud lock-in.
- **Payment Provider**: Dodo Payments (`dodopayments.com`) providing merchant-of-record compliance, localized currency checkout, and automatic coupon support.
- **Regional Purchasing Power Parity (PPP)**: The app intelligently detects non-Western markets via native Win32 GeoID checks to display fair regional pricing at checkout while preserving standard $3.99 baseline in top Western markets (US, UK, DE, FR, JP).

### B. Aesthetic Themes as Viral Conversion Driver
- Themes serve as a visual status symbol and emotional hook for power users, converting casual users to Pro without paywalling core hardware trackpad/mouse utility.
- 8 Pure CSS Themes: Cyber Cyan (Free Default), Frutiger Aero (Pro), Y2K Chrome (Pro), CRT Phosphor (Pro), Synthwave (Pro), Solar Gold (Pro), Matrix Lime (Pro), OLED Pure Dark (Pro).
- Zero external image assets or tacky emojis: 100% responsive, high-performance CSS glassmorphism, hardware scanlines, and tactile styling.

### C. Developer Testing & Promo Protocols
- **Local Dev Testing (100% Free)**: Use `python server/license_manager.py --activate-local-dev` to bind an authentic HMAC-SHA256 license to local HWID for complete offline testing.
- **Full Cloud Gateway Testing**: Use Dodo Payments 100% discount promo codes (e.g. `PCDECK100`) to test the real customer checkout flow, key generation, and cloud license verification without incurring credit card charges.

---

## 12. Strategic Marketing Roadmap, Custom Domain Protocol & Video Funnel Invariants

### A. Custom Domain Prerequisite (Strict Invariant)
- **Invariant**: Secure the custom domain (e.g. `pcdeck.app`, `usepcdeck.com`, `pcdeck.net`) **BEFORE** executing external backlink campaigns or launching YouTube promotion.
- **Rationale**:
  1. *Prevents Google 301 Re-indexing Dip*: Shifting accumulated search volume from `.vercel.app` &rarr; custom domain triggers a 2–4 week ranking and traffic fluctuation.
  2. *Permanent Backlink Equity*: External directory listings permanently anchor the developer URL; securing the custom domain first guarantees 100% of directory backlink authority transfers directly to the owned domain.
  3. *Brand Perception*: Professional custom domains convert significantly higher than free subdomains.

### B. Directory Submission Targets (Post-Domain Priority)
- **Softpedia (DA 85)**: Fast editorial review, verified malware scan, provides the authoritative "100% CLEAN" safety badge.
- **Uptodown (DA 88)**: Massive global audience (strong in Europe and LATAM), zero-fee developer portal, hosts both Windows `.exe` and Android `.apk`.
- **Softonic (DA 92)**: High-authority editorial backlink to boost Google Page 1 ranking.
- **FileHorse / MajorGeeks (DA 75–80)**: Exposure to desktop utility and power-user IT communities.

### C. YouTube Shorts & Mobile Frictionless Funnel Standard
- **Zero Raw Store Links on Mobile**: Never place raw Microsoft Store deep links (`ms-windows-store:...` or `apps.microsoft.com/...`) as the sole link in mobile video descriptions or pinned comments (90%+ of Shorts viewers are on smartphones where Windows Store links trigger OS incompatibility errors and instant drop-offs).
- **Frictionless Bridge Routing**: Video links must route to `https://pcdeck.vercel.app/` (or future custom domain `/download/`), leveraging the native Mobile-to-PC Bridge:
  - *Mobile Viewers*: Immediately access the Android APK or instant browser remote (`/browser-pc-remote/`) plus 1-tap "Email link to PC" / "Copy PC link" for when they reach their desktop.
  - *Desktop Viewers*: Automatically served the official Microsoft Store Direct Web Installer button above the fold.
- **High-Converting Video Formats**:
  - *Problem/Solution Short (30–45s)*: "Mouse broke mid-game / mid-work &rarr; turned phone into 0-lag PC trackpad over Wi-Fi (zero ads, 100% offline)."
  - *Evergreen Search Guide (2–3m)*: "How to stream PC audio to phone headphones over Wi-Fi without Bluetooth or cables."

---

## 13. Production Release v2.7.6 & Store Update Management

- **Release Highlights (v2.7.6.0)**:
  - **Multi-PC Switcher**: Instant switching between multiple computers from Settings in 1 tap with zero UI clutter on single-PC setups.
  - **MachineGuid Licensing**: 100% immune to Wi-Fi/MAC randomization, VPN toggles, and network churn.
  - **Offline Migration Engine**: Migrates legacy v2.7.5 activations in 0.001s without server pings.
  - **Download Stream Resiliency**: Eliminated 1.14 KB chunked truncation on first-time APK downloads via middleware streaming exemption.
  - **Desktop Window Version Label**: Added version indicator (`self.version_lbl`) at the bottom-right of the desktop server control panel.
  - **Active Binary Checksums (v2.7.6.0)**:
    - `PCDeck.exe`: `38,655,319 bytes` | SHA256: `42552AABE95BA5D278849F461B37727378F52B072A221DF4A93F0A6E9BE9AC8C`
    - `PCDeck.apk`: `998,228 bytes` | SHA256: `CE5280580976A0CB3A98CD9A596902398C1141BAB6C23F1E0076AF1AFFF1A7EC`
    - `PCDeck_Store_Upload.msix`: `40,738,378 bytes` | SHA256: `A0B95D731B744C186701D19383603BA52A7F5DFBB1A022189842B7A7C4136EC9`

---

## 14. Commercial & Conversion Telemetry (Updated October 20, 2026)
- **Microsoft Store**: 155 acquisitions, 375 page views, 41.33% conversion, 100% install success rate.
- **Vercel Analytics**: 158 weekly unique visitors (+84% WoW), 234 page views (+77% WoW), peak 34 daily visitors.
- **Search Console & Bing**: >4,000 combined impressions, 143 organic search clicks.
- **Dodo Payments Revenue**: 8 Pro license keys sold ($31.92 Gross Volume), $18.74 available payout balance (threshold: $50 USD).

---

## 15. Custom Domain Launch: getpcdeck.com (October 22, 2026)

- **Domain**: `getpcdeck.com` (Official Primary Canonical)
- **Secondary / Redirect**: `www.getpcdeck.com` (`308 Permanent Redirect` -> `https://getpcdeck.com/`)
- **Legacy Fallback**: `pcdeck.vercel.app` (Preserved as active production alias)
- **Registrar & Nameservers**: Hostinger (`apollo.dns-parking.com`, `athena.dns-parking.com`)
- **DNS Records**:
  - `A @ 216.198.79.1` (TTL 300)
  - `CNAME www getpcdeck.com` (TTL 300)
  - `TXT @ google-site-verification=9GdXotk3owSHTyICyxvvEFWIx9WU-XTtAYuBFL6InRc` (TTL 14400)
- **Verification Telemetry**:
  - `https://getpcdeck.com` $\implies$ HTTP 200 OK (Vercel Edge, SSL Active)
  - `http://getpcdeck.com` $\implies$ HTTP 308 Permanent Redirect to HTTPS
  - `https://www.getpcdeck.com` $\implies$ HTTP 308 Permanent Redirect to `https://getpcdeck.com/`
- **Global Codebase & Canonical Migration**:
  - 122 files migrated (all 66 HTML pages, OpenGraph, JSON-LD schemas, breadcrumbs, `sitemap.xml`, `robots.txt`, `llms.txt`, `api/version.js`).
  - Android App Links: `android_app/AndroidManifest.xml` configured with `getpcdeck.com` & `www.getpcdeck.com`.
  - Binaries rebuilt & signed: `PCDeck.apk` (974.8 KB) and standalone `PCDeck.exe` (36.9 MB).
- **Search Engine Discovery**:
  - **IndexNow / Bing**: 32 URLs submitted and accepted (`HTTP 200 OK` / `HTTP 202 Accepted`).
  - **Google Search Console**: Verified domain ownership via DNS TXT. `sitemap.xml` submitted with status **`Success`** (29+ discovered URLs).

---

## 16. Dedicated Transparent Pricing Page (/pricing/)

- **Canonical URL**: `https://getpcdeck.com/pricing/` (HTTP 200 OK live verified).
- **Design Philosophy**:
  - Clean, high-density side-by-side comparison.
  - Zero AI slop, zero generic emojis, built on `guide.css` design tokens.
- **Tiers**:
  - **PCDeck Core ($0 Free Forever)**: Multi-touch trackpad, virtual keyboard & numpad, 30 FPS screen mirroring, PC audio streaming, webcam, mic, file transfer, standard gamepad.
  - **PCDeck Pro ($3.99 One-Time Lifetime)**: 60/120 FPS high-refresh mirroring, custom HUD keymapper, uncapped gigabit Wi-Fi file transfers, neon chroma themes.
- **Checkout Link**: Dodo Payments integration (`https://checkout.dodopayments.com/buy/pdt_0Np7oiRe7Art1gb9IAx8K?quantity=1&redirect_url=https://getpcdeck.com`).
- **Structured Data**: JSON-LD `Product` with multi-tier `Offer` schemas (`Free Software` + `One-time Lifetime License`), `BreadcrumbList`, and `FAQPage`.
- **Sync**: Files present in both `pricing/index.html` and `website/pricing/index.html`.

---

## 17. High-Authority Backlink Pipeline & Directory Status (Domain Authority)

- **Microsoft Partner Center (DA 99)**: Official Store listing submission updated with `Website: https://getpcdeck.com` and `Privacy Policy: https://getpcdeck.com/privacy_policy.html`.
- **GitHub Repository (DA 96)**: `homepageUrl` set to `https://getpcdeck.com`.
- **SaaSHub (DA 75)**:
  - Product listing live and verified: `https://www.saashub.com/getpcdeck` (HTTP 200 OK; `/pcdeck` returns 404).
  - Backlink to `https://getpcdeck.com` active on page.
  - Categories: `Remote Desktop`, `Utilities`, `OS & Utilities`, `Remote PC Access`, `Remote Control`, `Multi Monitor`, `Productivity`, `Office & Productivity`.
  - Competitor associations: Remote Mouse, Unified Remote, Monect, KDE Connect, AudioRelay, DroidCam, Spacedesk, AnyDesk, Microsoft Remote Desktop, Splashtop, LogMeIn, Macro Deck, TouchPortal, Deckboard, MATRIC.
  - Pricing synced: Freemium ($0 Free Option / $3.99 One-off Pro Option linking to `https://getpcdeck.com/pricing/`).
  - Status: Verification passed, listing live, product in review queue for featured placement.
- **AlternativeTo (DA 80+)**: Submission in review queue (Day 26).
- **Next Directory Targets**: SourceForge (DA 93), Softpedia (DA 88), Product Hunt (DA 90).

---

## 18. Post-Domain Traffic Telemetry & Viral Distribution Protocol (October 22, 2026)

### A. Vercel Analytics Telemetry (First 24 Hours Post-Launch)
- **Consolidated Traffic**: 77 visitors (+221%), 115 page views (+238%).
- **Forensic Traffic Breakdown**:
  - **Real Organic Humans**: ~8 direct search engine clicks (Google: 7, Bing: 1) during the active window, maintaining steady 25–33 real human daily baseline (Oct 21: 33 real humans).
  - **Automated Verification Surge (Spike of 23 at 6pm–7pm)**: 69 visits with empty referrers representing automated IndexNow engine crawlers (Bing, Yandex), Vercel 18-region Edge SSL validation probes, Google DNS verification bots, and SaaSHub scrapers.
- **New Domain Initial Traction**: `getpcdeck.com` processed 17 live sessions within initial deployment hours while `pcdeck.vercel.app` handled 61 legacy sessions seamlessly via 308 redirects.
- **Conversion Intent**: `checkout.dodopayments.com` recorded in referrers, confirming active customer funnel navigation to the Pro checkout.

### B. Distribution Strategic Decision: Skip Softpedia, Prioritize Microsoft Store & Video
- **Softpedia Exemption**: Discontinued standalone `.exe` mirror submission to prevent ongoing binary maintenance overhead. Official Windows distribution remains strictly anchored to the **Microsoft Store (`.msix`)** for maximum user trust and zero SmartScreen friction, with `PCDeck.exe` as the secondary portable alternative.
- **Viral Video Showcase Plan (Scheduled for Tomorrow)**:
  - Video format: 20–30s fast-paced physical demo (Hook: broken mouse $\rightarrow$ instant zero-lag phone trackpad, 2-finger scroll, PC audio loopback to phone earbuds, instant QR pairing).
  - Launch targets: `r/SideProject`, `r/windows`, `r/pcmasterrace`, YouTube Shorts, TikTok.
  - Destination link: Strictly `https://getpcdeck.com` (with fallback to Microsoft Store).

---

## 19. Production Release v2.7.9.0 & Store Submission 10 (November 4, 2026)
- **Store Submission**: Submission 10 generated with package identity `GresonParichha.PCDeck_2.7.9.0_X64_`.
- **System Synchronization**: Aligned across `version.json` (Code `279`), `server/main.py`, `server/gui.py`, `static/app.js`, `android_app/AndroidManifest.xml`, and website mirrors.
- **Active Binary Checksums (v2.7.9.0)**:
  - `PCDeck.exe`: `37.5 MB`
  - `PCDeck.apk`: `986.8 KB` (SHA256: `A54ADE60B7ABC50F7CD4C13F75BE8D44BF5A61FA24513B653CD62F9280DC93A3`)
  - `dist/PCDeck_Store_Upload.msix`: `39.45 MB` (SHA256: `EB4D4B08AC1A4E0D750B4F70D6089E635801A47EEC95FCBD44D9317E8785EDF3`)

---

## 20. Production Release v2.8.0.0 & Store Submission 11 (November 7, 2026)
- **Store Submission**: Submission 11 generated with package identity `GresonParichha.PCDeck_2.8.0.0_X64_`.
- **System Synchronization**: Aligned across `version.json` (Code `280`), `server/main.py`, `server/gui.py`, `static/app.js`, `android_app/AndroidManifest.xml`, and website mirrors.
- **High-Contrast Theme Restoration**: Re-established clean cool-paper `#eef0f3` design tokens, fixing button contrast and text readability.
- **Active Binary Checksums (v2.8.0.0)**:
  - `PCDeck.exe`: `37.5 MB` (SHA256: `8FD1C04BF7765A054031B84076BB3B1FAF418F2FB00ECC64E7E435413CECCC60`)
  - `PCDeck.apk`: `986.8 KB` (SHA256: `C8C55F246CCC4C7B052D73BD6E8341D76F7C38EE983DAD4F26772739D2233D00`)
  - `PCDeck.aab`: `980.6 KB` (SHA256: `D02EDCAA263EA88340BBC1C1416D7001128FA6A3B6F52CB5D4C83F3685A82DE5`)
  - `dist/PCDeck_Store_Upload.msix`: `39.45 MB` (SHA256: `A72B6D6F1A62A56F010D19C6E8C63349AA7C6924D8968F43CA8A95B26C27AD84`)

---

## 21. Cross-Session Analytics Integrations & Ground-Truth Snapshot (November 29, 2026)

### A. Persistent Agent Access Setup (All Sessions)
- **Vercel MCP (`vercel-plugin_vercel`)**: Authenticated to team `greson719s-projects` (`team_rqb1BPywBfH8hYAfhjDPH1B4`), project `pcdeck` (`prj_FCIpHo3pPW4vezGlRerZUBExNiIK`). Always pass `teamId: "team_rqb1BPywBfH8hYAfhjDPH1B4"` when calling `aggregate_pageviews`, `count_pageviews`, `list_deployments`, or `list_project_domains`.
- **Bing Webmaster Tools API**: Read-only API key stored in gitignored `.env` (`BING_WEBMASTER_API_KEY`). Query `https://ssl.bing.com/webmaster/api.svc/json/*` (`GetUserSites`, `GetRankAndTrafficStats`, `GetCrawlStats`, `GetFeeds`) for `https://getpcdeck.com/` without browser CAPTCHAs. Keep `.github/workflows/indexnow.yml` strictly scoped to changed sitemap URLs only.
- **GitHub CLI (`gh`)**: Authenticated via Windows keyring (`greson719`); repo `homepageUrl` is `https://getpcdeck.com`.
- **Microsoft Partner Center & Google Search Console**: Authenticated in the Antigravity built-in browser profile (`partner.microsoft.com` Store ID `9P4BK16LBGLS`, `search.google.com/search-console` property `https://getpcdeck.com/`). Browser sessions persist across restarts until Microsoft/Google auth cookies or MFA expire.

### B. Microsoft Partner Center Telemetry (Oct 30 – Nov 27, 2026 | Last 1 Month)
- **Volume & Conversion**: `672` Store page views, `252` acquisitions/installs, `37.50%` conversion rate, `99.60%` install success rate (`1` failure on Nov 17; `11` user aborts).
- **Top Markets**: India (`38`, `15.08%`), United States (`33`, `13.1%`), Brazil (`13`, `5.16%`), United Kingdom (`11`, `4.37%`), Germany (`10`, `3.97%`), France (`10`, `3.97%`), Poland (`8`, `3.17%`).
- **Store Campaign Attribution**: `site_hero` (`15` installs), `site_guides` (`5` installs), `site_download` (`2` installs).
- **Store Properties (Submission 11, Nov 7)**: Website `https://getpcdeck.com` and Privacy Policy `https://getpcdeck.com/privacy_policy.html` verified active.

### C. Google Search Console Telemetry (`https://getpcdeck.com/` | 3 Months through Nov 27, 2026)
- **Search Performance**: `192` clicks, `3,190` (`3.19K`) impressions, `6%` avg CTR, `11.2` avg position (`0` manual actions, `0` security issues).
- **Top Queries**: `pcdeck` (`67` clicks, `164` impr), `pc deck` (`1` click, `23` impr), `remote mouse web` (`1` click, `5` impr).
- **Top Pages**: `/` (`96` clicks, `390` impr), `/browser-pc-remote/` (`25` clicks, `241` impr), `/use-phone-as-mouse/` (`13` clicks, `332` impr), `/control-linux-pc-from-phone/` (`8` clicks, `407` impr), `/use-phone-as-keyboard/` (`8` clicks, `182` impr).
- **Indexing (`11/23/26`)**: `32` indexed, `18` not indexed (`15` Discovered - currently not indexed: `/connect-pc-to-pc-wifi/`, `/connect/`, `/download/windows/`, `/use-iphone-as-webcam-windows/` + `de/es/fr/pt`, `/use-pc-without-mouse/` `de/fr/pt/hi`, `/use-pc-without-internet/`, `/use-pc-without-keyboard/`, `/privacy_policy.html`; `2` Crawled - currently not indexed: `/de/pricing/`, `/es/pricing/`; `1` Blocked by robots.txt: `/run_linux.sh`). Live URL Inspection (`Nov 29`): `/de/pricing/` & `/es/pricing/` now indexed on Google, and **`REQUEST INDEXING` submitted (`9` URLs)** for `/download/windows/`, `/use-iphone-as-webcam-windows/`, `/use-pc-without-keyboard/`, `/use-pc-without-internet/`, `/connect-pc-to-pc-wifi/`, `/guides/`, `/features/`, `/de/pricing/`, `/es/pricing/`. Sitemap `/sitemap.xml`: `Success`, `49` discovered URLs (last read `Nov 27, 2026`).
- **External Links**: `59` total (`microsoft.com`: `49`, `sitewiki.org`: `7`, `saashub.com`: `2`, `reddit.com`: `1`), `211` internal links.

### D. Bing Webmaster Tools & Vercel Analytics Recovery Snapshot (Nov 27 – Nov 29, 2026)
- **Bing Recovery**: After dropping to `0` impressions during Nov 12–26, resubmitting `/sitemap.xml` (`49` URLs, `Success`), requesting indexing on canonical URLs, and filing support ticket `REQ00439818` on Nov 27 restored live indexing (`site:getpcdeck.com`: `27` results; branded search `#1` with `"Some results have been removed"` cleared; Nov 27 search impressions: `11` across `7` keywords at avg position `7.27`; Nov 27–28 crawl: `22` and `20` pages with `0` errors).
- **Remaining Bing Items**: `Warning: 1` (`run_linux.sh` indexed while blocked by `robots.txt`), `5` excluded non-trailing-slash URLs under guidelines review, and the domain-level backlink recommendation (`"Your site lacks inbound links from high-quality domains"`).
- **Backlink Submission Constraint (Nov 29, 2026)**: Android app is NOT yet published on Google Play Store (direct APK only). Hold any directory or listing that requires a Google Play Store link AND **hold Product Hunt (`producthunt.com`, account `@greson_parichha` signed in) until Google Play Store is published**; prioritize Web, Windows, Microsoft Store, Linux, and GitHub-compatible directories.
- **Directory & Backlink Pipeline Status (Nov 29, 2026)**:
  - **GitHub (`greson719/pcdeck`)**: `12` repository topics added, `greson719` profile `blog` (`https://getpcdeck.com/`) + `bio` updated live; Winget PR `microsoft/winget-pkgs#479089` (`2.7.8.0`) passed all 10 validation checks + CLA (awaiting moderator merge).
  - **SaaSHub**: Live at `https://www.saashub.com/getpcdeck` (`Officially verified`, links to `https://getpcdeck.com/`).
  - **AlternativeTo**: Pending listing (`https://alternativeto.net/software/pcdeck/about/`) and profile bio updated from `pcdeck.vercel.app` to `https://getpcdeck.com/` + `Freemium` (still in free Normal queue).
  - **SourceForge**: Skipped (`PCDeck` is Proprietary Freemium; SourceForge requires an OSI open-source license).
  - **SnapFiles**: Submitted via `Suggest Software` (`https://www.snapfiles.com/feedback/send_feedback.php`).
  - **Softonic Publishing Center**: Created `PCDeck` org (`https://getpcdeck.com/`), uploaded `icon-1024.png`, 5x `1920x1080` screenshots, and `PCDeck.exe` (`2.8.0`); submitted and confirmed **`UNDER REVIEW`**.
  - **Uptodown Developers Console**: Created `PCDeck` Windows draft (`1000981323`, `https://getpcdeck.com/`, `Freemium`, `icon-512.png`, 5x `1920x1080` screenshots, `PCDeck.exe` `2.8.0`); submitted and confirmed **`PENDING REVISION`**.
  - **FileHorse**: Submitted Windows program listing via `/contact/` (`Email sent. Thank you for contacting us!`).
  - **DEV Community (`dev.to`)**: Profile Website URL set to `https://getpcdeck.com/` and published live engineering article (`https://dev.to/greson_parichha_de21491a1/how-i-built-a-zero-app-local-wi-fi-pc-trackpad-120-fps-screen-mirror-in-python-27p1`).
  - **Hashnode (`@getpcdeck` / `pcdeck.hashnode.dev`)**: Profile Website URL set to `https://getpcdeck.com/` and published live engineering article (`https://pcdeck.hashnode.dev/engineering-a-low-latency-local-wi-fi-pc-trackpad-screen-mirror-over-websockets`).
  - **YouTube (`@getpcdeck`)**: Channel branded (`PCDeck`, logo, banner, bio, `https://getpcdeck.com/` link) and Episode 01 Short live (`https://youtube.com/shorts/mkR2HLMN6AU`); Episode 02 held for dual-device real screen recording.
  - **Instagram (`@getpcdeck`)**: Business (`Software`) account created at `https://www.instagram.com/getpcdeck/` (`PCDeck | Phone to PC Mouse & Files`), avatar (`pcdeck_channel_logo_1024.png`) + Bio set (`https://getpcdeck.com/` bio link to be added via Instagram mobile app -> Edit profile -> Links); `build_ig_reel01.py` updated (`top:1570px` safe captions), `pcdeck_ig_reel01.mp4` rebuilt, and **Reel 01 published live** (`https://www.instagram.com/getpcdeck/reel/DgU5hvoxoVl/`).
  - **Uneed (`uneed.best`)**: Free waiting-line submission (`82641`) scheduled for `July 30, 2027`; public launch page live at `https://www.uneed.best/tool/pcdeck` (Freemium, links `https://getpcdeck.com/`).
  - **LO4D (`lo4d.com`)**: Submitted Windows `v2.8.0` Freemium listing via `/corp/contact` (confirmation: `"Thank you for reaching out to us"`).
  - **MajorGeeks**: Sent Windows `v2.8.0` submission email to `mgnews@majorgeeks.com` from `gresonparichha719@gmail.com` (`New Windows Utility Submission: PCDeck v2.8.0 (Freemium)`).
  - **Peerlist (`@gresonpa719`)**: Profile live (`https://peerlist.io/gresonpa719`, Website `https://getpcdeck.com/`) and full PCDeck project page published live (`https://peerlist.io/gresonpa719/project/pcdeck`); weekly Launchpad queue gated behind Peerlist Workplace or Government ID verification.
  - **Skipped Directories (`Nov 29`)**: **Fazier** (free tier enforces reciprocal embed badge on `getpcdeck.com` + `3` comments + `DR > 0`), **DevHunt** (dev-tools-only policy, Cloudflare Turnstile, `nofollow` free), **MicroLaunch** (`$39+` paid-only).
- **Vercel Analytics (`Nov 20 – Nov 29`)**: `Nov 22–28` baseline `24–49` visitors/day (`33–67` views); **`Nov 29` spiked to `54` visitors / `94` pageviews** (`Android` `15`/`37` views, `iOS` `7`/`19`, `Windows` `23`/`29`; top countries `US` `14`, `EG` `5`, `GB` `3`; top `Nov 28–29` paths `/` `53`, `/connect` `10`, `/download` `6`, `/download/android` `5`; referrers `Nov 28–29`: Direct `""` `62`, `google.com` `17`, `bing.com` `5`, `gemini.google.com` `2`, `duckduckgo.com` `1`, `m.facebook.com` `1`). Use UTM query params on future YouTube pinned comments & IG bio/stories since direct/mobile visits strip referrers.
- **Next Session Handoff Queue (For Next Account / Tomorrow)**:
  1. **YouTube Ep 02 & IG Reel 02:** User to supply real dual-device (phone + PC screen) screen recordings for editing and upload (`?utm_source=youtube&utm_medium=shorts&utm_campaign=ep02`).
  2. **Instagram Mobile App (Manual):** Add `https://getpcdeck.com/?utm_source=instagram&utm_medium=bio` to `@getpcdeck` bio Links + share Reel 01 (`DgU5hvoxoVl`) to Story with Link sticker.
  3. **GSC Remaining Localized URLs:** Request indexing (under GSC `/u/1/`) for `/de|es|fr|pt/use-iphone-as-webcam-windows/`, `/de|fr|pt|hi/use-pc-without-mouse/`, `/connect/`, and `/privacy_policy.html`.
  4. **Social / Publishing:** Reddit (`Old_Boysenberry_4008` in `r/windows`, `r/software`, `r/SideProject`), Medium article linking `https://getpcdeck.com/`, and verify `betalist.com/submissions/new` `"Paste your website"` tab (free vs paid).
  5. **Held Until Google Play Store Live:** Product Hunt launch (`@greson_parichha`) + adding Play Store links to AlternativeTo, SaaSHub, Uptodown, Softonic, Uneed, LO4D, Peerlist.
  6. **Commit `d69f283` Deployed Live (`Nov 29`):** Fixed `Organization.sameAs` JSON-LD (`saashub.com/getpcdeck` + social/directory profiles) and added internal links on `/guides/` + `/features/` to `/tools/touchpad-test/`, `/tools/webcam-test/`, `/tools/mic-test/`, and `/download/windows/`.

---

## 22. November 30, 2026 Audit Fixes, GitHub `v2.8.0` Release & French (`fr-FR`) Store Queue

### A. Shipped Code, Release & Search Console Updates (`Nov 30, 2026`)
- **Commits Deployed (`6e45c1b`, `07cf084`, `4268f0c`):**
  - Removed last `"zero input lag"` string on `/features/`, updated `/wifi-mouse-alternative/`, unified 21 subpage footers (`app offline vs. optional site analytics`), and de-duplicated all 4 competitor comparison pages (`monect`, `remote-mouse`, `unified-remote`, `wifi-mouse`) with unique walkthroughs, scenarios, and `"When [Competitor] Is Still the Better Choice"` sections.
  - De-bloated `/` homepage (`#emergency-solutions` converted to concise guide cards, `#setup` converted to first-run Wi-Fi/firewall checklist), added visible `github.com/greson719/pcdeck` links on `/` and `/download/`, added 4 GitHub topics (`remote-control`, `windows-remote`, `wayland`, `control-surface`), and updated `README.md` with `winget install 9P4BK16LBGLS --source msstore` (live; `microsoft/winget-pkgs#479089` still `OPEN` awaiting moderator merge).
- **GitHub `v2.8.0` Release Published (`Latest`):** Uploaded `PCDeck.exe` (`38,756,175` bytes, SHA-256 `113dcfc6dc3963fd367377249e3a72ade4253113107ae6a3820e70cc66a76093`), `PCDeck.apk` (`1,014,612` bytes, SHA-256 `a2f7793d1c8c2f2c8413a21f8835f1ecad8dd6103760d5989b73341e4defe4dc`), and `SHA256SUMS.txt`. Live `/PCDeck.exe` and `/PCDeck.apk` redirects on `https://getpcdeck.com` verified byte-for-byte against `v2.8.0`.
- **Google Search Console (`Nov 30`):** `Request indexing` succeeded for `/wifi-mouse-alternative/`, `/features/`, `/security/` before hitting rolling 24h quota at `/download/android/`. **Remaining 6 URLs queued for next window:** `/download/android/`, `/use-phone-as-mouse/`, `/monect-alternative/`, `/remote-mouse-alternative/`, `/unified-remote-alternative/`, `/`. Confirmed `/control-linux-pc-from-phone/` `-57%` Overview alert was a lagging `Nov 17–23` impression dip that already recovered to `18–26/day` on `Nov 25–28` (`URL is on Google`, `0` errors).
- **Microsoft Partner Center (`9P4BK16LBGLS`):** **Submission 12** (`1152921505702550641`) created and submitted **`In certification`** (`Packages` untouched at `2.8.0.0`): updated English description from `"with zero driver installation"` to `"with optional ViGEmBus driver for Xbox gamepad emulation"`; confirmed `"ensure zero lag or frame drops"` was already removed in Submission 11.

### B. Standing Rule: Auto-Add French (`fr-FR`) on Next Partner Center Submission (`Submission 13+`)
- **Action Trigger:** Whenever opening **Submission 13** (either after Submission 12 publishes or on the next `.msix` release), automatically add **French (`fr-FR`)** under `Store listings -> Manage languages` in Partner Center (`9P4BK16LBGLS`) using the verified `v2.8.0`-aligned copy below (and keep `en-US`, `de-DE`, and `fr-FR` updated together on all future releases):
  - **Product Name:** `PCDeck`
  - **Short Description:**
    `Transformez votre smartphone en pavé tactile sans fil, clavier mécanique et écran pour votre PC. 100% hors ligne, faible latence locale (3-8ms), sans cloud ni compte.`
  - **Full Description:**
    ```text
    Transformez votre smartphone ou tablette en pavé tactile sans fil, clavier mécanique et écran miroir pour votre PC Windows.

    100% hors ligne, sans cloud, sans compte et sans télémétrie. Connectez votre iPhone, iPad ou appareil Android instantanément via votre Wi-Fi local ou point d'accès mobile - sans connexion Internet requise.

    Points forts :
    - Télécommande Web instantanée : Fonctionne directement dans Safari et Chrome sans téléchargement d'application.
    - Faible latence locale (3-8ms) : Défilement fluide, clic par tapotement et contrôle gestuel précis.
    - Écran & Audio en direct : Miroir de votre écran PC (30 FPS gratuit, 60/120 FPS avec Pro à 3,99 $ en paiement unique) et diffusion du son PC directement sur vos écouteurs.
    - Webcam, Micro & Manette : Utilisez votre smartphone comme webcam HD et micro sans fil, ou comme manette virtuelle (pilote ViGEmBus optionnel uniquement pour l'émulation manette Xbox).
    - 100% Privé : Vos données restent strictement confinées à votre réseau local.
    ```
  - **Product Features (6 Bullet Points):**
    1. `Pavé tactile sans fil multi-touch avec défilement fluide`
    2. `Clavier virtuel avec pavé numérique et commandes multimédia`
    3. `Miroir d'écran PC (30 FPS gratuit, 60/120 FPS en version Pro)`
    4. `Streaming audio PC direct vers les écouteurs de votre téléphone`
    5. `Webcam HD, microphone sans fil et manette virtuelle pour PC`
    6. `100% Hors ligne et privé : Aucun compte, aucun serveur cloud`
  - **Search Terms (7 Keywords):**
    `Pave tactile`, `Souris a distance`, `Souris sans fil`, `Clavier sans fil`, `Ecran miroir PC`, `Webcam sans fil`, `Microphone PC`
  - **What's New (v2.8.0 Baseline — update per release):**
    ```text
    - Miroir d'écran haute fréquence avec synchronisation V-SYNC et contrôle adaptatif
    - Défilement tactile calibré avec inertie fluide
    - Transferts de fichiers Wi-Fi locaux fiabilisés avec reprise automatique
    - Activation Pro locale instantanée et sélecteur multi-PC simplifié
    ```

---

## 23. November 30, 2026 (Night) Session State: GSC Queue Done, Dec 1 Video Drops Scheduled & Cross-Account Handoff

### A. Completed Marketing, Tooling & Indexing Work (`Nov 30, 2026`)
- **Google Search Console (`getpcdeck.com`):** All 9 priority indexing URLs queued successfully across the session once rolling quota reset (`/` + `/wifi-mouse-alternative/` + `/features/` + `/security/` + `/download/android/` + `/use-phone-as-mouse/` + `/monect-alternative/` + `/remote-mouse-alternative/` + `/unified-remote-alternative/`).
- **AlternativeTo (`alternativeto.net`):** Listing submission/update remains in platform waiting/moderation period; re-check later before adding backlinks or Play Store links.
- **Local Recording Stack:** OBS Studio `33.0.3` installed on Windows 11 for future screen captures; raw recordings stored in `recordings/` (`2026-11-30 20-01-44.mp4` 1280x720 60fps PC + `Recording_20261130_200106.mp4` 1080x2400 VFR mobile).
- **Custom Studio Hardware Assets & Video Pipeline (`marketing/youtube_channel/scripts/build_real_demo.py`):**
  - Generated light-mode studio hardware bodies (`pc_monitor_body` + `phone_body`) composited over Ep 01's warm daylight desk backdrop with `-f rawvideo` streaming and stderr logged to files (avoiding `stderr=PIPE` deadlocks).
  - **VFR Mobile-to-PC Latency Sync:** Mobile captures (`Recording_20261130_200106.mp4`) are VFR (~14.13 fps). Always pass sample-accurate `pre = max(0, t0 - 5.0)` `-ss pre -i src -ss (t0 - pre)` with `-vf fps=60`; measured exact sync offset `t_mob = t_pc + 17.33s`.
  - **Short Pacing & Zoom Rules (User-Confirmed):** Keep Shorts tight (~`13.5–15s`), zero zoom on mobile screen (`1.0x`), use fast snappy `0.22s` PC punch-in zooms only on key UI interactions (never slow drifts), rotate phone silently (`0.42s`) once live screen mirroring starts (do NOT say "rotate your phone"), and end with clear search CTA (`"Search PCDeck and click the first link, or check the pinned comment."` on YouTube; `"Search PCDeck or tap the link in bio to try it free."` on Instagram — never say `"pinned comment"` on Instagram to avoid Meta originality suppression).
  - **Kokoro TTS Pronunciation & Pacing Rules:** Spell `"get P C deck dot com"` if spoken cleanly, avoid spaced `"Windows P C"` (causes awkward pause — use `"Turn any phone into a Windows mouse and keyboard"` or `"Windows computer"`), and always avoid ambiguous `"live"` (`/lɪv/` vs `/laɪv/` — use `"real time"` in TTS). Always verify rendered frames + `.wav` audio via `read_file` before declaring a render done.

### B. Scheduled Launches for Tuesday, December 1, 2026 (IST)
1. **YouTube Short — Episode 02 (`@getpcdeck` Studio) — SCHEDULED:**
   - **URL / ID:** `https://youtube.com/shorts/KLg0P5Q4cNU` (`KLg0P5Q4cNU`)
   - **Scheduled Time:** **Tue Dec 1, 2026 at 8:00 PM IST (`20:00` GMT+0530)**
   - **Asset & Cover:** `marketing/youtube_channel/shorts/ep02_real_dual_device/pcdeck_ep02_short.mp4` (`14.37s`, `60fps`) + `pcdeck_ep02_cover_1080x1920.png` (`PHONE AS A PC MOUSE` high-CTR light-mode cover).
   - **Checks & Metadata:** Checks complete (no issues); Title `Turn Any Phone Into a Wireless PC Mouse & Keyboard (Free) #windows #pc`; Audience `No, it's not Made for Kids`; Category `Science and technology`; full SEO description & tags in `marketing/youtube_channel/shorts/ep02_real_dual_device/upload_metadata.md`.
   - **Manual Action at `8:00 PM IST` Dec 1:** Immediately post & **Pin** comment:
     `Download PCDeck free for Windows & Linux (wireless trackpad, keyboard, screen control & Wi-Fi file drop) -> https://getpcdeck.com/`
2. **Instagram Reel — Reel 02 (`@getpcdeck` via Meta Business Suite) — SCHEDULED:**
   - **Scheduled Time:** **Tue Dec 1, 2026 at 8:30 PM IST (`20:30` GMT+0530)** in Meta Business Suite (`business.facebook.com`, verified in `Content -> Scheduled` as `getpcdeck's video`).
   - **Asset & Cover:** `marketing/instagram/reels/reel02_real_dual_device/pcdeck_ig_reel02.mp4` (`13.73s`, `9:16`, `No copyright issues found`) + `pcdeck_ig_cover_02_1080x1920.png` (center-safe `4:5` cover), DM-share opener caption + `#pcsetup #windowstips #techhacks #wirelessmouse #pcdeck`.
   - **Manual Action at `8:35 PM IST` Dec 1:** Share the newly published Reel to Instagram Stories with a clickable **Link Sticker** pointing to `https://getpcdeck.com/` (`Download Free (Windows / Linux)`).
3. **Optional Next Queue (Wed Dec 2 & Sat Dec 5, 2026):**
   - **Wed Dec 2 — `8:00 PM IST`:** Horizontal `16:9` walkthrough already rendered and ready at `marketing/youtube_channel/videos/pcdeck_live_demo_16x9.mp4` + high-CTR thumbnail `pcdeck_live_demo_thumb_1280x720.png` (`YOUR PHONE = PC MOUSE`).
   - **Sat Dec 5 — `8:00 PM IST`:** Episode 03 (Phone Webcam & Mic for Zoom/OBS/Discord — `marketing/youtube_channel/shorts/ep03_phone_webcam_pc/`).
   - **Store Monitor:** Check Partner Center Submission 12 (`9P4BK16LBGLS`) certification -> when planning Submission 13+, add **`fr-FR`** per Section 22B / `AGENTS.md` Rule 7.

### C. Empirical Instagram / Shorts Viral & Conversion Recipe (Dec 1, 2026 Audit)
- **Reel 01 (`DgU5hvoxoVl`, `14s`, Nov 29) Audited Baseline:** `144` views (`119` reach / `124` viewers, `143` non-follower views), `10m 38s` total watch time -> **`5s` average watch time (`~36%`)**, `0` likes/comments/saves/shares, `1` follow, **`0` profile visits / `0` link clicks**.
- **Verified Root Causes:**
  1. Synthetic/simulated UI opening + static white promo end-card triggered `~5s` swipe-away drops (`<50%` retention stopped Meta's non-follower expansion).
  2. Rare emergency hook (`"Dead mouse?"`) had low save/share urgency; caption also posted truncated `"tap the link in bio (@)."` and `@getpcdeck` bio still lacks a clickable external link (`"Free download:"` dead-end).
  3. Account switching on Android failed with `"Something went wrong"` due to an active Instagram security checkpoint (`"We Detected An Unusual Login Attempt"` on `Android | Nov 30, 10:30AM · Bhubaneswar, India`).
- **Mandatory Production Recipe for Reel 03+ & Future Shorts:**
  1. **0–2s Pattern-Interrupt Opening:** Open with **1.5–2.0s real handheld smartphone camera footage** (actual thumb controlling a real laptop/monitor from bed or desk) before cutting into clean screen demo. Avoid purely synthetic motion graphics in the first 3 seconds.
  2. **Everyday Relatable Hooks (Not Rare Failures):** Target universal habits — *"Stop getting up from bed to pause YouTube/Netflix on your laptop"* or *"Turn an old phone into a Windows trackpad + 2nd screen"* (`>10x` broader DM share & save pool than `"Dead mouse?"`).
  3. **No Static Promo End-Cards (`9–12s` Loop):** Never freeze onto a white CTA splash screen at the end (kills avg watch time to `5s`). Keep live cursor/screen motion running through the final frame with a compact floating overlay (`"Search: PCDeck"` / `"Comment PC for link"`).
  4. **Explicit Comment/Save Trigger + Verified Bio Funnel:** Drive early comments with a 1-word prompt (*"Comment **PC** for the free download"* + reply with instructions/link), never truncate `@getpcdeck` in captions, ensure clickable `https://getpcdeck.com/?utm_source=instagram&utm_medium=bio` is set in IG mobile **Edit profile -> Links** (and Bio text includes `getpcdeck.com`), and always share live Reels to IG Stories with a clickable **Link Sticker**.

### D. Dodo Payments (`$21.28`), Fee Realities & Google Play Gate (`Dec 1, 2026`)
- **Dodo Payments Live Cash Balance (`app.dodopayments.com/home`, Dec 1, 2026):** **`$21.28`** available (`Next Payout: $21.28`).
- **Dodo Payout Fee Trap (Verified Dec 1):** Minimum threshold is `$50`, processed bi-monthly (4th & 18th), **but Dodo deducts a `$5` payout fee under `$1,000` (and `$25` for non-US USD SWIFT wires)** on top of `4% + $0.40` US (`+1.5%` intl) + regional VAT/PPP discounts (`static/index.html#L3089`). Cashing out `$50` burns `10%–50%` in payout wire fees — avoid withdrawing at `$50` just to pay `$25` for Google Play Console if avoidable.
- **Google Play Closed Testing Reality (Verified Dec 1):** New personal Play accounts (created after `Nov 13, 2023`) require **12 testers opted-in continuously for 14 consecutive days** + active usage + production questionnaire (~3+ weeks minimum), plus cross-device Play Billing -> Windows sync overhead.
- **Instagram Follower Context (`@getpcdeck`):** At `1` follower (`Dec 1`), Instagram **Stories reach 0–1 people** (skip IG Stories/Link Stickers until follower count builds via Reels). Bio text updated cleanly on Dec 1 (`Free: https://getpcdeck.com/`) and Reel 01's `@getpcdeck` caption fixed; clickable mobile **Edit profile -> Links** URL still needs to be added on Android.

### E. Live Dec 1 Launch Status & Measure-First Revenue Audit (Corrected)
- **Published Live Tonight (`Dec 1, 2026` IST):**
  - **YouTube Short Ep 02 (`KLg0P5Q4cNU`, `https://youtube.com/shorts/KLg0P5Q4cNU`):** `Public` at `8:00 PM IST`, pinned comment verified (`Pinned by @getpcdeck -> https://getpcdeck.com/`), first 44 min: `18` views (`YouTube search: 16`, `Other YouTube features: 2`), `2` comments. Ep 01 (`mkR2HLMN6AU`): `430` total views (`108/139` 48h views from YouTube Search; `64%` avg viewed; `38%` Stayed / `62%` Swiped away).
  - **Instagram Reel 02 (`https://www.instagram.com/getpcdeck/reel/DgaQItesCNa/`):** Published cleanly at `~8:30 PM IST` via Meta Business Suite (`2 posts` live on `@getpcdeck`).
  - **Reddit (`r/SideProject` — `u/Old_Boysenberry_4008`):** Live at `https://www.reddit.com/r/SideProject/comments/1ya5g2x/i_built_pcdeck_control_windows_linux_from_any/` using custom silent `1280x720` MP4 ([pcdeck_reddit_demo_16x9.mp4](marketing/reddit/pcdeck_reddit_demo_16x9.mp4)). Next Reddit queue in `2–3` days: `r/software`, `r/windows` (Sunday App Showcase), `r/SteamDeck` ([reddit_launch_pack.md](marketing/reddit/reddit_launch_pack.md)).
- **True Install & Funnel Baseline (`Dec 1, 2026`):**
  - **Lifetime Windows Desktop Downloads (`~550+`):** `252` Microsoft Store installs (`Oct 30 – Nov 27`) + `298` GitHub `.exe`/Setup downloads (`v2.1`–`v2.8.0`, alongside `358` GitHub APKs). True lifetime paid conversion is ~`1.1%–1.5%` (`n ~ 6–9` sales total — too small for statistical extrapolation).
  - **Pro UI Triggers Already Live in Code (`static/index.html#L622`, `static/app.js#L9746-L9760`):** `#btn-fps-60` in Screen titlebar, Settings 60/120 FPS, 1080p60 webcam (`L13355`), and `#pro-corner-card` already surface `#pro-upgrade-modal` (plus Dodo PPP local pricing enabled).
  - **Vercel & Bing Baseline:** Vercel: `Nov 29` `64` (`126` views), `Nov 30` `47` (`87` views, `google.com` `20` visitors), `Dec 1` partial UTC: `17` (`51` views). Directories still show `0` referrals (`AlternativeTo`, `Softonic`, `Uptodown`, `winget-pkgs#479089` pending). Bing (`GetRankAndTrafficStats`): `0` (`Nov 25–26`) -> `11` (`Nov 27`) -> `60` impr / `2` clicks (`Nov 28`) -> `39` impr / `1` click (`Nov 29`).
- **Real Competitor Benchmarks vs PCDeck:**
  - **Unified Remote:** Free = `18` basic remotes (no Screen Viewer). Full = **`$4.99` one-time** (`90+` remotes, Screen Viewer, macros, widgets).
  - **Remote Mouse:** Free = basic mouse/keyboard WITH aggressive banner & video ads (`Media`/`Web`/`Power`/`Clipboard` paywalled); Paid = `$1.49–$3.99/mo`, `$13.99–$19.99/yr`, or `$9.99–$39.99` lifetime.
  - **Monect PC Remote:** Free = ad-supported, `10 MB` file cap; Paid = recurring **VIP subscription** (~`$12–$20` plans). **spacedesk:** free non-commercial / `~$10–$20` commercial. **KDE Connect / Moonlight:** `$0`.
- **Mandatory Measure-First Sequence (Do NOT Build 10-Min Trials or Play Billing Blindly):**
  1. **Inspect Dodo Funnel & Interview Buyers First:** Compare Dodo `Sales` vs `Checkouts started / abandoned`, and email existing buyers (`"What feature made you pay, and what almost stopped you?"`).
  2. **Measure Real Bottleneck Before Coding:** High Dodo abandonment = checkout/price/PPP issue (run quick web price test e.g. `$4.99` directly on Dodo without building Play Billing); low Pro modal/checkout clicks = either pairing activation friction or free `30 FPS` / `10 MB/s` already satisfies users.
  3. **Respect Lifetime Treadmill & Low-ROI Work:** One-time sales reset to `$0/mo` every month; Reddit/Product Hunt are short spikes. Focus on repeatable English organic acquisition (`Microsoft Store` ranking, SEO, proven `YouTube Search`) before building complex trial engines, `fr-FR` micro-optimizations (`~10` installs), or Google Play Billing.

---

## 24. December 2, 2026 GSC Surge Audit, Dodo Funnel Fix & Anonymized Buyer Outreach

### A. Google Search Console Nov 30 Surge Breakdown (`getpcdeck.com`, `/u/1/`)
- **Day-over-Day Jump (`Nov 30` vs `Nov 29`):** Clicks **`10 -> 22` (`+120%`)**, Impressions **`274 -> 363` (`+32%`)**, CTR **`3.6% -> 6.1%`**, Avg Position **`12.8 -> 11.3`** across `59` queries, `26` pages, `67` countries (`19` non-branded clicks vs `3` branded `pcdeck`).
- **Pages Unlocked by Nov 29 `Request Indexing` & `d69f283` Links:**
  - `/use-pc-without-keyboard/` (`61` impr, `1` click), `/connect-pc-to-pc-wifi/` (`36` impr), `/use-pc-without-internet/` (`28` impr, `1` click), `/tools/touchpad-test/` (`2` clicks / `13` impr vs `0 / 16`), `/tools/webcam-test/` (`23` impr).
  - Top click pages on `Nov 30`: `/` (`5 / 20`), `/browser-pc-remote/` (`4 / 11`), `/use-phone-as-mouse/` (`2 / 56`), `/use-phone-as-keyboard/` (`2 / 22`), `/tools/touchpad-test/` (`2 / 13`), `/stream-pc-audio-to-phone/` (`2 / 6`).
  - Top countries (`Nov 30`): `US` (`5 / 91`), `IN` (`3 / 54`), `BR` (`3 / 12`), `IR` (`2 / 4`), plus `1` click each from `CA`, `PH`, `TR`, `VN`, `KW`, `TN`.

### B. Dodo Payments Live Funnel Audit & Settings Applied (`Dec 2, 2026`)
- **All-Time Dashboard Metrics (`app.dodopayments.com`):** Gross **`$34.75`**, Net **`$23.15`**, Cash Position **`$22.15`**, Next Payout **`$21.20`** (`$0.00` Payouts Received, `0` refunds, `0` disputes).
- **Checkout Funnel (`All time`):** **`222` Checkouts opened** -> **`15` payment attempts** (`12` Succeeded, `2` Requires payment method, `1` Requires customer action) across **`5` unique paying customers** (`93.2%` left without entering card/UPI; `~2.25%` unique buyers per checkout).
- **Last 30 Days (`Nov 3 – Dec 2`):** **`3` sales** (`$4.88` gross / **`$3.14` net**); **`0` US/UK/CA/FR sales** despite `US` being #1 in Store (`33` installs) and GSC (`5` clicks).
- **All 12 Historical Sales (Anonymized):**
  - `Customer A` (`DE`, `8` payments `Oct 11–18`, `€3.18 × 7 + €3.17 × 1`, `$28.48` gross; multi-PC user across `7` PCs).
  - `Customer B` (`KH`, `Oct 31`, `$1.39` gross -> `-$0.49` fee [`35.3%`] -> **`$0.90` net**).
  - `Customer C` (`SA`, `Nov 4`, `$2.29` gross / `$1.99` item / `-$0.30` tax / `-$0.54` fee -> **`$1.45` net**).
  - `Customer D` (`ID`, `Nov 21`, `$1.19` gross -> `-$0.45` fee [`37.8%`] -> **`$0.74` net**).
  - `Customer E` (`IN` UPI, `Dec 2`, `₹135.73` / `$1.40` gross / `$1.19` item / `-$0.21` tax / `-$0.24` fee -> **`$0.95` net**).
- **Settings Updated & Verified Persisted (`Dec 2, 2026`):**
  - **`Adaptive Currency Fees Inclusive` -> `ON`** (merchant absorbs 2%–4% FX conversion fee instead of surprising buyers at checkout). `Tax Inclusive Pricing` (`OFF`) and `$3.99 USD` base price left untouched.
  - **PPP Country Tiers Updated:** Raised **18 Tier-1 markets to `100%`** (`AU`, `AT`, `BE`, `CA`, `DE`, `DK`, `FI`, `FR`, `GB`, `IE`, `JP`, `KR`, `LU`, `NL`, `NO`, `NZ`, `SG`, `SE` — previously `DE`/`FR` were `75%`, `GB`/`CA` `85%`, `AU`/`NZ` `90%`) and raised **19 top active/traffic emerging markets to `50%` floor** (`IN`, `ID`, `BR`, `EG`, `PH`, `VN`, `TR`, `PK`, `BD`, `TH`, `UA`, `KH`, `CO`, `AR`, `CL`, `RO`, `BG`, `NG`, `ZA`) so fixed `$0.40–$0.45` card fees stop consuming `35%–38%` per sale (`91` smaller countries remain `30%–45%` due to Dodo's per-row manual UI).
  - **Payout Mechanics Confirmed:** `$50` triggers payout automatically (`4th`/`18th`), with `$5` deducted under `$1,000` (or `$25` for non-US USD SWIFT wire; verify local INR settlement). Raise minimum payout threshold inside Dodo (`$150–$200`) once above `$50` to avoid losing `10%` per `$50` withdrawal.

### C. Anonymized Pro Buyer Email History & Dec 2 Outreach (`gresonparichha719@gmail.com`)
- **Customer A (`DE`, `Oct 11–20`, 10-message thread):** Multi-PC power user (`7` Windows PCs + Android); praised **PC-to-Android audio/music streaming**, **screen mirroring**, **Recent Computers switcher**, and fast support (reported leaving a 5-star MS Store review Oct 18, though not visible under default non-DE Store locale). Earlier friction: `<v2.7.4` Store lag, uppercase key bug, adapter-reset 3-slot limit (resolved in `v2.7.5–v2.7.6`). Check-in sent `Dec 2, 21:04 IST`.
- **Customer B (`KH`, `Oct 31–Nov 1`, `$1.39`):** Emailed `8 min` post-purchase (`"key not working"` on old APK); instructed `Nov 1` to update `PCDeck.apk`. Check-in sent `Dec 2, 21:05 IST`.
- **Customer C (`SA`, `Nov 4–6`, `$2.29`):** Emailed `24 min` post-purchase (`"key isn't working"` — activated on mobile while Windows PC stayed Free). Check-in sent `Dec 2, 21:08 IST` -> **Replied `Dec 2, 21:46 IST`:** *"It's working now. I bought it because I wanted to use the 60 fps on both devices."* Follow-up sent `22:16 IST` with clickable Store URL `https://apps.microsoft.com/detail/9P4BK16LBGLS` (avoid `ms-windows-store://` links in email clients).
- **Customer D (`ID`, `Nov 21`, `$1.19`) & Customer E (`IN`, `Dec 2`, `$1.40`):** `0` support issues (`v2.7.9+`/`v2.8.0` phone-to-PC auto-sync working smoothly). Check-ins sent `Dec 2, 21:25 IST` and `21:43 IST`.
- **No-Spam Rule:** All 5 buyers have received 1 check-in; do **not** send follow-up reminders to non-responders.

### D. Free-Tier & Pricing Guardrails Confirmed (`Dec 2, 2026`)
- **Public Free-Forever Promise ([pricing/index.html](pricing/index.html)):** Explicitly promises Trackpad, Keyboard, `30 FPS` Screen Mirror, PC Audio Streaming, `720p` Webcam/Mic (no watermark), Standard Gamepad, and `10 MB/s` file transfers are free forever with no ads. Never revoke already-promised free features (risks 1-star MS Store reviews).
- **Next Validation Window (`1–2` weeks):** Watch whether `Fees Inclusive: ON` + `Tier-1 100%` + `50%` floor reduces Dodo's `93%` checkout drop-off and monitor buyer replies (`Audio`, `Screen Mirror`, `60 FPS`, and `Multi-PC` are the verified Pro drivers). Before any future price hike (`$4.99–$5.99 + PPP`, not `$9.99` blindly), keep `$3.99` synced across `static/index.html`, `static/app.js`, `server/gui.py`, `pricing/`, `README.md`, and Microsoft Store, and prioritize non-blocking in-app Pro visibility (e.g., `10 MB/s` large-file upgrade bar, Custom App Shortcut Decks).

### E. Microsoft Store Install/Review Audit & YouTube Studio Deep Dive (`Dec 2, 2026`)
- **Microsoft Partner Center (`9P4BK16LBGLS`, verified `Dec 2`):**
  - **Reviews (`All markets` & `Lifetime`):** `1` total rating/review (`5` stars, `"Great !!"`, `US`, `v2.8.0.0`, `Nov 21, 2026`); `Germany (DE)` shows **`0` ratings and `0` reviews** (Customer A's Oct 18 review was not recorded by Microsoft, not hidden by locale filter).
  - **Acquisitions:** `Dec 2` partial (`00:00–13:00 UTC`): `5` installs / `28` page views; `24h` (`Dec 1 14:00 – Dec 2 13:00 UTC`): `10` installs / `45` views; `Dec 1`: `11` (`39` views, `28.21%`); `Nov 30`: `12` (`38` views, `31.58%`); `Nov 29`: `11` (`45` views, `24.44%`). Last 30 days (`Nov 2 – Dec 1`): `271` installs, `787` page views, `34.43%` conversion, `99.63%` install success (`7-day` avg `11.6/day`). Top 30d markets: `IN 44 (16.24%)`, `US 33 (12.18%)`, `BR 15 (5.54%)`, `DE 11 (4.06%)`, `GB 10 (3.69%)`, `EG 9 (3.32%)`, `FR 9 (3.32%)`.
  - **GitHub Releases (`Dec 2`):** `v2.8.0` at `19` `.exe` + `53` `.apk` (`302` total `.exe` + `395` total `.apk` across all tags; `+4` `.exe` and `+37` `.apk` since Dec 1).
- **YouTube Studio (`@getpcdeck`, verified `Dec 2`):**
  - **Channel (`28d/7d`):** `670` views, `3,169` thumbnail impr, `2.8%` CTR, `0` subs, `47.2%` Stayed to watch; **`71.5%` (`479/670`) from YouTube Search**, `26.9%` (`180`) Shorts feed.
  - **Ep 01 (`mkR2HLMN6AU`, simulated UI, `19s`):** `448` views (`60.2%` Search, `38.9%` Shorts feed), `1.9%` CTR (`1,959` impr), **`38.3%` Stayed to watch / `61.7%` Swiped away**, `64.8%` avg % viewed (`0:12`), steepest drop `-13.4 pp` at `0:04–0:05`. Top search terms: `how to share pdf from phone to laptop`, `how to transfer data from android to pc without cable`, `phone into pc`, `racing car games`.
  - **Ep 02 (`KLg0P5Q4cNU`, real dual-device, `15s`):** `386` views in ~24h (**`96.1%` Search = `371` views**, `9` Shorts feed), **`4.3%` CTR** (`2,050` impr), **`75.3%` Stayed to watch / `24.7%` Swiped away**, `81.1%` avg % viewed (`77.7%` retention curve, `0:11–0:12`). Retention held `127.5% -> 68.8%` through `0:12`, then suffered a **`-21.3 pp` cliff at `0:13–0:14` (`68.8% -> 47.5%`)** caused by the spoken CTA outro (`"Search PCDeck and click the first link..."`).
- **Rejected Assets & Raw Footage Audit (`Dec 2`):**
  - User rejected `marketing/youtube_channel/videos/pcdeck_live_demo_16x9.mp4` (`bad / not looking good`) — **do NOT upload it**. Also **do NOT upload** synthetic `marketing/youtube_channel/shorts/ep03_phone_webcam_pc/pcdeck_ep03_phone_webcam.mp4` (same synthetic style as Ep 01's `38.3%` Stayed-to-watch).
  - Current `recordings/2026-11-30 20-01-44.mp4` (`2m 12s`, `1280x720 60fps`) + `Recording_20261130_200106.mp4` (`2m 23s`, `1080x2400`) ONLY show QR pairing -> Google `getpcdeck.com` -> window drag -> YouTube browse (already used in Ep 02). Reusing them would clone Ep 02.
- **Tomorrow's New Video Topics (`Dec 3+`, Do NOT Repeat Mouse/Keyboard) & Mandatory Recipe:**
  - **Topic A (Top Search Intent):** *Send Files & PDFs Between Phone and Windows PC Over Wi-Fi (No Cable, No Cloud)* — directly matches Ep 01's winning search terms (`how to share pdf from phone to laptop`, `how to transfer data from android to pc without cable`).
  - **Topic B (Top Pro/Engagement Hook):** *Stream PC Audio to Phone Headphones + Control From Bed (Zero Bluetooth Lag)* — hits Section 23C everyday hook + Customer A's #1 praised feature.
  - **Topic C (`Ep 03` Real Remake):** *Use Any Phone as a Crisp 1080p Webcam & Mic for Zoom/OBS Over Wi-Fi (Free)*.
  - **Required Raw Clips (`recordings/`, 2 min capture before rendering):** (1) `3–5s` physical handheld camera shot (hand + phone + PC screen for `0–2s` Shorts hook), (2) OBS `60 FPS` PC capture of the chosen feature's exact `2–3` steps, (3) synchronized phone screen capture.
  - **Mandatory Edit Fix from Ep 02 Retention Curve:** Eliminate the `0:13–0:14` `-21.3 pp` outro cliff — keep live cursor/screen motion running through the final frame with a compact overlay (`"Search: PCDeck"` / `"Link in pinned comment"`), zero static white end-cards.
- **Reddit Timing Check (`Dec 2 -> Dec 3/4`):** `r/SideProject` launched `Dec 1`; wait `48h` (`Thu Dec 3` or `Fri Dec 4`, `8:00–10:30 PM IST`) for `r/software` and `Sun Dec 6` for `r/windows`. Prefer sharp `1280x720` `pcdeck_reddit_demo_16x9.mp4` (`v.redd.it`) over `800x450` `pcdeck_reddit_demo.gif` unless a subreddit disables video uploads.

---

## 24. Dec 14, 2026 — `v2.8.1` Release, Wi-Fi Transfer Fix, MS Store Submission 14 (`v2.8.2.0`), & Backlink/Directory Audit

### A. Root-Cause Fixes Shipped (`21a1849` on `main` + GitHub Release `v2.8.1`)
- **Web Remote `connect()` ReferenceError Fixed (`static/app.js`):** Moved `let ws = null;` declaration above `wsSlowWarningTimer` (`app.js:2269-2295`), eliminated an `Uncaught ReferenceError: ws is not defined` after `4s` on slow Wi-Fi handshakes, and stripped temporary `_pcdeckDbg` hooks cleanly across `static/app.js` and `android_app/assets/app.js`.
- **PC-to-Phone Download Mid-Transfer Stalls Resolved (`server/main.py`, `static/app.js`):**
  - Observed live captures over `Realtek RTL8188FTV` (2.4 GHz USB 2.0 802.11n adapter via mobile hotspot to `10.72.92.233`): with `Accept-Ranges: bytes`, mobile Chrome/Brave opened 3 concurrent `Range` TCP streams, stalling Stream #1 at `196–262 KB` (`9.6s–19.2s` `send_wait` until aborted).
  - Enforced `Accept-Ranges: none` when `?single=1` is passed or for non-WebView Android/iOS Safari browser `GET` requests without `Range` (`disable_parallel_split`), kept `Accept-Ranges: bytes` + `206` intact for `PCDeck.apk` WebView / explicit `Range` clients, added a `25s` inactivity guard on HTTPS `fetch()` Blob downloads, and introduced loop-scoped per-IP adaptive TX pacing (`_IP_TX_PACERS`, `_IpTxPacer` with `16 KB` constrained chunks and backpressure backoff) inside `_stream_file_slice`.
  - Verified live `Bank Statement_Clean.pdf` (`39,148,737` bytes) completed `100%` (`status=200`, `0` drops/errors).
- **Webcam Note During Local Debug Runs:** Global `python.exe` lacks `pyvirtualcam`; running source servers or test harnesses for `Unity Video Capture` (`1280x720 @ 30fps`) must use `.venv\Scripts\python.exe` (or frozen `PCDeck.exe`).
- **Verification & Artifacts (`v2.8.1`):** `audit_repo.py` (`0` errors), `verify_website.py` (`103` HTML files passed), `pytest tests/` (`117 passed`), `PCDeck.exe` (`36.8 MB`) + `PCDeck.apk` uploaded to GitHub Release `v2.8.1`, and CI green (`49337809018`, `49337808959`, `49337808892`).

### B. Microsoft Store Submission 14 (`9P4BK16LBGLS` -> `v2.8.2.0`)
- **Submission 13 (`1152921505702697327`, `v2.8.1.0`):** Published to Microsoft Store (`In Microsoft Store`).
- **Submission 14 (`1152921505702708434`, `v2.8.2.0`):** Microsoft Store enforces a unique manifest version with `0` in the 4th revision segment (`2.8.1.1` rejected; rebuilt `dist/PCDeck_Store_Upload.msix` with `build_msix.py --version 2.8.2.0`, SHA-256 `32E017A968FC122EC809526FF4A39D7AF3B517787157C08C5E655EF8E98D317C`, while keeping `version.json` at `2.8.1`).
- **Localization & Status:** Replaced the `2.8.1.0` package, verified `en-US`, `fr-FR` (`4,99 $ en paiement unique`, sanitized French release notes, `Desktop (9)` screenshots), and `de-DE` listings all `Complete`, submitted, and verified in `Update in certification` (passed `Submission` & `Pre-processing`, active in `Certification`).

### C. Gmail Directory & Backlink Rejection Audit (`Dec 14, 2026`, `gresonparichha719@gmail.com`)
- **Approved / Live:** `AlternativeTo` (`Nov 29`), `SaaSHub` (`Oct 25`).
- **Scheduled / Pending:** `Uneed` (scheduled `Nov 29`), `MajorGeeks` (editorial queue reply `Nov 30`), `winget-pkgs` PR `#479089` (pending CLA + moderator approval).
- **Softonic (`REJECTED` `Dec 4`, `v2.8.0`):** Two reasons — (1) uploaded `PCDeck.exe` is not Authenticode-signed; (2) description contained pricing numbers (not allowed; keep license set to `Freemium` without price text). Fix before resubmitting at Publishing Center: strip price text from description and either sign `PCDeck.exe` (SignPath Foundation free OSS signing or Azure Trusted Signing) or use an external Microsoft Store URL option if permitted.
- **Uptodown (`REJECTED` `Dec 9`):** Rejected due to VirusTotal AV false positives (`potentially dangerous` on unsigned PyInstaller `--onefile` binary). Fix before resubmitting new version at `www.uptodown.dev`: scan exact binary on VirusTotal, Authenticode-sign `PCDeck.exe`, appeal flagging AV vendors, and upload a bumped version.

