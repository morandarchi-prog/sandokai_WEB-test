from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlparse, unquote
import importlib.util
import json
import re
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location('builder', Path(__file__).resolve().parents[1] / 'tools/build.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class Page(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.tags = []
        self.ids = set()
        self.feed(text)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        self.tags.append((tag, attrs))
        if 'id' in attrs:
            self.ids.add(attrs['id'])


class SiteTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'repo'
        shutil.copytree(builder.ROOT, self.root, ignore=shutil.ignore_patterns('.git', '_site', '__pycache__'))
        config = {'url': 'https://example.org/ecole/', 'production': False}
        (self.root / 'site.config.json').write_text(json.dumps(config), encoding='utf-8')

    def check_links(self, out):
        pages = {p: Page(p.read_text()) for p in out.rglob('*.html')}
        for path, page in pages.items():
            for tag, attrs in page.tags:
                for key in ['href', 'src']:
                    if key not in attrs:
                        continue
                    url = urlparse(attrs[key])
                    if url.scheme or url.netloc:
                        continue
                    target = (path.parent / unquote(url.path)).resolve() if url.path else path
                    self.assertTrue(target.is_file(), f'{path}: {attrs[key]}')
                    if url.fragment and target in pages:
                        self.assertIn(url.fragment, pages[target].ids)
            if path.parent.name != 'admin':
                self.assertEqual(sum(t == 'h1' for t, a in page.tags), 1)
                self.assertTrue(any(t == 'meta' and a.get('name') == 'robots' for t, a in page.tags))
                canon = [a['href'] for t, a in page.tags if t == 'link' and a.get('rel') == 'canonical']
                self.assertEqual(len(canon), 1)
                self.assertTrue(canon[0].startswith('https://'))

    def test_static_pages(self):
        # The entire site must work without an editor or any JSON articles.
        for folder in ['admin', 'content']:
            if (self.root / folder).is_dir():
                shutil.rmtree(self.root / folder)
        out = builder.build(self.root)
        self.check_links(out)
        self.assertFalse((out / 'admin').exists())
        self.assertFalse((out / 'content').exists())
        self.assertIn('Disallow: /', (out / 'robots.txt').read_text())
        self.assertEqual(len(ET.parse(out / 'sitemap.xml').getroot()), 0)
        for path in out.rglob('*.html'):
            src = self.root / path.relative_to(out)
            self.assertEqual(src.read_text(encoding='utf-8').split('</head>',1)[1],
                             path.read_text(encoding='utf-8').split('</head>',1)[1])

    def test_article_pairs_and_index(self):
        out = builder.build(self.root)
        for prefix in ['', 'en/']:
            page = Page((out / prefix / 'articles.html').read_text(encoding='utf-8'))
            links = [a['href'] for t, a in page.tags if t == 'a' and a.get('href','').startswith('articles/')]
            paths = sorted((out / prefix / 'articles').glob('*.html'))
            self.assertCountEqual(links, ['articles/' + path.name for path in paths])
            for path in paths:
                doc = Page(path.read_text(encoding='utf-8'))
                lang = 'fr-CA' if prefix else 'en-CA'
                other = out / ('' if prefix else 'en') / 'articles' / path.name
                self.assertTrue(any(t == 'a' and a.get('hreflang') == lang
                                    and (path.parent / a['href']).resolve() == other.resolve()
                                    for t, a in doc.tags))

    def test_pair_required(self):
        (self.root / 'articles' / 'incomplete-test.html').write_text('Test')
        with self.assertRaises(ValueError):
            builder.build(self.root)

    def test_production_requires_confirmation(self):
        (self.root / 'site.config.json').write_text(json.dumps({'url': 'https://example.org/', 'production': True}))
        with self.assertRaises(ValueError):
            builder.build(self.root)

    def test_unapproved_translations_block_production(self):
        config = {'url':'https://example.org/', 'production':True, 'production_confirmed':True}
        (self.root / 'site.config.json').write_text(json.dumps(config))
        index = self.root / 'en/articles.html'
        original = index.read_text(encoding='utf-8')
        index.write_text(original.replace('</main>', '<p class="translation-notice">Test</p></main>'), encoding='utf-8')
        with self.assertRaisesRegex(ValueError, 'Traduction'):
            builder.build(self.root)
        for file in [index, *(self.root / 'en/articles').glob('*.html')]:
            file.write_text(file.read_text(encoding='utf-8').replace('class="translation-notice"', ''), encoding='utf-8')
        out = builder.build(self.root)
        self.assertEqual(len(ET.parse(out / 'sitemap.xml').getroot()), len(list(out.rglob('*.html'))))

if __name__ == '__main__':
    unittest.main()
