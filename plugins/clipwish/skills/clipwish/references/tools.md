# 本地工具

在制片工程里运行，脚本路径相对本 Skill 根目录。例中令 `S` 指向包含 SKILL.md 的绝对目录。使用 Python 3.10+、FFmpeg 与 ffprobe，扫描还用 NumPy 1.20+，看片台需要 libx264。按环境调整 Python 路径。工具只读本地短片，输出选新路径。长视频先截对应区间，并记下偏移。

动手前用 `python3 -c "import sys,numpy; print(sys.executable,numpy.__version__)"`、`ffmpeg -version` 和 `ffprobe -version` 检查可用环境。若缺 NumPy，先查已有项目虚拟环境或其他已安装的解释器，后续复用同一路径。

## 扫描与比较

```sh
python3 "$S/scripts/probe.py" scan reference.mp4 work/ref.json
python3 "$S/scripts/probe.py" scan take.mp4 work/take.json
python3 "$S/scripts/probe.py" compare work/ref.json work/take.json rules.json work/diff.json
```

分析局部时两次 scan 后都追加相同的 `--roi 0.70 0.05 0.29 0.40`。四个数是画面左、上、宽、高的比例。输出 frames 每行是从零开始的解码帧号、相对首个视频显示时间戳的秒数、相邻帧平均绝对灰度差、平均亮度、灰度大于 220 的占比。取样缩为 160 × 90，灰度 0–255。attacks 为四频段频谱上升的瞬态候选，步长 5 毫秒，含音频流起点差。它不判断节拍意义。明显延迟、剪辑列表、特殊容器或多声轨需单独核对。

先看参考，按实际事件提前写 rules.json。以下仅示意格式。

```json
[
  {"name":"面板突然打开","window":[1.1,1.4],"signal":"change","min":5,"ms":20},
  {"name":"尾声重音","window":[8.6,8.8],"signal":"attack","min":0.4,"ms":20}
]
```

window 按秒含起点、不含终点。signal 可用 change、luma、bright_fraction、attack。min 是最低有效峰值，视频另有 rise 指定窗口内最小振幅，默认 0.01。ms 是绝对时差容限。delta_ms 为正表示新片偏晚。脚本取区间内最高峰，缺峰、太平或不足三帧不能推断命中。有多峰、落在边界或相机运动干扰时看连续帧核实。只测指定信号，不判定语义、相似度或运镜。另写跟踪、分割或几何量尺来验证主角动作。逐帧对齐任务用时间更窄的容差，先用同片和已知错位样本校验。

## 生成本地看片台

用真实素材和有意义的意见写 review.json。路径相对于这个 JSON，按需要添加更多 shots 和 cues。at 是相对片段起点的秒数。initial 是默认选中标记的序号，从 0 开始。keep、idea 是可编辑的建议，不代表用户已决定。

```json
{"shots":[{
  "title":"雨后街灯","reference":"reference.mp4","take":"take.mp4",
  "left":"参考","right":"试拍 02","initial":0,
  "cues":[{"at":1.25,"label":"灯亮","note":"退一帧，看水面反光和灯是不是一起亮。","keep":"机位和亮灯时刻","idea":"只把倒影拉长一些。"}]
}]}
```

```sh
python3 "$S/scripts/review.py" review.json review-v02
```

把 index.html 与同目录 MP4 一起保留。浏览器本地打开。两边从首个画面开始对齐，只预览共同区间，音频来自 take。预览按 take 的平均帧率生成，变帧率素材请在 shot 里显式设定预览 fps（如 "30000/1001"）。预览最长边 1280，按方形像素，非方形像素或 HDR 先制合适代理。以源文件的扫描与逐帧复核为准。循环播放选中标记前后各约 1.2 秒。修改意见默认绑定选定标记，逐帧查看时可点“用当前帧”重新定位。复制后由用户粘贴回对话。需要比较两次拍法时，把 reference 指向上一版，并写清两边名称。
