#!/usr/bin/env python3
"""Offline tests for the AIOStreams scraper and AllDebrid cache check (Kodi modules are simulated)."""
import datetime, sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'scripts'))
from build import NEW_ID  # noqa: E402
ADDON = ROOT / 'build' / NEW_ID

SETTINGS = {'aiostreams.enable': 'true', 'aiostreams.uuid': 'u', 'aiostreams.password': 'p', 'aiostreams.instance': 'Custom',
			'aiostreams.custom_url': 'https://aio.example.com/', 'aiostreams.priority': '1', 'aiostreams.exclusive': 'true',
			'aiostreams.passthrough': 'false', 'aiostreams.adcache': 'true', 'aiostreams.adcache.source': 'Own instance',
			'scrapers.timeout': '20'}
for m in ('xbmc', 'xbmcaddon', 'xbmcgui', 'xbmcplugin', 'xbmcvfs'): sys.modules[m] = MagicMock()
class Addon(MagicMock):
	def getSetting(self, k): return SETTINGS.get(k, '')
	def getAddonInfo(self, k): return {'path': str(ADDON), 'profile': '/tmp/prof', 'id': NEW_ID, 'version': '0.0.0', 'name': 'x'}.get(k, '')
sys.modules['xbmcaddon'].Addon = Addon
sys.path.insert(0, str(ADDON))

from resources.lib.internal_scrapers import aiostreams as scraper
from resources.lib.debrid import aiostreams as api
from resources.lib.modules import source_utils, sources as S

FAKE = {'data': {'errors': [], 'results': [
	{'type': 'debrid', 'url': 'https://aio/playback/abc', 'service': 'alldebrid', 'addon': 'Torrentio', 'cached': True, 'size': 5368709120,
	 'folderName': 'Movie.Name.2024.2160p.UHD.BluRay.REMUX.HDR.HEVC-GRP', 'infoHash': 'ABCDEF', 'seeders': 12,
	 'parsedFile': {'resolution': '2160p', 'quality': 'BluRay REMUX', 'encode': 'HEVC', 'visualTags': ['HDR10+', 'DV'],
					'audioTags': ['Atmos', 'DD+'], 'audioChannels': ['7.1']}},
	{'type': 'http', 'url': 'https://cdn/f', 'requestHeaders': {'Referer': 'https://a.b'}, 'filename': 'Show S01E02 1080p WEB-DL',
	 'size': 1073741824, 'parsedFile': {'resolution': '1080p', 'quality': 'WEB-DL', 'seasonPack': True}},
	{'type': 'p2p', 'url': 'magnet:?xt=1', 'parsedFile': {}},
	{'type': 'usenet', 'url': 'https://u/x', 'indexer': 'NZBgeek', 'filename': 'Movie 2024 CAM', 'parsedFile': {'quality': 'CAM'}},
	{'type': 'debrid', 'url': 'https://aio/playback/z', 'service': 'torbox', 'cached': True, 'infoHash': 'BBB', 'folderName': 'x', 'parsedFile': {}},
]}}
calls = []
class Resp:
	ok = True; reason = ''; elapsed = datetime.timedelta(seconds=1)
	def json(self): return FAKE
api.aio_session.get = lambda url, **kw: (calls.append((url, kw['params'])) or Resp())

# scraper: movie and episode
movie = scraper.source().sources({'title': 'Movie Name', 'year': '2024', 'imdb': 'tt123'}, [])
assert len(movie) == 4 and all(m['direct'] and m['provider'] == 'aiostreams' for m in movie), movie
assert movie[0]['quality'] == '4K' and movie[2]['quality'] == 'CAM' and 'Referer=' in movie[1]['url']
assert eval(repr(movie)) == movie  # provider cache round trip
assert 'DOLBY-VISION' in source_utils.getFileType(name_info=movie[0]['name_info'])
scraper.source().sources({'tvshowtitle': 'Show', 'title': 'Ep', 'year': '2020', 'imdb': 'tt9', 'season': '01', 'episode': '2'}, [])
assert calls[-1][1]['id'] == 'tt9:1:2' and calls[-1][1]['type'] == 'series'

# own-instance AllDebrid cache check keeps only cached alldebrid hashes
assert api.check_ad_cache_own('tt1', '1', '2') == ['abcdef']

# ad_cached_hashes / ad_cache_chk_list
class Win:
	def getProperty(self, k): return {'imdb': 'tt1', 'season': '2', 'episode': '3'}[k]
S.homeWindow = Win()
fs = MagicMock(); fs.mediatype = 'episode'; fs.imdbProperty = 'imdb'; fs.seasonProperty = 'season'; fs.episodeProperty = 'episode'
fs.aio_ran, fs.aio_cached_hashes = True, {'abcdef'}
fs.ad_cached_hashes = lambda: S.Sources.ad_cached_hashes(fs)
out = S.Sources.ad_cache_chk_list(fs, [{'hash': 'abcdef'}, {'hash': 'zzz'}, {'hash': 'ABCDEF', 'package': 'season'}], [])
assert [i['source'] for i in out] == ['cached torrent', 'unchecked', 'cached (pack) torrent'], out
SETTINGS['aiostreams.adcache'] = 'false'
assert S.Sources.ad_cached_hashes(fs) == set()
assert S.Sources.aio_active() is True
print('tests ok')
