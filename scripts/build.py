#!/usr/bin/env python3
"""
Build the renamed Umbrella fork from an upstream Umbrella checkout.

    upstream addon folder  ->  + patches/aiostreams.patch   (edits to existing upstream files)
                           ->  + overlay/                   (new files: AIOStreams client/scraper, help, icon)
                           ->  + fork_assets/               (new strings, changelog entry)
                           ->  rename addon id, name and update-check URL
                           ->  zips/ + addons.xml (a Kodi repository served from this GitHub repo)

Usage:
    python scripts/build.py --upstream PATH_TO/matrix/plugin.video.umbrella --github USER/REPO
"""
import argparse
import hashlib
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# ---- fork identity: change these two lines to rename the addon -------------------------------------------------
NEW_ID = 'plugin.video.umbrellaaio'
NEW_NAME = 'Umbrella AIO'
# -----------------------------------------------------------------------------------------------------------------
UPSTREAM_ID = 'plugin.video.umbrella'
REPO_ID = 'repository.umbrellaaio'
REPO_VERSION = '1.0.0'
BRANCH = 'main'
SKIP_NAMES = {'Thumbs.db', '__pycache__', '.git', '.gitignore', '.DS_Store'}
BINARY_EXT = {'.png', '.jpg', '.jpeg', '.gif', '.ico', '.zip', '.ttf', '.otf', '.woff', '.woff2', '.db', '.mp3', '.mp4',
              '.pyc', '.bmp', '.webp', '.so', '.dll'}
# The id inside upstream URLs (".../matrix/plugin.video.umbrella/...") must stay: they point to upstream's files.
ID_RE = re.compile(r'(?<!matrix/)' + re.escape(UPSTREAM_ID) + r'(?![A-Za-z0-9])')


def log(msg):
	print('[build] ' + msg, flush=True)


def copy_upstream(src, dst):
	if dst.exists(): shutil.rmtree(dst)
	shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*SKIP_NAMES))


def apply_patch(addon_dir):
	patch_file = ROOT / 'patches' / 'aiostreams.patch'
	result = subprocess.run(['patch', '-p1', '--no-backup-if-mismatch', '-d', str(addon_dir), '-i', str(patch_file)],
							capture_output=True, text=True)
	print(result.stdout.strip())
	if result.returncode != 0:
		print(result.stderr.strip())
		rejects = sorted(str(p.relative_to(addon_dir)) for p in addon_dir.rglob('*.rej'))
		log('PATCH FAILED. The upstream code changed where our AIOStreams edits go. Rejected hunks: %s' % (rejects or 'unknown'))
		for rej in addon_dir.rglob('*.rej'):
			print('--- %s' % rej.relative_to(addon_dir))
			print(rej.read_text(encoding='utf-8', errors='replace'))
		sys.exit(2)
	if 'fuzz' in result.stdout: log('warning: some hunks applied with fuzz, review the diff of this build')


def trust_resolved_urls(addon_dir):
	"""AIOStreams/StremThru links can lack a video extension, so Umbrella's "is this URL playable?" check must let
	links resolved by our provider through (self.url_trusted).  Done by pattern instead of patch hunks because
	upstream rewrites these lines often (6.8.04 replaced the inline check with playable_url())."""
	path = addon_dir / 'resources' / 'lib' / 'modules' / 'sources.py'
	text = path.read_text(encoding='utf-8')
	text, n_new = re.subn(r'(?<!# )if not playable_url\(self\.url, video_extensions\)',
						  'if not (self.url_trusted or playable_url(self.url, video_extensions))', text)
	text, n_old = re.subn(r'(?<!# )if not any\(x in self\.url\.lower\(\) for x in video_extensions\)',
						  'if not (self.url_trusted or any(x in self.url.lower() for x in video_extensions))', text)
	if n_new + n_old != 3:
		sys.exit('Expected 3 playable-url checks in sources.py, found %d: upstream changed them again, update trust_resolved_urls()' % (n_new + n_old))
	path.write_text(text, encoding='utf-8')
	log('playable-url checks now honour url_trusted (3 places)')


def apply_overlay(addon_dir):
	overlay = ROOT / 'overlay'
	for path in sorted(overlay.rglob('*')):
		if path.is_file():
			target = addon_dir / path.relative_to(overlay)
			target.parent.mkdir(parents=True, exist_ok=True)
			shutil.copyfile(path, target)


def append_strings(addon_dir):
	po = addon_dir / 'resources' / 'language' / 'resource.language.en_gb' / 'strings.po'
	snippet = (ROOT / 'fork_assets' / 'strings_aio.po').read_text(encoding='utf-8')
	text = po.read_text(encoding='utf-8')
	first_id = re.search(r'msgctxt "(#\d+)"', snippet).group(1)
	if 'msgctxt "%s"' % first_id in text:
		log('strings already present, skipping')
		return
	for new_id in re.findall(r'msgctxt "(#\d+)"', snippet):
		if 'msgctxt "%s"' % new_id in text:
			sys.exit('String id %s is now used by upstream: renumber fork_assets/strings_aio.po and settings.xml labels' % new_id)
	po.write_text(text.rstrip('\n') + '\n\n' + snippet.strip('\n') + '\n', encoding='utf-8')


def prepend_changelog(addon_dir):
	path = addon_dir / 'changelog.txt'
	entry = (ROOT / 'fork_assets' / 'changelog_aio.txt').read_text(encoding='utf-8')
	path.write_text(entry + path.read_text(encoding='utf-8'), encoding='utf-8')


def rename(addon_dir):
	changed = 0
	for path in addon_dir.rglob('*'):
		if not path.is_file() or path.suffix.lower() in BINARY_EXT: continue
		try: text = path.read_bytes().decode('utf-8')
		except UnicodeDecodeError: continue
		new_text, n = ID_RE.subn(NEW_ID, text)
		if n:
			path.write_bytes(new_text.encode('utf-8'))
			changed += 1
	log('renamed %s -> %s in %d files' % (UPSTREAM_ID, NEW_ID, changed))


def fix_metadata(addon_dir, github):
	addon_xml = addon_dir / 'addon.xml'
	text = addon_xml.read_text(encoding='utf-8')
	text, n = re.subn(r'(<addon id="%s" name=")[^"]*(")' % re.escape(NEW_ID), r'\g<1>%s\g<2>' % NEW_NAME, text, count=1)
	if n != 1: sys.exit('addon.xml root element not found')
	text = re.sub(r'(<source>)[^<]*(</source>)', r'\g<1>https://github.com/%s\g<2>' % github, text, count=1)
	addon_xml.write_text(text, encoding='utf-8')
	# the in-addon "new version available" check must read this fork's addons.xml, not upstream's addon.xml
	service = addon_dir / 'service.py'
	text = service.read_text(encoding='utf-8')
	url = 'https://raw.githubusercontent.com/%s/%s/addons.xml' % (github, BRANCH)
	text, n = re.subn(r"'https://raw\.githubusercontent\.com/[^']*matrix/%s/addon\.xml'" % re.escape(UPSTREAM_ID), "'%s'" % url, text)
	log('update check redirected to the fork (%d urls)' % n)
	service.write_text(text, encoding='utf-8')


def read_version(addon_dir):
	return re.search(r'<addon id="[^"]+" name="[^"]*" provider-name="[^"]*" version="([^"]+)"',
					 (addon_dir / 'addon.xml').read_text(encoding='utf-8')).group(1)


def set_version(addon_dir, version):
	path = addon_dir / 'addon.xml'
	text = path.read_text(encoding='utf-8')
	text = re.sub(r'(<addon id="%s" name="[^"]*" provider-name="[^"]*" version=")[^"]+(")' % re.escape(NEW_ID), r'\g<1>%s\g<2>' % version, text, count=1)
	path.write_text(text, encoding='utf-8')


def make_zip(folder, zip_path):
	"""Deterministic zip (fixed timestamps, sorted entries) so an unchanged build produces identical bytes."""
	zip_path.parent.mkdir(parents=True, exist_ok=True)
	for old in zip_path.parent.glob('*.zip'): old.unlink()
	with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
		for path in sorted(folder.rglob('*')):
			if not path.is_file() or '__pycache__' in path.parts: continue
			info = zipfile.ZipInfo('%s/%s' % (folder.name, path.relative_to(folder).as_posix()), date_time=(2000, 1, 1, 0, 0, 0))
			info.external_attr = 0o644 << 16
			info.compress_type = zipfile.ZIP_DEFLATED
			z.writestr(info, path.read_bytes())
	log('wrote %s (%.1f MB)' % (zip_path.relative_to(ROOT), zip_path.stat().st_size / 1048576))


def make_repository_addon(build_dir, github):
	repo_dir = build_dir / REPO_ID
	if repo_dir.exists(): shutil.rmtree(repo_dir)
	repo_dir.mkdir(parents=True)
	base = 'https://raw.githubusercontent.com/%s/%s' % (github, BRANCH)
	(repo_dir / 'addon.xml').write_text('''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<addon id="{rid}" name="{name} Repo" version="{ver}" provider-name="{owner}">
	<extension point="xbmc.addon.repository" name="{name} Repo">
		<dir>
			<info compressed="false">{base}/addons.xml</info>
			<checksum>{base}/addons.xml.md5</checksum>
			<datadir zip="true">{base}/zips/</datadir>
		</dir>
	</extension>
	<extension point="xbmc.addon.metadata">
		<summary>{name} repository</summary>
		<description>Updates for {name}, an Umbrella fork with AIOStreams.</description>
		<platform>all</platform>
	</extension>
</addon>
'''.format(rid=REPO_ID, name=NEW_NAME, ver=REPO_VERSION, owner=github.split('/')[0], base=base), encoding='utf-8')
	icon = ROOT / 'overlay' / 'resources' / 'artwork' / 'umbrella' / 'aiostreams.png'
	if icon.exists(): shutil.copyfile(icon, repo_dir / 'icon.png')
	return repo_dir


def write_addons_xml(addon_dir, repo_dir):
	parts = []
	for folder in (addon_dir, repo_dir):
		text = (folder / 'addon.xml').read_text(encoding='utf-8')
		parts.append(re.sub(r'^\s*<\?xml[^>]*\?>\s*', '', text).strip())
	xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n' + '\n'.join(parts) + '\n</addons>\n'
	(ROOT / 'addons.xml').write_text(xml, encoding='utf-8')
	(ROOT / 'addons.xml.md5').write_text(hashlib.md5(xml.encode('utf-8')).hexdigest(), encoding='utf-8')


def main():
	ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
	ap.add_argument('--upstream', required=True, help='path of the upstream plugin.video.umbrella folder')
	ap.add_argument('--github', default='TU_USUARIO/umbrella-aio', help='USER/REPO of this fork on GitHub')
	ap.add_argument('--version', help='override the add-on version (default: same as upstream)')
	ap.add_argument('--build-dir', default=str(ROOT / 'build'))
	args = ap.parse_args()
	upstream = Path(args.upstream).resolve()
	if not (upstream / 'addon.xml').exists(): sys.exit('%s is not an Umbrella addon folder' % upstream)
	build_dir = Path(args.build_dir).resolve()
	addon_dir = build_dir / NEW_ID
	build_dir.mkdir(parents=True, exist_ok=True)

	upstream_version = read_version(upstream)
	log('upstream Umbrella %s' % upstream_version)
	copy_upstream(upstream, addon_dir)
	apply_patch(addon_dir)
	trust_resolved_urls(addon_dir)
	apply_overlay(addon_dir)
	append_strings(addon_dir)
	prepend_changelog(addon_dir)
	rename(addon_dir)
	fix_metadata(addon_dir, args.github)
	if args.version: set_version(addon_dir, args.version)
	version = read_version(addon_dir)

	zips = ROOT / 'zips'
	make_zip(addon_dir, zips / NEW_ID / ('%s-%s.zip' % (NEW_ID, version)))
	repo_dir = make_repository_addon(build_dir, args.github)
	make_zip(repo_dir, zips / REPO_ID / ('%s-%s.zip' % (REPO_ID, REPO_VERSION)))
	write_addons_xml(addon_dir, repo_dir)
	(ROOT / 'upstream_version.txt').write_text(upstream_version + '\n', encoding='utf-8')
	log('done: %s %s (upstream %s)' % (NEW_ID, version, upstream_version))


if __name__ == '__main__':
	main()
