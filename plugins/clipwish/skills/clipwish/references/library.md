# 素材库与选用

先读[获取与交接](materials.md)。`S` 是技能绝对路径，所有命令由 AI 在用户项目中运行。下载脚本负责文件与来源记录，条目是否适合镜头由制作者核验。

|需要|优先找什么|用前核对|
|---|---|---|
|路面、石材、墙面|[Poly Haven 材质](https://polyhaven.com/textures)、[ambientCG](https://ambientcg.com/list?type=material)|覆盖尺寸、拍摄阴影、法线方向、重复花纹|
|环境光和天空|[Poly Haven HDRI](https://polyhaven.com/hdris)、[ambientCG HDRI](https://ambientcg.com/list?type=hdri)|太阳方位、地平线、反射中是否有不应出现的物体|
|植被、家具和街道道具|[Poly Haven 模型](https://polyhaven.com/models)、[ambientCG 模型](https://ambientcg.com/list?type=3d-model)|真实尺寸、轮廓、背面、贴图依赖和使用条件|
|城市、建筑和地形|现场照片、公开测绘、[OpenStreetMap](https://www.openstreetmap.org/copyright) 或已有地图数据|方向、坐标系、精度、署名与数据再分发条件。缺失高度要标为估计|
|人物、服饰、动作|用户有权使用的角色与动作库、自建骨架和布料|解剖、关节、服装厚度、动作接触，分别核对角色与动作许可|
|水、破碎、反射或独特主体|实拍运动参考和可控的模型、模拟、程序纹理|时间连续、相机可改、受力、反射与阴影同步|

## 搜索

先查本项目，默认不联网。经允许用 `--source both` 同时查两站，也可单选 `polyhaven` 或 `ambientcg`。外部查询只传公开通用关键词，别带客户名、私人路径或视频。建议英文短词，`--kind` 可选 `texture`、`sky`、`model`。本地匹配文件名和路径，不按种类排除其他相关素材。

```sh
python3 "$S/scripts/library.py" search 路面
python3 "$S/scripts/library.py" search asphalt --kind texture --source both --limit 4
python3 "$S/scripts/library.py" search cloudy --kind sky --source polyhaven
```

查阅 [Poly Haven API](https://polyhaven.com/our-api) 与 [ambientCG 搜索接口](https://docs.ambientcg.com/api/v3/assets/)。接口异常时使用原站，不能把访问失败报告成没有合适素材。按项目复用已落盘文件，避免反复查询。

## 获取

打开具体条目，核对作者、文件、适用条件与可下载性。查看 [Poly Haven 条款](https://polyhaven.com/license) 或 [ambientCG 条款](https://docs.ambientcg.com/license/)。示例使用 [Aerial Asphalt 01](https://polyhaven.com/a/aerial_asphalt_01)。按实际镜头换 ID。先取小样，近景有需要再增分辨率。

```sh
python3 "$S/scripts/library.py" polyhaven aerial_asphalt_01 --res 1k --purpose "道路远景"
```

- 支持 Poly Haven 标准贴图组和 HDR 环境。默认取同版颜色、粗糙度、OpenGL 法线和可用金属度，或一张 HDR。可选 `--format png`。整套默认 128 MiB 上限。成功后写入 `素材/编号-分辨率-格式/`，含 `asset.json` 和每个文件的来源与摘要。可交给[材质工具](world.md)。
- Mac 默认将本批媒体一起复制。只保存时加 `--save-only`。多组交接先逐组只保存，最后一次用 `materials.py copy` 复制选定文件。不要交接凭据、来源 JSON 和临时文件。
- ambientCG 和模型查询提供候选与原站页。优先由现有下载工具接收可用的公开媒体直链。压缩包和工程文件未接入自动下载；不要把未知工程当代码运行。无法验证许可时换来源或自己制作。
