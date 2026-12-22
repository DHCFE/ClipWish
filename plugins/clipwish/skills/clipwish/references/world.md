# 搭景与材质

## 模型的优先级由相机决定

1. **尺度与方向。** 明确单位、上轴、水位、地面和光向。至少用一个可核对的真实尺寸校准。导入后核实包围盒与相机距离，先处理法线、非均匀缩放、重复面和悬空的支点。绑定或动画模型在副本上验证变换，避免破坏骨架。
2. **轮廓与遮挡。** 用低成本体块还原机位最近、旋转最大、遮挡最强的三个时刻。先对齐近远景投影和反射。远处几像素的表面起伏可用法线，改变剪影、侧面和投影的细节做成真实几何。看不到但能投影或出现在玻璃中的结构也要保留。
3. **层次。** 建筑先做楼层、退台、幕墙分格和边角，再做玻璃厚度、窗台、檐下阴影与室内纵深。街面先有排水坡、拼缝、路缘和接触关系，再加磨损与水洼。按结构分组实例化，保留面向相机的地标特征。锁定随机种子，确保窗帘、灯光和污渍不会逐帧跳变。
4. **不完美要有成因。** 雨痕沿排水路径，磨损集中在触点，尘土积在凹处。先看反射与粗糙度，再决定是否改底色。把均匀噪声关掉复查材质。皮肤、布料、金属和玻璃分别用近景检验尺度、厚度和光泽。

## 检查重复纹理

同一排石柱可以共享模型。若每根柱子都按自身局部坐标计算相同噪声，连续掠过时，划痕与石纹会在相同位置重复。用[场景审计](physics.md)的材质选项检查现有工程，不出图。

```sh
blender -b --factory-startup --disable-autoexec shot.blend --python-exit-code 1 --python "$S/scripts/audit_scene.py" -- surfaces.json --materials
```

查看 `repeat_candidates` 中的物体名。脚本在最后一个采样帧按原始网格局部顶点、世界缩放、共用材质分组，仅提示直接使用局部坐标且未直接接入对象随机量的情况。不会展开节点组、实例、修改器或追踪每条节点连接。抽取物体相继靠近镜头的相同局部，看石纹是否真的重复。需要变化时给纹理加入随实例固定的偏移，联动底色和凹凸，排除随时间游动。不要随意打乱有意连续的砖缝。

## 可复用的 Blender 工具

将技能的 `scripts` 绝对路径加入建场脚本的 `sys.path` 后导入 `blender_kit`。在授权环境里使用。下面的变量由建场脚本提供，示例用已有 UV 物体的第一个空材质槽。已有资产先在副本试验。

```python
import blender_kit as kit
mat = kit.surface(road_manifest, repeat=(tiles_x, tiles_y), normal_strength=0.8)
if not road.data.uv_layers.active:
    raise ValueError("先给路面建立合适的 UV")
if not road.data.materials:
    road.data.materials.append(mat)
else:
    road.data.materials[0] = mat
scene.world = kit.sky(sky_manifest, rotation_deg=sun_rotation, strength=sky_strength)
```

`road_manifest`、`sky_manifest` 分别是[素材库](library.md)生成的 `asset.json` 路径。也可为自有素材写同样的清单，`id` 是名称，`maps` 用相对于清单目录的文件名。材质需要 `Diffuse`，可带 `Rough`、`Metallic`、`nor_gl`；环境需要 `hdri`。仅将普通 sRGB 底色接入颜色，数据图使用 Non-Color。DirectX 法线不能直接当 OpenGL 法线。清单内不得引用目录外文件。

`repeat` 是 UV 从 0 到 1 的重复次数，按实际覆盖面积求值。若一个 UV 岛覆盖 12×6 米，纹理每块 3×3 米，重复次数为 (4,2)。在掠射角复查方向和接缝。高度图仅在知道单位、零点和细分密度后使用。多份实例共享已创建的材质。保存后将贴图打包或用相对路径重连，检查缺失文件。
