#!/usr/bin/env python3
"""Stage approved media in the current workspace, then offer real files for manual attachment."""
import argparse, datetime, hashlib, ipaddress, json, os, socket, subprocess, sys, tempfile
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request, HTTPRedirectHandler, build_opener

# Accept common binary media only. Do not execute or unpack downloaded materials.
FORMATS = {
    '.jpg': b'\xff\xd8\xff', '.jpeg': b'\xff\xd8\xff', '.png': b'\x89PNG\r\n\x1a\n',
    '.gif': b'GIF8', '.glb': b'glTF', '.flac': b'fLaC', '.ogg': b'OggS',
    '.exr': b'\x76\x2f\x31\x01', '.hdr': (b'#?RADIANCE', b'#?RGBE'),
    '.webm': b'\x1aE\xdf\xa3', '.tiff': (b'II*\0', b'MM\0*'), '.tif': (b'II*\0', b'MM\0*'),
}

def check(path):
    ext = path.suffix.lower()
    with path.open('rb') as f:
        h = f.read(32)
    ok = ext in FORMATS and h.startswith(FORMATS[ext])
    if ext in ('.mp4','.mov','.m4a','.avif','.heic'):
        ok = h[4:8] == b'ftyp'
    elif ext in ('.webp','.wav'):
        ok = h[:4] == b'RIFF' and h[8:12] == (b'WEBP' if ext=='.webp' else b'WAVE')
    elif ext == '.mp3':
        ok = h.startswith(b'ID3') or (len(h)>1 and h[0]==255 and h[1]&224==224)
    if not ok or len(h)<16:
        raise ValueError(f'{path.name} 格式不支持或文件头不符，未复制')

def public(url):
    u = urlsplit(url)
    if u.scheme!='https' or not u.hostname or u.username is not None or u.password is not None:
        raise ValueError('仅处理公开 HTTPS 素材直链')
    for addr in socket.getaddrinfo(u.hostname,u.port or 443,type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(addr[4][0])
        # TUN DNS proxies on desktop may substitute this benchmarking range.
        synthetic = ip in ipaddress.ip_network('198.18.0.0/15') and any(c.isalpha() for c in u.hostname) and '.' in u.hostname
        if (not ip.is_global and not synthetic) or ip.is_multicast:
            raise ValueError('仅处理公网资源')
    return url

class Redirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req,fp,code,msg,headers,public(newurl))

def clean_url(link):
    u=urlsplit(link)
    return urlunsplit((u.scheme,u.netloc,u.path,'',''))

def name(s):
    if not s.strip() or s.startswith('.') or any(x in s for x in '/\\:') or not s.isprintable():
        raise ValueError('项目名和文件名需要是单个可见名称')
    return s

def fetch(a):
    filename = name(a.name)
    root = a.root.expanduser().absolute()
    out = root/name(a.project) if a.project is not None else root
    if root.is_symlink() or out.is_symlink():
        raise ValueError('目标素材目录不能是软链接')
    url=public(a.url)
    source=clean_url(public(a.source))
    if not a.credit.strip() or not a.terms.strip():
        raise ValueError('请记录来源署名与使用条件')
    out.mkdir(parents=True,exist_ok=True)
    target=out/filename
    info=out/(filename+'.json')
    req=Request(url,headers={'User-Agent':'ClipWish/0.4 (local asset handoff)'})
    limit=a.max_mib*1024*1024
    size=0
    digest=hashlib.sha256()
    with tempfile.TemporaryDirectory(dir=out) as temp:
        staged=Path(temp)/filename
        with build_opener(Redirect).open(req,timeout=30) as r, staged.open('xb') as f:
            if r.status!=200 or r.headers.get_content_type() in ('text/html','application/json'):
                raise ValueError('响应不是完整素材')
            length=int(r.headers.get('Content-Length','-1'))
            if length>limit:
                raise ValueError('素材超过本次下载上限')
            while block:=r.read(256*1024):
                size+=len(block)
                if size>limit:
                    raise ValueError('素材超过本次下载上限')
                digest.update(block)
                f.write(block)
            if length>=0 and size!=length:
                raise ValueError('下载不完整')
        check(staged)
        data=dict(name=filename,source=source,url=clean_url(url),credit=a.credit,terms=a.terms,
                  purpose=a.purpose,bytes=size,sha256=digest.hexdigest(),
                  saved=datetime.datetime.now(datetime.timezone.utc).isoformat())
        if info.exists() or info.is_symlink() or target.exists() or target.is_symlink():
            raise FileExistsError('同名文件已存在。使用 copy 重新交接或另选文件名')
        # Exclusive creation keeps existing takes intact even with concurrent downloads.
        with info.open('x',encoding='utf-8') as handle:
            json.dump(data,handle,ensure_ascii=False,indent=2)
        try:
            with target.open('xb') as handle, staged.open('rb') as src:
                while block:=src.read(256*1024):
                    handle.write(block)
        except Exception:
            info.unlink(missing_ok=True)
            raise
    return target

def copy(files):
    paths=list(dict.fromkeys(p.expanduser().resolve(strict=True) for p in files))
    for p in paths:
        if not p.is_file():
            raise ValueError('请选择素材文件')
        check(p)
    if sys.platform!='darwin':
        print('当前系统暂不支持自动复制，请手动拖入下列文件。',file=sys.stderr)
        return False
    js=Path(__file__).resolve().with_name('clipboard-mac.js')
    res=subprocess.run(['/usr/bin/osascript','-l','JavaScript',str(js),*map(str,paths)],
                       capture_output=True,text=True,timeout=20)
    if res.returncode or res.stdout.strip()!=str(len(paths)):
        print('未能验证剪贴板。请手动拖入文件。',res.stderr,file=sys.stderr)
        return False
    print(f'已核对剪贴板中的 {len(paths)} 个文件。')
    return True

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    get=sub.add_parser('fetch',help='download one file and copy it unless --save-only')
    get.add_argument('url')
    for key in ('source','credit','terms','name'):
        get.add_argument('--'+key,required=True)
    get.add_argument('--purpose',default='参考')
    get.add_argument('--project',help='optional subfolder name')
    get.add_argument('--root',type=Path,default=Path.cwd()/'素材',
                     help='output folder, default: ./素材 in the active working directory')
    get.add_argument('--max-mib',type=int,default=128)
    get.add_argument('--save-only',action='store_true')
    cp=sub.add_parser('copy',help='copy one batch, no upload')
    cp.add_argument('files',type=Path,nargs='+')
    a=parser.parse_args()
    if a.action=='fetch':
        files=[fetch(a)]
        print('已保存',files[0],flush=True)
        if a.save_only:
            return
    else:
        files=a.files
        for p in files:
            print(p)
    if not copy(files):
        sys.exit(2)

if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError) as err:
        sys.exit(str(err))
