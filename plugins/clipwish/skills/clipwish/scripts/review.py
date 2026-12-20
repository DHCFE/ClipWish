#!/usr/bin/env python3
"""Make a local, frame-steppable review reel from aligned short pairs."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import subprocess as sp

def meta(path):
    result=json.loads(sp.check_output(['ffprobe','-v','error','-show_entries',
        'stream=codec_type,avg_frame_rate,width,height,start_time,duration,nb_frames:stream_side_data=rotation',
        '-of','json',str(path)]))
    return tuple(next((s for s in result['streams'] if s['codec_type']==t),None) for t in ('video','audio'))

def render(cfg,base,folder,i):
    paths=[(base/cfg[key]).resolve(strict=True) for key in ('reference','take')]
    v,a=meta(paths[1])
    rate=Fraction(str(cfg.get('fps',v['avg_frame_rate']))).limit_denominator(100000)
    if not 0<rate<=120:
        raise ValueError('请显式设置 0 到 120 范围内的预览 fps')
    width,height=v['width'],v['height']
    if any(abs(s.get('rotation',0))%180 for s in v.get('side_data_list',[])):
        width,height=height,width
    scale=min(1,1280/max(width,height))
    w,h=[max(2,round(d*scale/2)*2) for d in (width,height)]
    name=f'pair-{i:02}.mp4'
    cmd=['ffmpeg','-nostdin','-n','-v','error','-xerror','-i',str(paths[0]),'-i',str(paths[1])]
    # Both clocks start at their first visible frame. No best-fit time warping.
    filt=''.join(f'[{j}:v:0]setpts=PTS-STARTPTS,fps={rate}:round=up,'
         f'scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,'
         f'pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,format=yuv420p[v{j}];' for j in (0,1))
    cmd+=['-filter_complex',filt+'[v0][v1]hstack=shortest=1[out]','-map','[out]']
    if a:
        offset=float(a.get('start_time',0))-float(v.get('start_time',0))
        audio=f'atrim=start={max(-offset,0)},asetpts=PTS-STARTPTS,adelay={max(0,round(offset*1000))}:all=1,apad'
        cmd+=['-map','1:a:0','-af',audio,'-c:a','aac','-b:a','160k','-shortest']
    cmd+=['-map_metadata','-1','-c:v','libx264','-crf','18','-preset','veryfast',
          '-g',str(round(float(rate)*.5) or 1),'-movflags','+faststart',str(folder/name)]
    sp.run(cmd,check=True)
    view,sound=meta(folder/name)
    count=int(view['nb_frames'])
    cues=cfg['cues']
    if not cues or any(not 0<=float(c['at'])<count/float(rate) or not c['label'] for c in cues):
        raise ValueError('每个案例需要至少一个在共同播放区间内的标记')
    if not isinstance(cfg.get('initial',0),int) or not 0<=cfg.get('initial',0)<len(cues):
        raise ValueError('initial 应是有效的标记序号，从 0 开始')
    return dict(title=cfg['title'],file=name,fps=float(rate),frames=count,width=w,height=h,
                audio=bool(sound),cues=cues,initial=cfg.get('initial',0),
                left=cfg.get('left','参考'),right=cfg.get('right','这一版'))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('config',type=Path)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    data=json.loads(args.config.read_text(encoding='utf-8'))
    if not data['shots']:
        parser.error('缺少影片')
    args.folder.mkdir(parents=True,exist_ok=False)
    rendered=[]
    for i,cfg in enumerate(data['shots'],1):
        print(cfg['title'],flush=True)
        rendered.append(render(cfg,args.config.parent,args.folder,i))
    template=(Path(__file__).resolve().parents[1]/'assets/review.html').read_text(encoding='utf-8')
    encoded=json.dumps(rendered,ensure_ascii=False,allow_nan=False).replace('<',r'\u003c')
    (args.folder/'index.html').write_text(template.replace('/*SHOTS*/null',encoded),encoding='utf-8')
    print(args.folder/'index.html')
if __name__=='__main__':
    main()
