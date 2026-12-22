"""Check a render sequence or compare a downloaded copy against the render host's report."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys


def describe(path):
    if path.suffix.lower() == '.exr':
        raw = subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
            '-show_entries','stream=width,height','-of','json',str(path)],stderr=subprocess.PIPE)
        stream = json.loads(raw)['streams'][0]
        size = [stream['width'],stream['height']]
        subprocess.run(['ffmpeg','-v','error','-xerror','-nostdin','-i',str(path),
                        '-frames:v','1','-f','null','-'],check=True,stderr=subprocess.PIPE)
    else:
        from PIL import Image
        with Image.open(path) as im:
            im.verify()
        with Image.open(path) as im:
            im.load()
            size = list(im.size)
    digest = hashlib.sha256()
    with path.open('rb') as inp:
        for block in iter(lambda: inp.read(1024*1024), b''):
            digest.update(block)
    return size, digest.hexdigest()


def check(root, spec, remote=None):
    if not root.is_dir():
        raise ValueError('帧目录不存在，先检查挂载或接收目录')
    if remote is not None and remote['spec'] != spec:
        raise ValueError('清单与任务规格不一致，请检查版本、命名、尺寸和帧范围')
    pattern = spec['pattern']
    token = re.findall(r'#+', pattern)
    if len(token)!=1 or any(x in pattern for x in ('/', '\\', ':')) or Path(pattern).suffix.lower() not in ('.png','.jpg','.jpeg','.exr'):
        raise ValueError('用一组 # 指定帧号，不包含路径，例如 frame_####.png')
    files,missing,damaged,unverified = {},[],{},[]
    for i in range(spec['start'],spec['end']+1):
        name = pattern.replace(token[0],str(i).zfill(len(token[0])))
        path = root/name
        if remote is not None and name not in remote['files']:
            unverified.append(i)
            continue
        if path.is_symlink() or not path.is_file():
            missing.append(i)
            continue
        try:
            stat = path.stat()
            size,sha = describe(path)
            if size != spec['size']:
                raise ValueError(f'尺寸不符 {size}')
            if path.stat().st_mtime_ns != stat.st_mtime_ns:
                raise ValueError('仍在写入')
            if remote is not None and remote['files'][name]['sha256'] != sha:
                raise ValueError('摘要不符')
            files[name] = dict(bytes=stat.st_size,sha256=sha)
        except (OSError, ValueError, SyntaxError, IndexError, subprocess.CalledProcessError) as exc:
            damaged[i] = str(exc)
    return dict(spec=spec, files=files, verified=len(files), missing=missing, damaged=damaged,
                missing_on_source=unverified, complete=not (missing or damaged or unverified))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('output',type=Path)
    p.add_argument('--version',required=True,help='Shot + settings revision')
    p.add_argument('--pattern', default='frame_####.png')
    p.add_argument('--range',nargs=2,type=int,required=True,metavar=('FIRST','LAST'))
    p.add_argument('--size',nargs=2,type=int,required=True,metavar=('WIDTH','HEIGHT'))
    p.add_argument('--against',type=Path)
    a = p.parse_args()
    start,end = a.range
    if not 0<=start<=end or min(a.size)<1 or not a.version.strip() or a.output.exists():
        p.error('请核对参数，使用新报告路径')
    spec = dict(version=a.version, pattern=a.pattern, start=start, end=end, size=a.size)
    remote = json.loads(a.against.read_text(encoding='utf-8')) if a.against else None
    data = check(a.folder,spec,remote)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('x',encoding='utf-8') as fp:
        json.dump(data,fp,ensure_ascii=False,indent=2)
    print(json.dumps({k:v for k,v in data.items() if k!='files'},ensure_ascii=False))
    return 0 if data['complete'] else 2


if __name__ == '__main__':
    sys.exit(main())
