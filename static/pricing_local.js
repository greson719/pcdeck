/**
 * PCDeck Native Country & Local Currency Pricing Engine
 * Matches Dodo Payments live localized overrides and 217-country PPP tiers
 * offline with zero external GeoIP requests.
 */
(function (global) {
  'use strict';

  const COUNTRY_NAMES = {
    US: 'United States',
    IN: 'India',
    BR: 'Brazil',
    ID: 'Indonesia',
    GB: 'United Kingdom',
    CA: 'Canada',
    AU: 'Australia',
    DE: 'Germany',
    FR: 'France',
    ES: 'Spain',
    IT: 'Italy',
    NL: 'Netherlands',
    PT: 'Portugal',
    PL: 'Poland',
    MX: 'Mexico',
    PH: 'Philippines',
    SA: 'Saudi Arabia',
    AE: 'United Arab Emirates',
    AT: 'Austria',
    BE: 'Belgium',
    FI: 'Finland',
    IE: 'Ireland',
    LU: 'Luxembourg',
    GR: 'Greece',
    SK: 'Slovakia',
    SI: 'Slovenia',
    EE: 'Estonia',
    LV: 'Latvia',
    LT: 'Lithuania',
    CY: 'Cyprus',
    MT: 'Malta',
    HR: 'Croatia',
    JP: 'Japan',
    KR: 'South Korea',
    SG: 'Singapore',
    NZ: 'New Zealand',
    CH: 'Switzerland',
    NO: 'Norway',
    SE: 'Sweden',
    DK: 'Denmark',
    HK: 'Hong Kong',
    TW: 'Taiwan',
    MY: 'Malaysia',
    VN: 'Vietnam',
    TH: 'Thailand',
    PK: 'Pakistan',
    BD: 'Bangladesh',
    LK: 'Sri Lanka',
    NP: 'Nepal',
    EG: 'Egypt',
    NG: 'Nigeria',
    ZA: 'South Africa',
    KE: 'Kenya',
    GH: 'Ghana',
    MA: 'Morocco',
    TN: 'Tunisia',
    TR: 'Türkiye',
    UA: 'Ukraine',
    RO: 'Romania',
    BG: 'Bulgaria',
    HU: 'Hungary',
    CZ: 'Czechia',
    RS: 'Serbia',
    AR: 'Argentina',
    CL: 'Chile',
    CO: 'Colombia',
    PE: 'Peru',
    EC: 'Ecuador',
    DO: 'Dominican Republic',
    KH: 'Cambodia',
    IL: 'Israel',
    QA: 'Qatar',
    KW: 'Kuwait',
    OM: 'Oman',
    BH: 'Bahrain',
    JO: 'Jordan',
    KZ: 'Kazakhstan',
    GE: 'Georgia',
    RU: 'Russia',
  };

  const EUROZONE = new Set([
    'AT', 'BE', 'CY', 'DE', 'EE', 'ES', 'FI', 'FR', 'GR', 'HR',
    'IE', 'IT', 'LT', 'LU', 'LV', 'MT', 'NL', 'PT', 'SI', 'SK',
  ]);

  const CURRENCY_OVERRIDES = {
    US: { currency: 'USD', price: '$4.99', methods: 'Cards, Apple Pay, Google Pay' },
    IN: { currency: 'INR', price: '₹199', methods: 'UPI & Cards' },
    BR: { currency: 'BRL', price: 'R$14.90', methods: 'Pix & Cards' },
    ID: { currency: 'IDR', price: 'Rp 39,000', methods: 'QRIS, E-Wallets & Cards' },
    GB: { currency: 'GBP', price: '£3.99', methods: 'Cards, Apple Pay, Google Pay' },
    CA: { currency: 'CAD', price: 'CA$6.99', methods: 'Cards, Apple Pay, Google Pay' },
    AU: { currency: 'AUD', price: 'A$7.99', methods: 'Cards, Apple Pay, Google Pay' },
    MX: { currency: 'MXN', price: 'MX$59', methods: 'Cards & Local Methods' },
    PH: { currency: 'PHP', price: '₱149', methods: 'GCash & Cards' },
    PL: { currency: 'PLN', price: 'PLN 14.99', methods: 'BLIK & Cards' },
    SA: { currency: 'SAR', price: 'SAR 14.99', methods: 'Cards, Apple Pay, Google Pay' },
    AE: { currency: 'AED', price: 'AED 14.99', methods: 'Cards, Apple Pay, Google Pay' },
  };

  const PPP_TIERS = {
    AR: 50, BD: 50, BG: 50, CL: 50, CN: 50, CO: 50, DM: 50, EG: 50,
    HU: 50, KH: 50, LC: 50, MV: 50, NG: 50, OM: 50, PE: 50, PK: 50,
    RO: 50, TH: 50, TR: 50, TT: 50, UA: 50, VN: 50, ZA: 50,
    AF: 30, AO: 30, AZ: 30, BT: 30, BI: 30, BY: 30, GH: 30, GM: 30,
    GW: 30, IR: 30, KE: 30, KG: 30, LA: 30, LK: 30, MG: 30, MM: 30,
    MR: 30, MW: 30, MY: 30, NP: 30, RU: 30, RW: 30, SL: 30, SR: 30,
    SY: 30, TJ: 30, TL: 30, TN: 30, TM: 30, TZ: 30, UZ: 30, ZM: 30,
    AM: 35, BA: 35, BF: 35, BJ: 35, BN: 35, BO: 35, BW: 35, CG: 35,
    CI: 35, CM: 35, DZ: 35, ET: 35, GE: 35, GN: 35, GY: 35, KZ: 35,
    LS: 35, MK: 35, ML: 35, MN: 35, NE: 35, NI: 35, PY: 35, SN: 35,
    SZ: 35, TD: 35, TG: 35, UG: 35,
    CD: 40, CF: 40, DO: 40, FJ: 40, GA: 40, GQ: 40, IQ: 40, LB: 40,
    MA: 40, MD: 40, ME: 40, MU: 40, MZ: 40, NA: 40, RS: 40, SO: 40,
    SV: 40, ZW: 40,
    AL: 45, BH: 45, CV: 45, DJ: 45, EC: 45, GT: 45, HN: 45, JO: 45,
    KM: 45, LR: 45, LY: 45, PA: 45, SD: 45,
    BZ: 55, CZ: 55, MO: 55, ST: 55, SC: 55, VC: 55,
    CR: 60, GD: 60, JM: 60, KW: 60, PG: 60, QA: 60, WS: 60,
    AD: 65, HT: 65, PS: 65, UY: 65,
    AG: 70, CW: 70, HK: 70, KI: 70, KN: 70, SB: 70,
    AW: 75, GL: 75, SM: 75, SX: 75, TO: 75,
    PR: 80, PW: 85, TV: 85, FO: 90, MH: 90, VI: 90, VU: 90,
    BS: 95, FM: 95, IL: 95,
  };

  const TZ_TO_COUNTRY = {
    'Asia/Kolkata': 'IN',
    'Asia/Calcutta': 'IN',
    'America/Sao_Paulo': 'BR',
    'America/Fortaleza': 'BR',
    'America/Recife': 'BR',
    'America/Manaus': 'BR',
    'America/Belem': 'BR',
    'America/Bahia': 'BR',
    'America/Cuiaba': 'BR',
    'America/Porto_Velho': 'BR',
    'America/Boa_Vista': 'BR',
    'America/Rio_Branco': 'BR',
    'America/Maceio': 'BR',
    'Asia/Jakarta': 'ID',
    'Asia/Makassar': 'ID',
    'Asia/Jayapura': 'ID',
    'Asia/Pontianak': 'ID',
    'Europe/London': 'GB',
    'Europe/Belfast': 'GB',
    'Europe/Berlin': 'DE',
    'Europe/Busingen': 'DE',
    'Europe/Paris': 'FR',
    'Europe/Madrid': 'ES',
    'Atlantic/Canary': 'ES',
    'Europe/Rome': 'IT',
    'Europe/Amsterdam': 'NL',
    'Europe/Brussels': 'BE',
    'Europe/Vienna': 'AT',
    'Europe/Lisbon': 'PT',
    'Atlantic/Madeira': 'PT',
    'Atlantic/Azores': 'PT',
    'Europe/Dublin': 'IE',
    'Europe/Helsinki': 'FI',
    'Europe/Luxembourg': 'LU',
    'Europe/Athens': 'GR',
    'Europe/Warsaw': 'PL',
    'Europe/Bucharest': 'RO',
    'Europe/Sofia': 'BG',
    'Europe/Budapest': 'HU',
    'Europe/Prague': 'CZ',
    'Europe/Belgrade': 'RS',
    'Europe/Kyiv': 'UA',
    'Europe/Kiev': 'UA',
    'Europe/Istanbul': 'TR',
    'Asia/Istanbul': 'TR',
    'Europe/Moscow': 'RU',
    'Europe/Zurich': 'CH',
    'Europe/Stockholm': 'SE',
    'Europe/Oslo': 'NO',
    'Europe/Copenhagen': 'DK',
    'America/Toronto': 'CA',
    'America/Vancouver': 'CA',
    'America/Edmonton': 'CA',
    'America/Winnipeg': 'CA',
    'America/Halifax': 'CA',
    'America/St_Johns': 'CA',
    'America/Regina': 'CA',
    'America/Montreal': 'CA',
    'Australia/Sydney': 'AU',
    'Australia/Melbourne': 'AU',
    'Australia/Brisbane': 'AU',
    'Australia/Perth': 'AU',
    'Australia/Adelaide': 'AU',
    'Australia/Hobart': 'AU',
    'Australia/Darwin': 'AU',
    'Pacific/Auckland': 'NZ',
    'America/Mexico_City': 'MX',
    'America/Monterrey': 'MX',
    'America/Tijuana': 'MX',
    'America/Cancun': 'MX',
    'America/Argentina/Buenos_Aires': 'AR',
    'America/Buenos_Aires': 'AR',
    'America/Santiago': 'CL',
    'America/Bogota': 'CO',
    'America/Lima': 'PE',
    'America/Guayaquil': 'EC',
    'America/Santo_Domingo': 'DO',
    'Asia/Manila': 'PH',
    'Asia/Ho_Chi_Minh': 'VN',
    'Asia/Saigon': 'VN',
    'Asia/Bangkok': 'TH',
    'Asia/Kuala_Lumpur': 'MY',
    'Asia/Kuching': 'MY',
    'Asia/Singapore': 'SG',
    'Asia/Tokyo': 'JP',
    'Asia/Seoul': 'KR',
    'Asia/Hong_Kong': 'HK',
    'Asia/Taipei': 'TW',
    'Asia/Karachi': 'PK',
    'Asia/Dhaka': 'BD',
    'Asia/Colombo': 'LK',
    'Asia/Kathmandu': 'NP',
    'Asia/Katmandu': 'NP',
    'Asia/Phnom_Penh': 'KH',
    'Asia/Riyadh': 'SA',
    'Asia/Dubai': 'AE',
    'Asia/Qatar': 'QA',
    'Asia/Kuwait': 'KW',
    'Asia/Muscat': 'OM',
    'Asia/Bahrain': 'BH',
    'Asia/Amman': 'JO',
    'Asia/Jerusalem': 'IL',
    'Asia/Almaty': 'KZ',
    'Asia/Tbilisi': 'GE',
    'Africa/Cairo': 'EG',
    'Africa/Lagos': 'NG',
    'Africa/Johannesburg': 'ZA',
    'Africa/Nairobi': 'KE',
    'Africa/Accra': 'GH',
    'Africa/Casablanca': 'MA',
    'Africa/Tunis': 'TN',
    'America/New_York': 'US',
    'America/Chicago': 'US',
    'America/Denver': 'US',
    'America/Los_Angeles': 'US',
    'America/Phoenix': 'US',
    'America/Anchorage': 'US',
    'America/Detroit': 'US',
    'Pacific/Honolulu': 'US',
  };

  const PICKER_COUNTRIES = [
    'US', 'IN', 'BR', 'GB', 'DE', 'FR', 'CA', 'AU', 'ID', 'PH', 'MX', 'PL',
    'SA', 'AE', 'ES', 'IT', 'NL', 'PT', 'VN', 'TH', 'PK', 'BD', 'EG', 'TR',
    'CO', 'AR', 'MY', 'NG', 'ZA', 'JP', 'KR', 'SG', 'UA', 'RO', 'LK', 'NP',
  ];

  const I18N_TERMS = {
    en: {
      noteExact: (c) => `Tax incl. · ${c.methods}`,
      notePpp: () => 'One-time lifetime · Local currency & tax at checkout',
      noteDefault: () => 'One-time lifetime · Tax incl. · Local currency at checkout',
      ctaPrefix: 'Unlock Pro',
      ctaHeroPrefix: 'Unlock Pro Lifetime — ',
      unlockPrefix: 'Unlock Lifetime Pro — ',
      regionLabel: 'Pricing region:',
    },
    de: {
      noteExact: (c) => `Inkl. MwSt. · ${c.methods}`,
      notePpp: () => 'Einmalzahlung · Landeswährung & MwSt. im Checkout',
      noteDefault: () => 'Einmalzahlung · Inkl. MwSt. · Landeswährung im Checkout',
      ctaPrefix: 'Pro freischalten',
      ctaHeroPrefix: 'Pro lebenslang freischalten (',
      ctaHeroSuffix: ')',
      unlockPrefix: 'Pro lebenslang freischalten — ',
      regionLabel: 'Region:',
    },
    es: {
      noteExact: (c) => `Impuestos incl. · ${c.methods}`,
      notePpp: () => 'Pago único de por vida · Moneda local e impuestos al pagar',
      noteDefault: () => 'Pago único de por vida · Moneda local e impuestos incl.',
      ctaPrefix: 'Desbloquear Pro',
      ctaHeroPrefix: 'Desbloquear Pro de por vida (',
      ctaHeroSuffix: ')',
      unlockPrefix: 'Desbloquear Pro — ',
      regionLabel: 'Región:',
    },
    fr: {
      noteExact: (c) => `Taxes incl. · ${c.methods}`,
      notePpp: () => 'Paiement unique à vie · Devise locale et taxes au paiement',
      noteDefault: () => 'Paiement unique à vie · Taxes incl. · Devise locale au paiement',
      ctaPrefix: 'Débloquer Pro',
      ctaHeroPrefix: 'Débloquer Pro à vie (',
      ctaHeroSuffix: ')',
      unlockPrefix: 'Débloquer Pro à vie — ',
      regionLabel: 'Région :',
    },
    pt: {
      noteExact: (c) => `Impostos incl. · ${c.methods}`,
      notePpp: () => 'Pagamento único vitalício · Impostos incl. · Moeda local',
      noteDefault: () => 'Pagamento único vitalício · Impostos incl. · Moeda local',
      ctaPrefix: 'Desbloquear Pro',
      ctaHeroPrefix: 'Desbloquear Pro Vitalício (',
      ctaHeroSuffix: ')',
      unlockPrefix: 'Desbloquear Pro — ',
      regionLabel: 'Região:',
    },
  };

  function setCountryOverride() {
    try {
      if (global.localStorage) {
        global.localStorage.removeItem('pcdeck_country_override');
      }
    } catch (_) {}
  }

  function detectCountry(explicitHint) {
    // Auto-detect strictly from device/PC host/locale — never expose or lock manual country overrides.
    try {
      const tz = Intl.DateTimeFormat().resolvedOptions().timeZone;
      if (tz && TZ_TO_COUNTRY[tz]) {
        return { code: TZ_TO_COUNTRY[tz], source: 'timezone' };
      }
    } catch (_) {}

    const hint = String(explicitHint || global.__pcdeckHostCountry || '').trim().toUpperCase();
    if (/^[A-Z]{2}$/.test(hint)) return { code: hint, source: 'host' };

    try {
      const langs = (navigator.languages && navigator.languages.length) ? navigator.languages : [navigator.language];
      for (let i = 0; i < langs.length; i++) {
        const tag = String(langs[i] || '');
        const match = tag.match(/[-_]([A-Za-z]{2})\b/);
        if (match) {
          const region = match[1].toUpperCase();
          if (CURRENCY_OVERRIDES[region] || EUROZONE.has(region) || PPP_TIERS[region] || COUNTRY_NAMES[region]) {
            return { code: region, source: 'locale' };
          }
        }
      }
    } catch (_) {}

    return { code: 'US', source: 'default' };
  }

  function getPricing(codeOrHint) {
    const detected = /^[A-Z]{2}$/i.test(String(codeOrHint || '').trim())
      ? { code: String(codeOrHint).trim().toUpperCase(), source: 'explicit' }
      : detectCountry(codeOrHint);
    const code = detected.code;
    const countryName = COUNTRY_NAMES[code] || code;
    const lang = String((document.documentElement && document.documentElement.lang) || 'en').slice(0, 2).toLowerCase();
    const copy = I18N_TERMS[lang] || I18N_TERMS.en;

    if (CURRENCY_OVERRIDES[code]) {
      const ov = CURRENCY_OVERRIDES[code];
      const info = {
        code,
        countryName,
        source: detected.source,
        currency: ov.currency,
        priceText: ov.price,
        isExact: true,
        pppPct: PPP_TIERS[code] || 100,
        methods: ov.methods,
      };
      info.localNote = copy.noteExact(info);
      return info;
    }

    if (EUROZONE.has(code)) {
      const info = {
        code,
        countryName,
        source: detected.source,
        currency: 'EUR',
        priceText: '€4.99',
        isExact: true,
        pppPct: 100,
        methods: 'Cards, Apple Pay, Google Pay',
      };
      info.localNote = copy.noteExact(info);
      return info;
    }

    const pppPct = PPP_TIERS[code] || 100;
    if (pppPct < 100) {
      const cents = Math.floor((499 * pppPct) / 100);
      const usdPrice = '$' + (cents / 100).toFixed(2);
      const info = {
        code,
        countryName,
        source: detected.source,
        currency: 'USD',
        priceText: `~${usdPrice}`,
        isExact: false,
        pppPct,
        methods: 'Local currency at checkout',
      };
      info.localNote = copy.notePpp(info);
      return info;
    }

    const info = {
      code,
      countryName,
      source: detected.source,
      currency: 'USD',
      priceText: '$4.99',
      isExact: true,
      pppPct: 100,
      methods: 'Cards, Apple Pay, Google Pay',
    };
    info.localNote = code === 'US' ? copy.noteExact(info) : copy.noteDefault(info);
    return info;
  }

  function populateSelect() {
    // Country comparison dropdown intentionally disabled so regional prices are never exposed side-by-side.
  }

  function applyToPage(explicitCode) {
    const p = getPricing(explicitCode);
    const lang = String((document.documentElement && document.documentElement.lang) || 'en').slice(0, 2).toLowerCase();
    const copy = I18N_TERMS[lang] || I18N_TERMS.en;

    document.querySelectorAll('[data-pro-price]').forEach((el) => {
      el.textContent = p.priceText;
    });
    document.querySelectorAll('[data-pro-note]').forEach((el) => {
      el.textContent = p.localNote;
    });
    document.querySelectorAll('[data-pro-cta]').forEach((el) => {
      const mode = el.getAttribute('data-pro-cta') || 'hero';
      if (mode === 'short') {
        el.textContent = `${copy.ctaPrefix} (${p.priceText}) →`;
      } else if (copy.ctaHeroSuffix) {
        el.textContent = `${copy.ctaHeroPrefix}${p.priceText}${copy.ctaHeroSuffix}`;
      } else {
        el.textContent = `${copy.ctaHeroPrefix}${p.priceText}`;
      }
    });
    document.querySelectorAll('[data-pro-heading]').forEach((el) => {
      const tpl = el.getAttribute('data-pro-heading-template');
      if (tpl) {
        el.textContent = tpl.replace('{price}', p.priceText);
      }
    });
    return p;
  }

  global.PCDeckPricing = {
    detectCountry,
    getPricing,
    setCountryOverride,
    populateSelect,
    applyToPage,
    COUNTRY_NAMES,
  };

  if (typeof document !== 'undefined') {
    const runInit = () => {
      try {
        if (global.localStorage) global.localStorage.removeItem('pcdeck_country_override');
      } catch (_) {}
      if (document.querySelector('[data-pro-price],[data-pro-cta],[data-pro-heading]')) {
        applyToPage();
      }
    };
    if (document.readyState === 'loading') {
      document.addEventListener('DOMContentLoaded', runInit);
    } else {
      runInit();
    }
  }
})(typeof window !== 'undefined' ? window : globalThis);
