#!/usr/bin/env python3
"""Scan a short local clip, or compare timed peaks against a saved brief."""
import argparse
import json
from pathlib import Path
import subprocess as sp
import numpy as np

def frames(path, roi):
    path = str(Path(path).resolve(strict=True))
    data = json.loads(sp.check_output([
        'ffprobe','-v','error','-show_streams','-show_frames','-show_entries',
        'stream=index,codec_type,width,height,start_time,avg_frame_rate,duration:frame=stream_index,best_effort_timestamp_time',
        '-of','json',path]))
    video = next(s for s in data['streams'] if s['codec_type']=='video')
    audio = next((s for s in data['streams'] if s['codec_type']=='audio'), None)
    pts = [float(f['best_effort_timestamp_time']) for f in data['frames']
           if f['stream_index']==video['index']]
    if not pts or any(b <= a for a,b in zip(pts,pts[1:])):
        raise ValueError('需要可用且单调递增的视频显示时间戳')
    x,y,w,h = roi
    if not (0<=x<x+w<=1 and 0<=y<y+h<=1):
        raise ValueError('ROI 必须在画面内，按 x y w h 填 0 到 1 的比例')
    filt = f'crop=iw*{w}:ih*{h}:iw*{x}:ih*{y},scale=160:90:flags=area,format=gray'
    args = ['ffmpeg','-nostdin','-xerror','-v','error','-i',path,'-map','0:v:0',
            '-vf',filt,'-fps_mode','passthrough','-f','rawvideo','-']
    rows, prev = [], None
    with sp.Popen(args,stdout=sp.PIPE) as proc:
        for i,p in enumerate(pts):
            frame = proc.stdout.read(160*90)
            if len(frame)!=160*90:
                raise ValueError(f'未完整解码 F{i}')
            g = np.frombuffer(frame,'u1').reshape(90,160).astype('f')
            delta = 0 if prev is None else float(np.abs(g-prev).mean())
            rows.append([i, round(p-pts[0],6),round(delta,4),round(float(g.mean()),4),
                         round(float((g>220).mean()),6)])
            prev = g
        if proc.stdout.read(1) or proc.wait():
            raise ValueError('显示时间戳与解码帧数不符')
    return video,audio,pts[0],rows

def attacks(path,offset):
    """Log spectral flux at 5 ms hops. Candidate onsets, not a tempo grid."""
    sr,hop,n = 24000,120,1024
    raw = sp.check_output(['ffmpeg','-nostdin','-v','error','-xerror','-i',
        str(Path(path).resolve()),'-map','0:a:0','-ac','1','-ar',str(sr),'-f','f32le','-'])
    a = np.frombuffer(raw,'<f4')
    if len(a)<n or np.max(np.abs(a))<1e-6:
        return []
    win = np.lib.stride_tricks.sliding_window_view(np.pad(a,n//2),n)[::hop]
    window = np.hanning(n)
    freq = np.fft.rfftfreq(n,1/sr)
    bands = [(40,160),(160,800),(800,3500),(3500,11000)]
    def energy(block):
        s = np.log1p(1.3*np.abs(np.fft.rfft(block*window,axis=1)))
        return np.column_stack([np.maximum(0,s[2:,m]-s[:-2,m]).mean(axis=1)
               for lo,hi in bands for m in [(freq>=lo)&(freq<hi)]])
    flux = np.vstack([energy(win[i:i+514]) for i in range(0,len(win)-2,512)])
    flux /= np.percentile(flux,97,axis=0)+1e-4
    score = np.convolve(flux @ [0.36,0.27,0.22,0.15],[0.2,0.6,0.2],mode='same')
    peaks = [i for i in range(1,len(score)-1) if score[i]>score[i-1]
             and score[i]>=score[i+1] and score[i]>max(0.18,np.median(score[max(0,i-20):i+21])*1.45)]
    used = np.zeros(len(score),bool)
    out = []
    for i in sorted(peaks,key=lambda k:-score[k]):
        if used[i]:
            continue
        used[max(0,i-11):i+12] = True
        # Centre of the two FFT windows used to estimate the onset.
        out.append([round(offset+(i+1)*hop/sr,6),round(float(score[i]),4)])
    return sorted(out)

def scan(path,roi):
    video,audio,origin,rows = frames(path,roi)
    transient = attacks(path,float(audio.get('start_time',origin))-origin) if audio else []
    return {'video':video,'audio':audio,'video_start':origin,'roi':roi,
            'columns':['frame','sec','change','luma','bright_fraction'],
            'frames':rows,'attack_columns':['sec','strength'],'attacks':transient}

def peak(data,rule):
    idx = {'change':2,'luma':3,'bright_fraction':4}
    key = rule['signal']
    a,b = rule['window']
    points = [(t,v,None) for t,v in data['attacks']] if key=='attack' else [
              (r[1],r[idx[key]],r[0]) for r in data['frames']]
    group = [p for p in points if a<=p[0]<b]
    if not group:
        return None
    t,v,f = max(group,key=lambda p:p[1])
    if v<=0 or v<rule['min'] or (key!='attack' and
        (len(group)<3 or v-min(p[1] for p in group)<rule.get('rise',0.01))):
        return None
    return {'sec':t,'value':v,'frame':f,'edge':key!='attack' and t in (group[0][0],group[-1][0])}

def compare(ref,take,rules):
    if ref['roi']!=take['roi']:
        raise ValueError('两个分析文件的区域不同')
    results=[]
    for rule in rules:
        a,b = peak(ref,rule),peak(take,rule)
        dt = round((b['sec']-a['sec'])*1000,3) if a and b else None
        status = '未检出' if dt is None else ('超差' if abs(dt)>rule['ms'] else
                 '窗口边界待核' if a['edge'] or b['edge'] else '时差在限内')
        results.append(dict(rule=rule,reference=a,take=b,delta_ms=dt,status=status))
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    s=sub.add_parser('scan')
    s.add_argument('clip')
    s.add_argument('output',type=Path)
    s.add_argument('--roi',nargs=4,type=float,default=[0,0,1,1])
    c=sub.add_parser('compare')
    for key in ['reference','take','rules','output']:
        c.add_argument(key,type=Path)
    a=p.parse_args()
    if a.output.exists():
        p.error('输出已存在，请指定新文件名')
    if a.cmd=='scan':
        report=scan(a.clip,a.roi)
        print(len(report['frames']),'frames,',len(report['attacks']),'onset candidates')
    else:
        report=compare(*(json.loads(f.read_text(encoding='utf-8')) for f in
                       [a.reference,a.take,a.rules]))
        for item in report:
            print(item['rule']['name'],item['delta_ms'],'ms',item['status'])
    a.output.parent.mkdir(exist_ok=True,parents=True)
    with a.output.open('x',encoding='utf-8') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=1 if a.cmd=='compare' else None)
if __name__=='__main__':
    main()
