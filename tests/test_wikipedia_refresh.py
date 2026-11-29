"""Tests for the monthly reference cache; no network requests."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('refresh', ROOT / 'skills/no-ai-slop-auto/scripts/wikipedia_refresh.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class RefreshTests(unittest.TestCase):
    def test_monthly_refresh_and_reuse(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cache.json'
            calls = []
            def fetch(lang):
                calls.append(lang)
                return {'text': lang + str(len(calls)), 'revision': len(calls)}
            first = module.refresh(path, now=100, fetcher=fetch)
            self.assertEqual(calls, ['en', 'ru'])
            second = module.refresh(path, now=100 + module.INTERVAL - 1, fetcher=fetch)
            self.assertEqual(calls, ['en', 'ru'])
            self.assertEqual(first, second)
            third = module.refresh(path, now=100 + module.INTERVAL, fetcher=fetch)
            self.assertEqual(calls, ['en', 'ru', 'en', 'ru'])
            self.assertNotEqual(first['en']['text'], third['en']['text'])

    def test_failure_preserves_old_text_and_limits_retries(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cache.json'
            module.refresh(path, now=100, fetcher=lambda lang: {'text': lang, 'revision': 1})
            calls = []
            def fail(lang):
                calls.append(lang)
                raise OSError('offline')
            result = module.refresh(path, now=100 + module.INTERVAL, fetcher=fail)
            self.assertEqual(result['en']['text'], 'en')
            self.assertEqual(result['en']['status'], 'unavailable')
            self.assertEqual(result['en']['last_success'], 100)
            module.refresh(path, now=101 + module.INTERVAL, fetcher=fail)
            self.assertEqual(calls, ['en', 'ru'])
            self.assertEqual(json.loads(path.read_text())['ru']['text'], 'ru')

    def test_partial_failure_and_corrupt_cache(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'cache.json'
            path.write_text('{')
            def fetch(lang):
                if lang == 'ru':
                    raise ValueError('invalid response')
                return {'text': 'English', 'revision': 1}
            result = module.refresh(path, now=100, fetcher=fetch)
            self.assertEqual(result['en']['text'], 'English')
            self.assertNotIn('text', result['ru'])
            self.assertEqual(result['ru']['status'], 'unavailable')

    def test_offline_reads_cache_without_fetch_or_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'no-ai-slop-auto' / 'wikipedia.json'
            path.parent.mkdir()
            content = '{"en": {"text": "cached"}}'
            path.write_text(content)
            with mock.patch.dict('os.environ', {'XDG_CACHE_HOME': directory}), \
                 mock.patch('sys.argv', ['wikipedia_refresh.py', '--offline']), \
                 mock.patch.object(module, 'urlopen', side_effect=AssertionError('network')), \
                 mock.patch('builtins.print') as output:
                module.main()
            self.assertEqual(json.loads(output.call_args.args[0])['en']['text'], 'cached')
            self.assertEqual(path.read_text(), content)


if __name__ == '__main__':
    unittest.main()
