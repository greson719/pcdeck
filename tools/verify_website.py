import glob
import hashlib
import json
import os
import re
import sys

def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()

site_htmls = glob.glob('website/**/*.html', recursive=True) + [
    f for f in glob.glob('*.html') + glob.glob('*/*.html') + glob.glob('*/*/*.html')
    if not any(f.startswith(p) for p in ('android_app', '.venv', 'build', 'dist', 'static', 'website'))
]
print(f'Total HTML files to verify: {len(site_htmls)}')

issues = []

for h in site_htmls:
    with open(h, 'r', encoding='utf-8') as f:
        content = f.read()

    # Check viewport tag
    if 'name="viewport"' not in content and "name='viewport'" not in content:
        issues.append(f'{h}: Missing viewport meta tag')

    # Check nav-toggle if header is present
    if '<header class="top">' in content:
        if 'id="nav-toggle"' not in content:
            issues.append(f'{h}: Missing nav-toggle button in header')
        if 'id="mobile-menu"' not in content:
            issues.append(f'{h}: Missing mobile-menu drawer in header')
        if 'toggle.addEventListener' not in content:
            issues.append(f'{h}: Missing mobile-menu script')

    # Check for unclosed tags
    if content.count('<header') != content.count('</header>'):
        issues.append(f'{h}: Mismatched <header> tags')
    if content.count('<main') != content.count('</main>'):
        issues.append(f'{h}: Mismatched <main> tags')
    if content.count('<footer') != content.count('</footer>'):
        issues.append(f'{h}: Mismatched <footer> tags')

# Check guide.css
with open('website/guide.css', 'r', encoding='utf-8') as f:
    css = f.read()

for var in ['--accent', '--fg', '--bg', '--paper', '--signal', '--shell']:
    if f'{var}:' not in css:
        issues.append(f'guide.css: Missing definition for {var}')

# Check index.html tokens
with open('website/index.html', 'r', encoding='utf-8') as f:
    index_html = f.read()

for var in ['--accent:', '--fg:', '--bg:', '--paper:', '--signal:']:
    if var not in index_html:
        issues.append(f'index.html: Missing definition for {var}')

# Check no fixed pixel columns wider than 300px
grid_matches = re.findall(r'repeat\(auto-fit,\s*minmax\(([^,]+),', index_html)
for m in grid_matches:
    m = m.strip()
    if m.endswith('px'):
        val = int(m.replace('px', ''))
        if val > 280:
            issues.append(f'index.html: Found grid minmax with hardcoded px > 280px: {m}')

# --- Metadata, checksum, size, and price consistency checks ---
with open('website/version.json', 'r', encoding='utf-8') as f:
    meta = json.load(f)

expected_ver = meta['versionName']
expected_code = str(meta['versionCode'])
expected_exe_size = meta['exeSize']
expected_apk_size = meta['apkSize']
expected_pub = meta['publishedAt']

# Verify api/version.js matches website/version.json
with open('website/api/version.js', 'r', encoding='utf-8') as f:
    api_js = f.read()
for label, val in [
    ('versionCode', expected_code),
    ('versionName', f'"{expected_ver}"'),
    ('exeSize', f'"{expected_exe_size}"'),
    ('apkSize', f'"{expected_apk_size}"'),
    ('publishedAt', f'"{expected_pub}"'),
]:
    if not re.search(rf'{label}:\s*{re.escape(val)}', api_js):
        issues.append(f'website/api/version.js: {label} does not match website/version.json ({val})')

# Verify published SHA-256 checksums and byte counts match shipped binaries
for bin_name in ('PCDeck.apk', 'PCDeck.exe'):
    bin_path = os.path.join('website', bin_name)
    if not os.path.exists(bin_path):
        continue
    digest = _sha256(bin_path)
    byte_str = f'{os.path.getsize(bin_path):,} BYTES'
    for page in ('website/index.html', 'website/download/index.html', 'website/security/index.html'):
        with open(page, 'r', encoding='utf-8') as f:
            page_txt = f.read()
        if digest not in page_txt:
            issues.append(f'{page}: Missing current SHA-256 for {bin_name} ({digest})')
        if byte_str not in page_txt:
            issues.append(f'{page}: Missing current byte count for {bin_name} ({byte_str})')
        if 'PCDeck.aab' in page_txt:
            issues.append(f'{page}: Contains non-public PCDeck.aab checksum entry')

# Guard against stale sizes, old $3.99 PCDeck price in llms.txt, and stale softwareVersion
stale_pat = re.compile(r'36\.8\s*MB|37\.5\s*MB|37,5\s*Mo|983\s*KB|38,756,175|1,014,612', re.I)
for root_dir, dirs, files in os.walk('website'):
    dirs[:] = [d for d in dirs if d != '.git']
    for fn in files:
        if not fn.endswith(('.html', '.json', '.txt', '.js')):
            continue
        fp = os.path.join(root_dir, fn)
        with open(fp, 'r', encoding='utf-8', errors='replace') as f:
            txt = f.read()
        hits = stale_pat.findall(txt)
        if hits:
            issues.append(f'{fp}: Stale size/byte reference(s): {sorted(set(hits))}')
        if fn.endswith('.html'):
            for sv in re.findall(r'"softwareVersion"\s*:\s*"([^"]+)"', txt):
                if sv != expected_ver:
                    issues.append(f'{fp}: softwareVersion "{sv}" != version.json "{expected_ver}"')

with open('website/llms.txt', 'r', encoding='utf-8') as f:
    llms_txt = f.read()
if '$3.99' in llms_txt:
    issues.append('website/llms.txt: Contains stale $3.99 price')

if issues:
    print('ISSUES FOUND:')
    for i in issues:
        print(' -', i)
    sys.exit(1)
else:
    print('ALL RESPONSIVENESS AND INTEGRITY CHECKS PASSED!')
