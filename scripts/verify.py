#!/usr/bin/env python3
"""Sanity checks on a built addon (run by CI after every build)."""
import re, sys
import xml.dom.minidom as minidom
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from build import NEW_ID, NEW_NAME  # noqa: E402

addon = ROOT / 'build' / NEW_ID
errors = []
def check(cond, msg):
	if not cond: errors.append(msg)

# 1. every python file compiles
for py in addon.rglob('*.py'):
	try: compile(py.read_bytes(), str(py), 'exec')
	except Exception as e: errors.append('compile error %s: %s' % (py.relative_to(addon), e))

# 2. xml files are well formed. Files we touch must parse; others only warn (upstream ships a broken blind_scrape.xml)
TOUCHED = {'addon.xml', 'resources/settings.xml', 'resources/skins/Default/1080i/source_results.xml',
		   'resources/skins/Default/1080i/uncached_results.xml'}
for xml in sorted(TOUCHED | {p.relative_to(addon).as_posix() for p in (addon / 'resources/skins').rglob('*.xml')}):
	try: minidom.parse(str(addon / xml))
	except Exception as e:
		if xml in TOUCHED: errors.append('xml error %s: %s' % (xml, e))
		else: print('warning: %s does not parse (%s); not touched by the fork' % (xml, e))

# 3. identity
text = (addon / 'addon.xml').read_text(encoding='utf-8')
check('<addon id="%s" name="%s"' % (NEW_ID, NEW_NAME) in text, 'addon.xml id/name not renamed')
leftovers = []
for path in addon.rglob('*'):
	if path.is_file() and path.suffix.lower() not in {'.png', '.jpg', '.gif', '.ico', '.zip', '.db', '.ttf'}:
		try: body = path.read_text(encoding='utf-8')
		except UnicodeDecodeError: continue
		if re.search(r'(?<!matrix/)plugin\.video\.umbrella(?![A-Za-z0-9])', body): leftovers.append(str(path.relative_to(addon)))
check(not leftovers, 'old addon id left in: %s' % leftovers[:5])
check(not list(addon.rglob('*.rej')) and not list(addon.rglob('*.orig')), 'patch rejects/orig files present')

# 4. AIOStreams pieces are all there
sources = (addon / 'resources/lib/modules/sources.py').read_text(encoding='utf-8')
for marker, minimum in (('aio_active', 4), ('url_trusted', 5), ('ad_cached_hashes', 2), ('aio_passthrough', 2), ("'aiostreams'", 5)):
	check(sources.count(marker) >= minimum, 'sources.py: marker %r found %d times, expected >= %d' % (marker, sources.count(marker), minimum))
check(len(re.findall(r'if not \(self\.url_trusted or ', sources)) == 3, 'sources.py: the 3 playable-url checks do not honour url_trusted')
check(not re.search(r'(?<!# )if not playable_url\(self\.url|(?<!# )if not any\(x in self\.url\.lower\(\) for x in video_extensions\)', sources), 'sources.py: unwrapped playable-url check left')
check('aiostreams' in (addon / 'resources/lib/internal_scrapers/__init__.py').read_text(encoding='utf-8'), 'scraper not registered')
for f in ('resources/lib/debrid/aiostreams.py', 'resources/lib/internal_scrapers/aiostreams.py', 'resources/help/AIOStreams.txt',
		  'resources/artwork/umbrella/aiostreams.png'):
	check((addon / f).exists(), 'missing %s' % f)

# 5. every settings label/heading id exists in the strings file
po = (addon / 'resources/language/resource.language.en_gb/strings.po').read_text(encoding='utf-8')
ids = re.findall(r'msgctxt "#(\d+)"', po)
check(not {i for i in ids if int(i) >= 90000 and ids.count(i) > 1}, 'duplicate fork string ids in strings.po')
settings = (addon / 'resources/settings.xml').read_text(encoding='utf-8')
used = set(re.findall(r'label="(\d+)"', settings)) | set(re.findall(r'<heading>(\d+)</heading>', settings))
check(not [i for i in used if i not in set(ids)], 'settings.xml uses ids missing from strings.po: %s' % sorted(i for i in used if i not in set(ids)))
setting_ids = re.findall(r'<setting id="([^"]+)"', settings)
check(len(setting_ids) == len(set(setting_ids)), 'duplicate setting ids: %s' % sorted({i for i in setting_ids if setting_ids.count(i) > 1}))
for sid in ('aiostreams.enable', 'aiostreams.instance', 'aiostreams.uuid', 'aiostreams.password', 'aiostreams.adcache', 'sources.aiostreams.color'):
	check('<setting id="%s"' % sid in settings, 'settings.xml missing %s' % sid)

if errors:
	print('VERIFY FAILED:'); [print(' -', e) for e in errors]; sys.exit(1)
print('verify ok: %s %s' % (NEW_ID, re.search(r'version="([^"]+)">', text).group(1)))
