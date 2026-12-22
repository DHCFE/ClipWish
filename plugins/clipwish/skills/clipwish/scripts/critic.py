"""Collect synchronized frame evidence from local SDR clips. No rendering or scoring."""
import argparse
from bisect import bisect_right
import hashlib
import json
import math
from pathlib import Path
import subprocess as sp
import tempfile

import numpy as np
from PIL import Image, ImageDraw, ImageOps


def sampling(path, times):
    cmd = ['ffprobe', '-v', 'error', '-select_streams', 'v:0',
           '-show_entries', 'stream=duration,sample_aspect_ratio,color_transfer:frame=best_effort_timestamp_time,duration_time',
           '-of', 'json', str(path)]
    probe = json.loads(sp.check_output(cmd))
    stream, frames = probe['streams'][0], probe['frames']
    if stream.get('sample_aspect_ratio', '1:1') not in ('1:1','0:1','N/A') or stream.get('color_transfer') in ('smpte2084','arib-std-b67'):
        raise ValueError('请先制作方形像素、SDR 对照副本')
    raw = [float(f['best_effort_timestamp_time']) for f in frames]
    pts = [x - raw[0] for x in raw]
    if not pts or any(b<=a for a,b in zip(pts, pts[1:])):
        raise ValueError(f'{path.name} 没有可对齐的时间戳')
    last = float(frames[-1].get('duration_time') or 0)
    end = pts[-1] + last if last > 0 else float(stream.get('duration') or pts[-1])
    if any(t < 0 or (t >= end and t > pts[-1]) for t in times):
        raise ValueError(f'{path.name} 超出时间范围，最后一帧从 {pts[-1]:.6f}s 开始')
    indices = [bisect_right(pts, t + 1e-6)-1 for t in times]
    return [(i, round(pts[i],6)) for i in indices]


def decode(source, times, directory):
    path = source.resolve(strict=True)
    if path.suffix.lower() in ('.png','.jpg','.jpeg','.bmp','.tiff','.tif'):
        with Image.open(path) as im:
            if getattr(im, 'is_animated', False) or im.mode not in ('L','RGB','RGBA'):
                raise ValueError('请使用单帧、8 位 SDR 参考图')
            still = ImageOps.exif_transpose(im).convert('RGB')
        return [(still, None, None)] * len(times)
    chosen = sampling(path, times)
    ids = sorted(set(i for i,_ in chosen))
    expr = '+'.join(f'eq(n,{i})' for i in ids)
    directory.mkdir()
    sp.run(['ffmpeg','-v','error','-xerror','-nostdin','-i',str(path),'-map','0:v:0',
            '-vf',f"select='{expr}',format=rgb24",'-fps_mode','passthrough','-start_number','0',
            str(directory/'%03d.png')],check=True)
    extracted = {}
    for j,idx in enumerate(ids):
        with Image.open(directory/f'{j:03d}.png') as im:
            extracted[idx] = im.convert('RGB')
    return [(extracted[i], i, pts) for i,pts in chosen]


def region(image, box):
    x,y,w,h = box
    if not (0<=x<x+w<=1 and 0<=y<y+h<=1):
        raise ValueError('区域必须落在画面内')
    left,top,right,bottom = (round(v*d) for v,d in zip((x,y,x+w,y+h),image.size*2))
    if right<=left or bottom<=top:
        raise ValueError('区域小于一个像素')
    return image.crop((left,top,right,bottom))


def measure(img):
    gray = np.asarray(img.convert('L'))
    return dict(size=img.size, dark_fraction=float((gray<=3).mean()),
                light_fraction=float((gray>=252).mean()),
                luma_p05_p50_p95=np.percentile(gray,[5,50,95]).tolist(),
                rgb_sha256=hashlib.sha256(img.tobytes()).hexdigest())


def draw(rows, times, roi, lock):
    width,height = 384,216
    step = height + 32
    board = Image.new('RGB',(len(times)*(width+8)+8, len(rows)*step*(2 if roi else 1)+12),'#101216')
    pen = ImageDraw.Draw(board)
    report = []
    y = 4
    for role, samples in rows.items():
        for zoom in ([False,True] if roi else [False]):
            for k,(image,frame,shown) in enumerate(samples):
                target = region(image,roi) if zoom else image
                evidence = dict(role=role,requested_sec=times[k],frame=frame,pts=shown,
                                area='detail' if zoom else 'full',**measure(target))
                if lock and role=='TAKE' and not zoom:
                    prev = rows['PREV'][k][0]
                    if prev.size != image.size:
                        raise ValueError('锁定区域要求两版画面尺寸相同')
                    diff = np.abs(np.asarray(region(prev,lock),dtype=np.int16) -
                                  np.asarray(region(image,lock),dtype=np.int16))
                    evidence['lock_delta'] = dict(rgb_max=int(diff.max()),rgb_mean=float(diff.mean()),
                            changed_fraction=float(np.any(diff!=0,axis=2).mean()))
                report.append(evidence)
                x = 8 + k*(width+8)
                tag = 'STILL' if frame is None else f'F{frame}  {shown:.4f}s'
                pen.text((x+5,y+6),f"{role}   {tag}   {'CROP' if zoom else 'FULL'}",
                         fill='#caff5b' if role=='TAKE' else '#edeff4')
                view = ImageOps.contain(target,(width,height),Image.Resampling.LANCZOS)
                board.paste(view,(x+(width-view.width)//2,y+24+(height-view.height)//2))
            y += step
    return board,report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('take',type=Path)
    p.add_argument('out',type=Path)
    p.add_argument('--reference',type=Path)
    p.add_argument('--previous',type=Path)
    p.add_argument('--at',nargs='+',type=float,required=True)
    p.add_argument('--roi',nargs=4,type=float)
    p.add_argument('--lock',nargs=4,type=float)
    a = p.parse_args()
    if len(a.at)>8 or any(not math.isfinite(t) or t<0 for t in a.at) or sorted(set(a.at))!=a.at:
        p.error('按时间递增选择 1 到 8 个时刻')
    if a.lock and not a.previous:
        p.error('--lock 需要 --previous')
    if a.out.exists():
        p.error('请用新目录保存本轮证据')
    sources = {k:v for k,v in [('REF',a.reference),('PREV',a.previous),('TAKE',a.take)] if v}
    with tempfile.TemporaryDirectory() as tmp:
        rows = {k:decode(v,a.at,Path(tmp)/k) for k,v in sources.items()}
        board,report = draw(rows,a.at,a.roi,a.lock)
    a.out.mkdir(parents=True)
    board.save(a.out/'evidence.jpg', quality=94, subsampling=0)
    data = {'sources':{k:str(v) for k,v in sources.items()},'roi':a.roi,'lock':a.lock,'samples':report}
    (a.out/'observations.json').write_text(json.dumps(data,ensure_ascii=False,allow_nan=False,indent=2),encoding='utf-8')
    print(a.out/'evidence.jpg',a.out/'observations.json')


if __name__ == '__main__':
    main()
