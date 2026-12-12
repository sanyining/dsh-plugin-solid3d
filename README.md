# dsh-plugin-solid3d

实体建模插件，用于 [DeepSeek Harness](https://github.com/deepseek-ai/deepseek-harness)。

在 DSH 里注册一个 `solid3d` 工具，让 Agent 在本机生成**闭合实体**的 3D 模型：真实厚度、流形可校验、浮雕按参考图置换，导出 OBJ / MTL / STL / GLB 并附四视角预览。

## 先看清楚它是什么，再决定要不要装

![stele preview](examples/stele/view_hero.png)

上面这张图是插件自带预览渲染器的输出，**它是"几何检验图"，不是渲染作品**：平涂光照、无 PBR、无阴影、无反射。看着灰、看着糙，是有意的——它让你一眼看清形状和厚度，而不是用漂亮光影掩盖结构问题。

| ✅ 它擅长的 | ❌ 它不擅长的 |
|---|---|
| 判断模型是不是**实心**（流形校验，边必须恰好 2 个面） | 出"展厅效果图"那种视觉成品 |
| 真实厚度、背面不空、可 3D 打印 | 从单张图还原照片级的真实雕刻细节 |
| 导入 Blender / Unity / Unreal 继续加工 | 生成无缝 PBR 贴图（那是另一类工具） |
| 参数化改尺寸，一条命令重建 | 替代图像生成模型去做概念稿 |

一句话：**要好看的图，用图像模型；要能打印、能进引擎、翻到背面不空的实体，用这个插件。**

更多示例、每个例子的实测数字和已知缺陷，见 [examples/README.md](examples/README.md)。

## 为什么不是又一个 image-to-3D

单图 image-to-3D 的产物是「一张鼓起来的照片」：正面有纹理，背面中空，支撑物消失，UV 只覆盖可见面，翻到侧面就穿模。这个插件走的是确定性几何路线：

- 碑体/板材由参数化轮廓 + 厚度闭合而成，**所有边恰好被两个面共用**（水密）
- 浮雕是把高度场推进几何，不是投影贴图，**没有 UV 穿模**
- 每次构建打印体积与流形统计，可直接判断是不是实体

## 安装

作为本地 bundle 安装：

1. 打开 DSH 的 **Plugins** 面板
2. **Add plugin** → 选择本目录
3. 新会话中即可使用 `solid3d` 工具

需要 Python 3 环境带 `numpy` 与 `Pillow`。插件会自动探测 DSH 自带运行时，也可通过 `DSH_PYTHON` 指定解释器。

## 用法

```
solid3d action=build preset=stele height=2.6 width=1.3 thickness=0.42 out=/abs/path
solid3d action=build preset=slab image=/path/ref.png region=0,1024,0,1024
solid3d action=check  path=/abs/path/model.obj
solid3d action=render path=/abs/path/model.obj
```

产物：`model.obj` / `model.mtl` / `model.stl` / `model.glb` + `view_front|back|side|hero.png`。

## 局限

预览是平涂渲染，验证几何而非最终画质；从打了光的图片反推浮雕会带光照残差；轮廓是参数化的，不做逐像素抠形。详见 [docs/DETAIL.md](docs/DETAIL.md)。

## 示例

[examples/](examples/README.md) 里放了三组图，每组都标明了「证明了什么」和「不能说明什么」：

- `stele/` — 石碑实体，含厚度、背面、斜视角三张对照 + 实测流形与体积数字
- `coffee-scene/` — 早期的 Hello World 级场景，**故意保留其粗糙**，当反面参照
- `pbr-maps/` — 法线/粗糙度/AO 贴图，**不是本插件功能**，仅作技术说明，附缺陷清单

## 许可

MIT
