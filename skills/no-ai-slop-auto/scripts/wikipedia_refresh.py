"""Refresh local Wikipedia reference text at most once per 30 days per source."""
import argparse
import json
import os
from pathlib import Path
import tempfile
import time
from urllib.parse import urlencode
from urllib.request import Request, urlopen

INTERVAL = 30 * 24 * 60 * 60
SOURCES = {
    'en': ('en.wikipedia.org', 'Wikipedia:Signs of AI writing'),
    'ru': ('ru.wikipedia.org', 'Википедия:Признаки сгенерированности текста'),
}


def fetch(lang):
    host, title = SOURCES[lang]
    query = urlencode({'action': 'query', 'prop': 'extracts|revisions',
                       'explaintext': 1, 'rvprop': 'ids|timestamp',
                       'titles': title, 'format': 'json', 'formatversion': 2})
    request = Request('https://' + host + '/w/api.php?' + query,
                      headers={'User-Agent': 'no-ai-slop-auto/1.0 (editorial reference refresh)'})
    with urlopen(request, timeout=15) as response:
        data = json.loads(response.read(2_000_001))
    page = data['query']['pages'][0]
    text = page['extract']
    revision = page['revisions'][0]
    if not isinstance(text, str) or not text.strip():
        raise ValueError('empty extract')
    return {'text': text, 'revision': revision['revid'], 'revision_time': revision['timestamp']}


def refresh(cache_file, now=None, fetcher=fetch):
    now = time.time() if now is None else now
    try:
        cache = json.loads(cache_file.read_text(encoding='utf-8'))
        if not isinstance(cache, dict):
            cache = {}
    except (OSError, ValueError):
        cache = {}
    result = {}
    for lang in SOURCES:
        entry = cache.get(lang)
        if not isinstance(entry, dict):
            entry = {}
        last = entry.get('last_attempt')
        if not isinstance(last, (int, float)) or now < last or now - last >= INTERVAL:
            entry['last_attempt'] = now
            try:
                entry.update(fetcher(lang))
                entry['last_success'] = now
                entry['status'] = 'updated'
            except (OSError, ValueError, KeyError, IndexError, TypeError):
                entry['status'] = 'unavailable'
        result[lang] = entry
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(dir=cache_file.parent, prefix='.wikipedia-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(result, out, ensure_ascii=False)
        os.replace(temp_name, cache_file)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--offline', action='store_true', help='Read the cache without network access')
    args = parser.parse_args()
    cache_dir = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache')
    cache_file = cache_dir / 'no-ai-slop-auto' / 'wikipedia.json'
    try:
        result = json.loads(cache_file.read_text(encoding='utf-8')) if args.offline else refresh(cache_file)
    except (OSError, ValueError):
        print('Wikipedia cache unavailable; use built-in checks only.')
        return
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    main()
