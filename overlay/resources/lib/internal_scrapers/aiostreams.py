# -*- coding: utf-8 -*-
'''
	Umbrella Internal Scrapers
	AIOStreams (ported from the POV add-on, debrids/aiostreams.py)
'''

import re
from urllib.parse import urlencode
from resources.lib.modules import control
from resources.lib.modules import log_utils
from resources.lib.modules import scrape_utils
from resources.lib.debrid.aiostreams import AIOStreams

# AIOStreams parsedFile tags -> dotted tokens that source_utils.getFileType() understands
VISUAL_TAGS = {
	'dv': 'dolby.vision', 'dv only': 'dolby.vision', 'hdr10+': 'hdr10', 'hdr10': 'hdr10', 'hdr': 'hdr', 'sdr': 'sdr',
	'3d': '3d', 'h-sbs': '3d', 'h-ou': '3d', 'ai': 'ai', '10bit': '10bit', 'imax': 'imax',
}
AUDIO_TAGS = {
	'atmos': 'atmos', 'dd+': 'ddp', 'dd': 'dd', 'dts-hd ma': 'dts.hd.ma', 'dts-hd': 'dts.hd', 'dts-es': 'dts',
	'dts:x': 'dts.x', 'dts-x': 'dts.x', 'dts': 'dts', 'truehd': 'truehd', 'opus': 'opus', 'flac': 'flac', 'aac': 'aac',
}
RESOLUTIONS = {'2160p': '4K', '4k': '4K', '1440p': '1080p', '1080p': '1080p', '720p': '720p'}


def _tokens(values, table=None):
	out = []
	for value in values or []:
		value = str(value or '').strip().lower()
		if not value: continue
		out.append(table.get(value, re.sub(r'[^a-z0-9+]+', '.', value).strip('.')) if table else re.sub(r'[^a-z0-9]+', '.', value).strip('.'))
	return out


class source:
	priority = 1
	pack_capable = False # AIOStreams already returns one playable link per episode (season packs included)
	hasMovies = True
	hasEpisodes = True

	def __init__(self):
		self.language = ['en']
		self.provider = 'aiostreams'

	def sources(self, data, hostDict):
		sources = []
		if not data: return sources
		try:
			api = AIOStreams()
			if not api.configured(): return sources
			is_episode = 'tvshowtitle' in data # providers use key presence to tell episodes from movies
			media_id = (data.get('imdb') or '').strip()
			if not media_id:
				if data.get('_scrape_convention') == 'movie': return sources
				tmdb = data.get('_scrape_tmdb') or control.homeWindow.getProperty('plugin.video.umbrella.container.tmdb')
				if not tmdb: return sources
				media_id = 'tmdb:%s' % tmdb
			season = episode = None
			if is_episode:
				season, episode = int(data.get('season')), int(data.get('episode'))
			results = api.search(media_id, season, episode, timeout=self._timeout())
			if api.errors: log_utils.log('AIOStreams: %s' % api.errors, level=log_utils.LOGWARNING)
			log_utils.log('AIOStreams: %s : %ss, %s results' % (data.get('tvshowtitle') or data.get('title'), api.elapsed, len(results)), level=log_utils.LOGDEBUG)
		except Exception:
			log_utils.error()
			return sources
		sources_append = sources.append
		for item in results:
			try:
				source_dict = self._make_source(item)
				if source_dict: sources_append(source_dict)
			except Exception:
				log_utils.error()
		return sources

	@staticmethod
	def _timeout():
		try: return max(int(control.setting('scrapers.timeout')), 10)
		except Exception: return 30

	def _make_source(self, item):
		item_type = str(item.get('type') or '')
		if 'p2p' in item_type: return None # no torrent-only results
		item_get = item.get
		url = item_get('url')
		if not url: return None
		headers = item_get('requestHeaders') if item_type == 'http' else None
		if headers: url = '|'.join((url, urlencode(headers)))
		parsed = item_get('parsedFile') or {}
		parsed_get = parsed.get
		raw_name = item_get('folderName') or item_get('filename') or ''
		name = scrape_utils.clean_name(raw_name) or str(item_get('addon') or 'AIOStreams')
		service = str(item_get('service') or '')
		addon = str(item_get('addon') or '')
		indexer = str(item_get('indexer') or '')
		cached = bool(item_get('cached'))
		library = bool(item_get('library'))
		size = round((item_get('size') or 0) / 1073741824, 2)

		release = re.sub(r'[^a-z0-9]+', '.', name.lower()).strip('.')
		quality_tag = re.sub(r'[^a-z0-9]+', '.', str(parsed_get('quality') or '').lower()).strip('.')
		tags = [str(parsed_get('resolution') or '').lower(), str(parsed_get('network') or '').lower(), quality_tag,
				str(parsed_get('encode') or '').lower(),
				*_tokens(parsed_get('visualTags'), VISUAL_TAGS), *_tokens(parsed_get('audioTags'), AUDIO_TAGS),
				*(str(i) for i in (parsed_get('audioChannels') or []))]
		parts = [release] if release else []
		for tag in dict.fromkeys(i for i in tags if i):
			if '.%s.' % tag not in '.%s.' % '.'.join(parts): parts.append(tag)
		name_info = '.%s.' % '.'.join(parts)

		quality, _ = scrape_utils.get_release_quality(name_info, url)
		if quality not in ('CAM', 'SCR'):
			quality = RESOLUTIONS.get(str(parsed_get('resolution') or '').lower(), quality)

		info = [i for i in (
			service.upper() or None,
			(indexer if 'usenet' in item_type and indexer else addon).upper() or None,
			'LIBRARY' if library else ('UNCACHED' if (item_type == 'debrid' and item_get('cached') is False) else None),
			'SEASON-PACK' if parsed_get('seasonPack') else None,
		) if i]

		source_dict = {
			'provider': 'aiostreams', 'source': 'direct', 'name': name, 'name_info': name_info,
			'quality': quality, 'language': 'en', 'url': url, 'info': ' | '.join(info), 'direct': True,
			'debridonly': False, 'size': size, 'aio_service': service.lower(), 'aio_cached': cached,
			'aio_library': library, 'nzb_dl': item_get('nzbUrl') or '',
		}
		info_hash = (item_get('infoHash') or '').lower()
		if info_hash: source_dict['hash'] = info_hash
		seeders = item_get('seeders')
		if seeders: source_dict['seeders'] = seeders
		return source_dict
