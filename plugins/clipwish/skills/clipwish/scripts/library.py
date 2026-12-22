"""Find local and public assets. Fetch matched Poly Haven maps without opening archives."""
import argparse
import json
import re
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener

import materials

PH = 'https://api.polyhaven.com/'
AC = 'https://ambientcg.com/api/v3/assets?'
USER_AGENT = 'ClipWish/0.6 (+https://github.com/DHCFE/ClipWish)'
KINDS = {'texture': ('textures', 'material'), 'sky': ('hdris', 'hdri'), 'model': ('models', '3d-model')}


def metadata(url):
    req = Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/json'})
    limit = 16 * 1024**2
    with build_opener(materials.Redirect).open(req, timeout=18) as response:
        payload = response.read(limit + 1)
    if len(payload) > limit:
        raise ValueError('目录过大，请在原站缩小搜索范围')
    return json.loads(payload)


def local(root, words, limit):
    if not root.is_dir():
        return []
    results = []
    for path in root.rglob('*'):
        if path.is_symlink() or not path.is_file() or path.suffix.lower() not in (
                '.hdr','.exr','.png','.jpg','.jpeg','.tif','.webp','.glb','.gltf','.obj','.fbx','.blend','.usd','.wav','.mp4'):
            continue
        relative = str(path.relative_to(root))
        if all(word in relative.casefold() for word in words):
            results.append(str(path))
        if len(results) >= limit:
            break
    return results


def poly_search(kind, words, limit):
    catalog = metadata(PH + 'assets?t=' + KINDS[kind][0])
    results = []
    for ident, item in catalog.items():
        title = item['name']
        terms = [ident, title] + (item.get('tags') or []) + (item.get('categories') or [])
        text = ' '.join(terms).casefold()
        if all(word in text for word in words):
            results.append(dict(id=ident, title=title, page='https://polyhaven.com/a/' + ident,
                                max_resolution=item.get('max_resolution')))
    results.sort(key=lambda r: -sum(w in r['title'].casefold() for w in words))
    return results[:limit]


def ambient_search(kind, words, limit):
    params = dict(q=' '.join(words), type=KINDS[kind][1], include='title,url,technique', limit=limit)
    return [dict(id=r['id'], title=r.get('title'), page=r.get('url'), technique=r.get('technique'))
            for r in metadata(AC + urlencode(params))['assets'][:limit]]


def search(args):
    words = args.query.casefold().split()
    if not words:
        raise ValueError('请输入关键词')
    out = {'local': local(args.root, words, args.limit)}
    for label, resolver in [('polyhaven', poly_search), ('ambientcg', ambient_search)]:
        if args.source in ('both', label):
            try:
                out[label] = resolver(args.kind, words, args.limit)
            except (OSError, ValueError, KeyError, TypeError) as err:
                out[label + '_error'] = str(err)
    print(json.dumps(out, ensure_ascii=False, indent=2))
    if args.source != 'local' and not any(k in out for k in ['polyhaven', 'ambientcg']):
        raise SystemExit(1)


def download(args):
    ident = args.id
    if not re.fullmatch('[a-zA-Z0-9_-]{1,100}', ident) or not args.purpose.strip():
        raise ValueError('需要有效的 Poly Haven ID 和具体用途')
    catalog = metadata(PH + 'files/' + ident)
    info = metadata(PH + 'info/' + ident)
    maps = [('hdri','hdr')] if 'hdri' in catalog else [
        ('Diffuse',args.format), ('Rough',args.format), ('nor_gl',args.format)]
    if 'Metallic' in catalog and len(maps) > 1:
        maps.append(('Metallic',args.format))
    choices = {}
    for channel, ext in maps:
        data = catalog.get(channel, {}).get(args.res, {}).get(ext)
        if not data or urlsplit(data['url']).hostname not in ('dl.polyhaven.org','dl.polyhaven.com'):
            raise ValueError(f'{channel} 缺少指定版本或下载域名未知，请检查原站并选择可用的贴图')
        choices[channel] = (f'{channel}.{ext}', data)
    if sum(item['size'] for _, item in choices.values()) > args.max_mib * 1024**2:
        raise ValueError('整套贴图超过下载预算，请先降低分辨率')
    root = args.root
    if root.is_symlink():
        raise ValueError('素材目录不能是软链接')
    root.mkdir(parents=True, exist_ok=True)
    folder = root / f'{ident}-{args.res}-{maps[0][1]}'
    if folder.exists() or folder.is_symlink():
        raise FileExistsError(f'请复用已有素材或指定新位置 {folder}')
    credit = 'Poly Haven / ' + ', '.join(info.get('authors') or [ident])
    manifest = dict(id=ident, source='https://polyhaven.com/a/' + ident, credit=credit,
                    terms='CC0 1.0 https://polyhaven.com/license', purpose=args.purpose,
                    resolution=args.res, maps={})
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        staged = Path(tmp) / 'set'
        for channel, (filename, data) in choices.items():
            params = argparse.Namespace(url=data['url'], name=filename, project=None, root=staged,
                    max_mib=args.max_mib, source=manifest['source'], credit=credit,
                    terms=manifest['terms'], purpose=args.purpose)
            file = materials.fetch(params)
            if file.stat().st_size != data['size']:
                raise ValueError('文件大小与原站清单不符')
            if channel != 'hdri':
                from PIL import Image
                with Image.open(file) as img:
                    img.verify()
            manifest['maps'][channel] = filename
        (staged/'asset.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
        staged.rename(folder)
    print(folder / 'asset.json')
    if not args.save_only and not materials.copy([folder / name for name in manifest['maps'].values()]):
        raise SystemExit(2)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True)
    s = sub.add_parser('search')
    s.add_argument('query')
    s.add_argument('--kind', choices=KINDS, default='texture')
    s.add_argument('--source', choices=['local','both','polyhaven','ambientcg'], default='local')
    s.add_argument('--limit', type=int, choices=range(1, 21), default=5)
    s.set_defaults(run=search)
    f = sub.add_parser('polyhaven')
    f.add_argument('id')
    f.add_argument('--purpose', required=True)
    f.add_argument('--res', choices=['1k','2k','4k','8k'], default='1k')
    f.add_argument('--format', choices=['jpg','png'], default='jpg')
    f.add_argument('--max-mib', type=int, default=128)
    f.add_argument('--save-only', action='store_true')
    f.set_defaults(run=download)
    for parser in (s,f):
        parser.add_argument('--root', type=Path, default=Path('素材'))
    args = p.parse_args()
    args.run(args)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(str(exc))
