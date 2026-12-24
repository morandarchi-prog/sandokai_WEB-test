"""Static bilingual build; Python standard library only. Never writes source pages."""
from pathlib import Path
import html
import os
import stat
import json
import re
import shutil
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
esc = lambda value: html.escape(str(value), quote=True)


def build(root=ROOT, out=None):
    root = Path(root).resolve()
    out = Path(out or root / '_site')
    approved_out = root / '_site'
    if out.resolve() != approved_out:
        raise ValueError('La sortie doit etre le dossier _site de ce projet')
    config = json.loads((root / 'site.config.json').read_text(encoding='utf-8'))
    override_url = os.environ.get('SANDOKAI_SITE_URL')
    base = override_url.rstrip('/') + '/' if override_url else config['url']
    parsed = urlparse(base)
    if parsed.scheme != 'https' or not parsed.netloc or parsed.query or parsed.fragment or not base.endswith('/'):
        raise ValueError('url doit être une URL HTTPS terminée par /')
    prod = config.get('production') is True
    if prod and (parsed.hostname.endswith('github.io') or config.get('production_confirmed') is not True):
        raise ValueError('Production : domaine final et production_confirmed=true requis')
    if out.exists():
        def writable_output(function, path, error):
            # Windows/OneDrive may copy the read-only directory attribute.
            if os.name != 'nt' or not isinstance(error[1], PermissionError):
                raise error[1]
            if not Path(path).resolve().is_relative_to(approved_out):
                raise error[1]
            os.chmod(path, stat.S_IREAD | stat.S_IWRITE)
            function(path)
        shutil.rmtree(out, onerror=writable_output)
    out.mkdir(parents=True)
    shutil.copytree(root / 'assets', out / 'assets')
    for name in ['styles.css', 'script.js', 'articles.css', 'pages.css', 'real-genest.css']:
        shutil.copy2(root / name, out / name)
    (out / '.nojekyll').write_text('', encoding='utf-8')
    paths = []
    titles = set()

    def absolute(path):
        return base + path

    def seo(path, lang, title, description, other, article=False, author='', date=''):
        if title in titles:
            raise ValueError('Titre HTML dupliqué : ' + title)
        titles.add(title)
        robot = 'index,follow' if prod else 'noindex,nofollow'
        data = {'@context': 'https://schema.org', '@type': 'Article' if article else 'WebPage',
                'name': title, 'description': description, 'url': absolute(path), 'inLanguage': lang + '-CA'}
        org = {'@type': 'Organization', 'name': 'Sandokai Kobudō Shugyōkai',
               'url': absolute('index.html'), 'logo': absolute('assets/logo.png')}
        if article:
            data.update(headline=title, publisher=org, mainEntityOfPage=absolute(path))
            if author:
                data['author'] = {'@type': 'Person', 'name': author}
            if date:
                data['datePublished'] = date
        else:
            data['about'] = org
        alternate = {'fr': other if lang == 'en' else path, 'en': other if lang == 'fr' else path}
        tags = f'<meta name="robots" content="{robot}"><link rel="canonical" href="{esc(absolute(path))}">'
        # Favicon local : chemin relatif à la page, compatible test et domaine final.
        favicon_prefix = '../' * path.count('/') + 'assets/'
        for size in (32, 192):
            tags += f'<link rel="icon" type="image/png" sizes="{size}x{size}" href="{favicon_prefix}favicon-{size}x{size}.png">'
        for code, target in alternate.items():
            tags += f'<link rel="alternate" hreflang="{code}-CA" href="{esc(absolute(target))}">'
        tags += f'<link rel="alternate" hreflang="x-default" href="{esc(absolute(alternate["fr"]))}">'
        for key, value in {'title': title, 'description': description, 'url': absolute(path),
                           'type': 'article' if article else 'website', 'locale': lang + '_CA',
                           'image': absolute('assets/logo.png'), 'image:alt': 'Sandokai Kobudo Shugyokai'}.items():
            tags += f'<meta property="og:{key}" content="{esc(value)}">'
        tags += '<script type="application/ld+json">' + json.dumps(data, ensure_ascii=False).replace('<', '\\u003c') + '</script>'
        return tags

    # Copy the authored HTML unchanged below <body>. Only deployment metadata varies.
    article_names = {p.name for p in (root / 'articles').glob('*.html')}
    if article_names != {p.name for p in (root / 'en/articles').glob('*.html')}:
        raise ValueError('Une version française et une version anglaise sont requises pour chaque article.')
    for lang in ['fr', 'en']:
        prefix = '' if lang == 'fr' else 'en/'
        pages = ['index.html', 'iaido.html', 'jodo.html', 'faq.html', 'articles.html', 'real-genest.html',
                 'apropos.html' if lang == 'fr' else 'about.html']
        pages += ['articles/' + name for name in sorted(article_names)]
        for page in pages:
            path = prefix + page
            source = (root / path).read_text(encoding='utf-8')
            if prod and 'class="translation-notice"' in source:
                raise ValueError('Traduction à valider avant publication officielle : ' + path)
            article = page.startswith('articles/')
            other = ('en/' if lang == 'fr' else '') + {'apropos.html': 'about.html', 'about.html': 'apropos.html'}.get(page, page)
            head, sep, body = source.partition('</head>')
            if not sep:
                raise ValueError('En-tête incomplet : ' + path)
            def field(pattern):
                match = re.search(pattern, head, re.I)
                return html.unescape(match[1]) if match else ''
            title = field(r'<title>(.*?)</title>')
            description = field(r'<meta name="description" content="([^"]*)"')
            if not title or not description:
                raise ValueError('Titre ou description absent : ' + path)
            author = field(r'<meta name="author" content="([^"]*)"')
            date = re.search(r'<time datetime="([^"]+)"', body)
            if not article and page != 'articles.html' and 'Montréal' not in title and 'Montreal' not in title:
                title += ' — Montréal' if lang == 'fr' else ' — Montreal'
                head = re.sub(r'<title>.*?</title>', lambda m: '<title>' + esc(title) + '</title>', head)
            head = re.sub(r'<meta\s+name=["\x27]robots["\x27][^>]*>|<link rel="(?:alternate|canonical)"[^>]*>', '', head, flags=re.I)
            head += seo(path, lang, title, description, other, article, author, date[1] if date else '')
            target = out / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(head + sep + body, encoding='utf-8')
            paths.append(path)

    sitemap = ET.Element('urlset', xmlns='http://www.sitemaps.org/schemas/sitemap/0.9')
    if prod:
        for path in paths:
            ET.SubElement(ET.SubElement(sitemap, 'url'), 'loc').text = absolute(path)
    ET.ElementTree(sitemap).write(out / 'sitemap.xml', encoding='utf-8', xml_declaration=True)
    (out / 'robots.txt').write_text('User-agent: *\nDisallow: /\n' if not prod else 'User-agent: *\nAllow: /\nSitemap: ' + absolute('sitemap.xml') + '\n', encoding='utf-8')
    print(f'{len(list(out.rglob("*.html")))} pages HTML générées; production={prod}; articles={len(article_names)}')
    return out

if __name__ == '__main__':
    build()


