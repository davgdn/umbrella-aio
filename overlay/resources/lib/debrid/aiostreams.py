# -*- coding: utf-8 -*-
"""
	Umbrella Add-on
	AIOStreams client: search, link resolution and "save to cloud" transfer.
	Ported from the POV add-on (debrids/aiostreams.py).
"""

from urllib.parse import parse_qsl
import requests
from resources.lib.modules import control
from resources.lib.modules import log_utils
from resources.lib.modules.client import randomagent

getSetting = control.setting
aio_icon = control.joinPath(control.artPath(), 'aiostreams.png')

TIMEOUT = 30

# (setting value, url).  "Custom" takes its url from the aiostreams.custom_url setting.
INSTANCES = (
	('Kuu', 'https://aiostreams.stremio.ru'),
	('Custom', ''),
	('Viren', 'https://aiostreams.viren070.me'),
	('Yeb', 'https://aiostreams.fortheweak.cloud'),
	('Midnight', 'https://aiostreamsfortheweebsstable.midnightignite.me'),
)

aio_session = requests.Session()
aio_session.mount('https://', requests.adapters.HTTPAdapter(max_retries=1))
aio_session.mount('http://', requests.adapters.HTTPAdapter(max_retries=1))


class AIOStreams:
	name = 'AIOStreams'

	def __init__(self):
		self.username = (getSetting('aiostreams.uuid') or '').strip()
		self.password = (getSetting('aiostreams.password') or '').strip()
		self.timeout = TIMEOUT
		self.elapsed = None
		self.errors = None

	def configured(self):
		return bool(self.username and self.password and self.instance_url())

	def instance_url(self):
		instance = getSetting('aiostreams.instance') or INSTANCES[0][0]
		if instance == 'Custom': url = getSetting('aiostreams.custom_url') or ''
		else: url = dict(INSTANCES).get(instance) or INSTANCES[0][1]
		return url.strip().rstrip('/')

	def _basic_auth(self):
		# requests encodes str credentials as latin-1, so hand it utf-8 bytes
		return tuple(i.encode('utf-8') for i in (self.username, self.password))

	@staticmethod
	def _split_headers(url):
		base_url, *headers = url.rsplit('|', 1)
		try: req_headers = dict(parse_qsl(*headers))
		except Exception: req_headers = {}
		if not any(x.lower() == 'user-agent' for x in req_headers): req_headers['User-Agent'] = randomagent()
		return base_url, headers, req_headers

	def search(self, media_id, season=None, episode=None, timeout=None):
		"""Return the raw AIOStreams result list (empty on any error)."""
		scrape_results = []
		self.elapsed, self.errors = None, None
		if episode: params = {'type': 'series', 'id': '%s:%s:%s' % (media_id, season, episode)}
		else: params = {'type': 'movie', 'id': '%s' % media_id}
		params['requiredFields'] = 'parsedFile'
		try:
			search_link = '%s/api/v1/search' % self.instance_url()
			response = aio_session.get(search_link, params=params, auth=self._basic_auth(), timeout=timeout or self.timeout)
			self.elapsed = round(response.elapsed.total_seconds(), 3)
			if not response.ok: raise Exception(response.reason)
			results = response.json()['data']
			self.errors = [': '.join(str(v) for v in i.values()) for i in (results.get('errors') or [])]
			scrape_results.extend(results.get('results') or [])
		except Exception as e:
			log_utils.log('AIOStreams search error: %s: %s' % (type(e), e), level=log_utils.LOGWARNING)
		return scrape_results

	def unrestrict_link(self, url):
		"""Follow redirects and return the final playable url (request headers are kept after the "|")."""
		try:
			base_url, headers, req_headers = self._split_headers(url)
			# some servers do not accept HEAD requests, so GET + stream
			with aio_session.get(base_url, headers=req_headers, stream=True, timeout=self.timeout) as response:
				if not response.ok: raise Exception(response.reason)
				final_url = response.url
			if headers: return '|'.join((final_url, *headers))
			return final_url
		except Exception as e:
			log_utils.log('AIOStreams unrestrict_link error: %s: %s' % (type(e), e), level=log_utils.LOGWARNING)
		return None

	def create_transfer(self, url):
		"""Touch the stream so the underlying debrid adds the file to the user's cloud."""
		try:
			base_url, _, req_headers = self._split_headers(url)
			with aio_session.get(base_url, headers=req_headers, stream=True, timeout=self.timeout) as response:
				if not response.ok: return None
				chunk = next(response.iter_content(chunk_size=1048576), b'')
			return bool(len(chunk))
		except Exception as e:
			log_utils.log('AIOStreams create_transfer error: %s: %s' % (type(e), e), level=log_utils.LOGWARNING)
		return None

	def add_to_cloud(self, url):
		"""UI wrapper used by the source-select context menu."""
		result = self.create_transfer(url)
		if result: control.notification(message='Sent to the AIOStreams cloud', icon=aio_icon)
		else: control.notification(message='AIOStreams: unable to add to cloud', icon='ERROR')
		return result


# --- AllDebrid cache check (ported from POV alldebrid_api.aio_check_cache) -----------------------------------------
# AllDebrid removed its magnet/instant endpoint, so POV asks a public AIOStreams instance which torrent hashes are
# cached on AllDebrid.  The request is anonymous: it only sends the IMDb id (+season/episode) and a fixed demo
# configuration (AIOStreams' built-in static demo key), never the user's own AIOStreams or AllDebrid credentials.
CACHE_CHECK_URL = 'https://aiostreams.fortheweak.cloud/api/v1/search'
CACHE_CHECK_TIMEOUT = (3.05, 6.05)
CACHE_CHECK_CONFIG = (
	{'services': [{'id': 'alldebrid', 'enabled': True, 'credentials': {'apiKey': 'staticDemoApikeyPrem'}}],
	 'presets': [{'type': 'mediafusion',
	              'instanceId': '5b8',
	              'enabled': True,
	              'options': {'name': 'MediaFusion',
	                          'timeout': 6500,
	                          'resources': ['stream'],
	                          'useCachedResultsOnly': True,
	                          'enableWatchlistCatalogs': False,
	                          'downloadViaBrowser': False,
	                          'contributorStreams': False,
	                          'certificationLevelsFilter': [],
	                          'nudityFilter': [],
	                          'mediaTypes': []}},
	             {'type': 'stremthruTorz',
	              'instanceId': '548',
	              'enabled': True,
	              'options': {'name': 'StremThru Torz',
	                          'timeout': 6500,
	                          'resources': ['stream'],
	                          'mediaTypes': [],
	                          'includeP2P': False,
	                          'useMultipleInstances': False}}],
	 'formatter': {'id': 'torrentio', 'definition': {'name': '', 'description': ''}},
	 'sortCriteria': {'global': []},
	 'deduplicator': {'enabled': False,
	                  'keys': ['infoHash'],
	                  'multiGroupBehaviour': 'aggressive',
	                  'cached': 'single_result',
	                  'uncached': 'per_service',
	                  'p2p': 'single_result',
	                  'excludeAddons': []},
	 'excludeUncached': True}
)

from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
_cache_session = requests.Session()
_cache_session.mount('https://', HTTPAdapter(max_retries=Retry(total=None, status=1, status_forcelist=(429,), backoff_factor=1)))


def check_ad_cache(imdb, season=None, episode=None):
	"""Return the lowercase info hashes that AllDebrid has cached for this title (None on error)."""
	import json
	from base64 import b64encode
	if not imdb: return None
	headers = {'x-aiostreams-user-data': b64encode(json.dumps(CACHE_CHECK_CONFIG).encode('utf-8')).decode('ascii')}
	if str(season).isdigit() and str(episode).isdigit(): params = {'type': 'series', 'id': '%s:%s:%s' % (imdb, season, episode)}
	else: params = {'type': 'movie', 'id': '%s' % imdb}
	try:
		response = _cache_session.get(CACHE_CHECK_URL, params=params, headers=headers, timeout=CACHE_CHECK_TIMEOUT)
		if not response.ok: raise Exception(response.reason)
		files = response.json()['data']['results']
		return [str(f['infoHash']).lower() for f in files if f.get('cached') and f.get('infoHash')]
	except Exception as e:
		log_utils.log('AIOStreams AllDebrid cache check error: %s: %s' % (type(e), e), level=log_utils.LOGWARNING)
	return None


def check_ad_cache_own(imdb, season=None, episode=None):
	"""Same check against the user's own instance: reads the `cached` flag of its AllDebrid results.
	Uses the UUID/password already configured, so no API key or demo config leaves the add-on."""
	api = AIOStreams()
	if not imdb or not api.configured(): return None
	has_episode = str(season).isdigit() and str(episode).isdigit()
	results = api.search(imdb, season if has_episode else None, episode if has_episode else None)
	return [str(i['infoHash']).lower() for i in results
			if i.get('cached') and i.get('infoHash') and str(i.get('service') or '').lower() == 'alldebrid']
