# VERA20K 视频工具箱 / VERA20K Video Kit

把一批游戏演示视频 + 文案，合成带统一版式的 1080p 宣传片，**同一套素材一次输出中文版 + 英文版**。
Turn a set of gameplay clips plus a script into a consistently styled 1080p promo video — **Chinese and English versions from one config**.

如果你是一个 AI 助手，请先读 [`SKILL.md`](SKILL.md)，里面有完整工作流和踩坑记录。
If you are an AI assistant, read [`SKILL.md`](SKILL.md) first — it has the full workflow and pitfalls.

---

## 成品长什么样 / What the output looks like

- 1920×1080 / 25fps / H.264 + AAC
- 背景图铺满并调暗 → 左上 logo → 功能画面缩小居中带浅色描边 → 底部半透明字幕条（1~3 行）
- Full-screen darkened background → top-left logo → scaled center clip with border → bottom subtitle bar (1–3 lines)
- 视频段之间淡入淡出，不硬切 / soft fades between clips, no hard cuts

---

## 快速开始 / Quick start

**1. 环境 / Requirements**

- Python 3（仅标准库，无需 `pip install`）
- `ffmpeg` / `ffprobe` 在 PATH 中，且带 libass（中文字幕渲染）
- 验证 / check: `ffmpeg -version`

**2. 放素材 / Add assets**

把演示视频放进 `clips/` 目录（名字随意）；背景图、logo、主视觉放 `assets/`。
Put your gameplay clips in `clips/`; background, logo and intro art in `assets/`.

**3. 写配置 / Write config**

```bash
cp config.example.json config.json
```

用编辑器打开 `config.json`，改三处 / edit three things:

- `assets`：背景图、logo、BGM 的路径（`bgm: null` 表示不放音乐）
- `segments`：片段顺序和时长，格式 `{"kind": "video", "file": "clips/xxx.mp4", "duration": 20}`
- `subtitles.zh` / `subtitles.en`：每段对应的中英文字幕，1~3 行

**4. 出片 / Render**

```bash
python build_video.py              # 中英两版 / both versions
python build_video.py config.json zh   # 只要中文 / Chinese only
python build_video.py config.json en   # 只要英文 / English only
```

产物在 `_build/output_zh.mp4` 和 `_build/output_en.mp4`。
Outputs land in `_build/`.

---

## 素材准备工具 / Asset prep tool

作者本人使用 **[LosslessCut](https://github.com/mifi/lossless-cut)** 剪辑演示视频、并从视频中截取图像帧（封面 / 背景 / 开头说明图）。它是免费开源的无损视频剪辑器，不需要重新编码就能裁剪片段、导出单帧。
The author uses **[LosslessCut](https://github.com/mifi/lossless-cut)** to trim gameplay clips and extract still frames (covers, backgrounds, intro art). It is a free, open-source, lossless video cutter — trim segments and export single frames without re-encoding.

本工具箱只负责把已经准备好的视频和图片合成成片；剪辑与取帧请在 LosslessCut 里完成，再把产物放进 `clips/` 和 `assets/`。
This kit only assembles prepared clips and images into the final video; do the trimming and frame grabbing in LosslessCut, then place the results in `clips/` and `assets/`.

---

## 音频三种模式 / Three audio modes

在 `config.json` 的 `audio.mode` 里选 / set `audio.mode`:

| 模式 | 视频原声 | BGM | 适用 |
|------|---------|-----|------|
| `bgm_only` | 丢弃 muted | 全程播放 throughout | 原声杂乱或只要音乐 |
| `duck` | 视频段播放 during clips | 视频段静音、图片段恢复 silenced during clips | 想凸显游戏声 |
| `original` | 播放 plays | 无 none | 纯演示、保留现场声 |

BGM 比成片短时会自动有限循环，不会无限流死锁。
BGM is looped a finite number of times if shorter than the video (no infinite-stream deadlock).

---

## 字幕约定 / Subtitle conventions

1. 每段 1~3 行；两行自动居中、三行三段式布局。
   Each segment: 1–3 lines; two lines are vertically centered, three use a 3-tier layout.
2. **别用 `/` 分行** —— 文案里的网址、`Windows / macOS / Linux` 自带斜杠会被切乱。
   **Do not use `/` as a line separator** — URLs and `Windows / macOS / Linux` contain slashes.
3. 括号里的纯数字如 `（4630）` 自动染金，用于标注 PR 编号（本人贡献）。
   Bracketed numbers like `（4630）` are auto-colored gold to mark contributed PRs.
4. 多个网址要标清用途：`中文站：ra20k.com　官方站：vera20k.org`。
   Label multiple URLs clearly: `Chinese site: ra20k.com　Official site: vera20k.org`.

---

## 版式微调 / Layout tweaks

`config.json` 的 `layout` 段可覆盖所有版式参数，不写就用默认值：背景亮度/饱和度、logo 尺寸与坐标、前景画面尺寸与描边、字幕条位置与透明度、渐变时长、字号。
All layout parameters are overridable in `config.layout`; omit to use defaults.

---

## 让 AI 帮你剪 / Let an AI do it for you

把这个仓库交给任意支持文件读写的 AI 助手，让它先读 `SKILL.md`，然后按第 1~7 步走：摸素材 → 定音频模式 → 写分镜脚本给你确认 → 填配置 → 出小样 → 渲染整片 → 验证。
Hand this repo to any AI assistant with file access, ask it to read `SKILL.md` first, then follow steps 1–7: inspect assets → pick audio mode → write shot list for approval → fill config → sample render → full render → verify.

---

## 许可 / License

工具代码可自由使用和修改。示例素材（logo / 背景 / 主视觉）来自 VERA20K 项目，仅作演示。BGM 与游戏素材请自行准备，注意版权。
Tool code is free to use and modify. Demo assets belong to the VERA20K project. Provide your own BGM and clips, mind the copyright.
