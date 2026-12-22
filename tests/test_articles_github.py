from pathlib import Path
from html.parser import HTMLParser
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('articles_builder',Path(__file__).resolve().parents[1]/'tools/build.py')
builder=importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

class Tags(HTMLParser):
    def __init__(self,text):
        super().__init__()
        self.tags=[]
        self.feed(text)
    def handle_starttag(self,tag,attrs):
        self.tags.append((tag,dict(attrs)))

class GitHubArticlesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/'site'
        shutil.copytree(builder.ROOT,self.root,ignore=shutil.ignore_patterns('.git','_site','__pycache__'))

    def test_latest_root_home_edits_are_used_without_rewriting_source(self):
        home=self.root/'index.html'
        original=home.read_text(encoding='utf-8')
        edited=original.replace('<main id="content">','<main id="content"><p>Current home edit preserved</p>',1)
        home.write_text(edited,encoding='utf-8')
        out=builder.build(self.root)
        self.assertIn('Current home edit preserved',(out/'index.html').read_text(encoding='utf-8'))
        self.assertEqual(home.read_text(encoding='utf-8'),edited)

    def test_existing_articles_menu_and_robots_are_not_duplicated(self):
        out=builder.build(self.root)
        for prefix in ['','en/']:
            for page in ['index.html','iaido.html','jodo.html']:
                tags=Tags((out/(prefix+page)).read_text(encoding='utf-8')).tags
                self.assertEqual(sum(t=='a' and a.get('href')=='articles.html' for t,a in tags),1)
                self.assertEqual(sum(t=='meta' and a.get('name')=='robots' for t,a in tags),1)

    def test_pages_url_override_does_not_change_netlify_settings(self):
        config=self.root/'site.config.json'
        before=config.read_bytes()
        with patch.dict(os.environ,{'SANDOKAI_SITE_URL':'https://morandarchi-prog.github.io/sandokai_WEB-test'}):
            out=builder.build(self.root)
            tags=Tags((out/'articles.html').read_text(encoding='utf-8')).tags
            self.assertIn(('link',{'rel':'canonical','href':'https://morandarchi-prog.github.io/sandokai_WEB-test/articles.html'}),tags)
        self.assertEqual((config.read_bytes()),before)
        with patch.dict(os.environ):
            os.environ.pop('SANDOKAI_SITE_URL',None)
            out=builder.build(self.root)
            expected=json.loads(config.read_text(encoding='utf-8'))['url']+'articles.html'
            self.assertIn(('link',{'rel':'canonical','href':expected}),Tags((out/'articles.html').read_text(encoding='utf-8')).tags)

    def test_html_edits_reach_output(self):
        article=next((self.root/'articles').glob('*.html'))
        updated=article.read_text(encoding='utf-8').replace('</article>','<p>Edited HTML</p></article>')
        article.write_text(updated,encoding='utf-8')
        out=builder.build(self.root)
        result=(out/'articles'/article.name).read_text(encoding='utf-8')
        self.assertIn('<p>Edited HTML</p>',result)
        self.assertEqual(article.read_text(encoding='utf-8'),updated)

if __name__=='__main__':
    unittest.main()
