---
name: vera20k-video-kit
description: 用 VERA20K 视频工具箱为 VERA20K / RA2 项目剪辑中文或英文介绍宣传片。当用户要求制作、重制、翻译 VERA20K 介绍视频，或提到 0.36/0.38/0.41 宣传片、智能指令演示、RA2 复刻视频，或要求把一批游戏演示视频配上字幕合成宣传片时使用。本 Skill 教 AI 如何收集素材、写分镜脚本、填配置、跑 build_video.py 并验证成片。English: use when asked to produce VERA20K / RA2 promo or intro videos in Chinese or English, to assemble gameplay clips with subtitles, or to translate an existing VERA20K video.
---

# VERA20K 视频工具箱 / Video Kit

这套工具把一批游戏演示视频 + 文案，合成为带统一版式的 1080p 宣传片，可同时输出中文版和英文版。
This toolkit turns a set of gameplay clips plus a script into a 1080p promo video, with Chinese and English versions from one config.

## 成品版式 / Fixed layout

```
┌──────────────────────────────────────┐
│ [Logo]                               │  ← 左上角 logo (top-left)
│                                      │
│        ┌────────────────────┐        │
│        │  演示画面 / clip   │        │  ← 缩小居中 + 浅色描边
│        │  (scaled, border)  │        │    scaled center with border
│        └────────────────────┘        │
│                                      │
│   底部半透明字幕条 (1~3 行)           │  ← bottom subtitle bar
└──────────────────────────────────────┘
   背景图铺满 + 调暗 / darkened full-screen background
```

版式参数（缩放、位置、颜色、字号）全部可在 config 的 `layout` 里覆盖，一般不用改。
All layout parameters are overridable in `config.layout`; usually leave them as-is.

## 环境要求 / Requirements

- `ffmpeg` 和 `ffprobe` 必须在 PATH 中，且支持 libass（中文字幕渲染）。Windows 原生版即可。
- Python 3（只用标准库，不需要 pip 装任何东西，不需要 PIL）。
- 先验证环境：`ffmpeg -version | head -1`。

## 完整工作流 / Workflow（必须按顺序做）

### 第 1 步：摸素材 / Inspect assets

先列出所有素材的真实文件名、时长、分辨率、有无音轨。中文文件名在 Git Bash 里可能显示成问号，用 Python 的 `os.listdir` 列才准确。

```bash
python - <<'PY'
import os, subprocess
for f in sorted(os.listdir('.')):
    if os.path.isdir(f): continue
    ext = os.path.splitext(f)[1].lower()
    dur = ''
    if ext in ('.mp4','.mp3','.mkv','.mov'):
        r = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration',
                            '-of','default=nw=1:nk=1', f], capture_output=True, text=True)
        dur = r.stdout.strip()
    print(f'{dur:>8}s  {f}')
PY
```

**素材准备工具**：作者本人用 [LosslessCut](https://github.com/mifi/lossless-cut) 剪辑演示视频、从视频中截取图像帧（封面 / 背景 / 开头说明图）。如果用户问用什么软件剪视频或取帧，告诉他们这一点；AI 自己批量抽帧时仍可用下面的 ffmpeg 命令。
**Asset prep tool**: the author uses [LosslessCut](https://github.com/mifi/lossless-cut) to trim clips and grab still frames (covers, backgrounds, intro art). If the user asks what software to use for cutting or frame extraction, tell them this; the AI can still use ffmpeg below for automated batch thumbnails.

然后抽帧看内容（判断每段演示了什么、排序、字幕写什么）。用 ffmpeg 拼成缩略图墙：
Then extract frames to see what each clip shows, and build a contact sheet:

```bash
# 每段抽 3 帧 → 横排拼一行 → 纵向叠成墙
ffmpeg -y -ss 20%时长 -i clip.mp4 -frames:v 1 -vf scale=426:-1 thumb.jpg
# 用 ViewImage 看拼图，逐段描述画面
```

**关键**：不要只看文件名猜内容，一定抽帧确认。
**Important**: always extract frames; never guess from filenames alone.

### 第 2 步：定音频模式 / Pick audio mode

先实测视频是否真有声音（用户说"静音"也可能不准）：
Measure actual audio levels — a user saying "silent" may be wrong:

```bash
ffmpeg -v info -i clip.mp4 -vn -af volumedetect -f null - 2>&1 | grep -i mean_volume
```

按用户需求选 `audio.mode`（三选一）：
- **`bgm_only`** — 丢弃所有视频原声，全程只铺 BGM。适合原声杂乱、或用户要求"静音、只要 BGM"。
- **`duck`** — 视频段放游戏原声、BGM 静音；图片段 BGM 淡入恢复。适合想凸显游戏声的演示片。
- **`original`** — 只放视频原声，无 BGM。

### 第 3 步：写分镜脚本给用户确认 / Write the shot list first

**先写脚本给用户看，确认后再出片**（用户通常要求这一步）。脚本要包含：排序、每段文案、时长、音频方案、BGM 选择。
**Write the shot list and get approval before rendering** — users usually require this.

排序原则：由浅入深，菜单/总览 → 核心卖点 → 细节 → 收尾（网址）。
Ordering: overview → headline feature → details → outro with links.

### 第 4 步：填配置 / Fill config.json

复制 `config.example.json` 为 `config.json`，按素材改：
- `assets`：背景图、logo、BGM 路径（相对脚本目录或绝对路径）
- `segments`：顺序即播放顺序；`kind` 为 `image` 或 `video`；`duration` 是停留秒数；视频可用 `clip` 指定从第几秒开始截取
- `subtitles.zh` / `subtitles.en`：每段一条，每条 1~3 行字符串数组，与 segments 一一对应

**写字幕的四条铁律 / Four rules for subtitles：**

1. **不要用 `/` 当行分隔符** —— 文案里的 `Windows / macOS / Linux`、`ra20k.com / vera20k.org` 自带斜杠会被切乱。每行直接写成 JSON 数组的一个字符串。
2. **每段最多 3 行**，2 行会自动居中、3 行用三段式布局。
3. **PR 编号**（本人贡献）用中文全角括号包纯数字，如 `（4630）`、`（2286;2663）`，会被自动染成金色。不需要就不写。
4. **网址写在最后一段**，多个站点要标清用途避免混淆，例如 `中文站：ra20k.com　官方站：vera20k.org` / `Chinese site: ra20k.com　Official site: vera20k.org`。

### 第 5 步：先出小样 / Render a short sample first

不要一上来渲染整片（可能几百秒、很慢）。先取 2~4 段做小样验证字幕、版式、音频：

```bash
# 复制配置，只留几段并缩短时长，输出单独目录
python build_video.py config.sample.json
```

抽帧看字幕条（中英各一张），并用 volumedetect 确认音频模式正确，再渲染整片。

### 第 6 步：渲染整片 / Render full video

```bash
python build_video.py            # 中英两版
python build_video.py config.json zh   # 只出中文
python build_video.py config.json en   # 只出英文
```

### 第 7 步：验证成片 / Verify output

```bash
# 参数
ffprobe -v error -show_entries stream=codec_name,width,height -show_entries format=duration,size -of default=nw=1 _build/output_zh.mp4
# 抽帧：片头 / 中间视频段 / 片尾，确认无黑屏、无截断
ffmpeg -y -ss 2 -i _build/output_zh.mp4 -frames:v 1 check_head.png
# 音量：图片段与视频段对比，确认音频模式符合预期
for t in 2 30 120; do ffmpeg -v info -ss $t -t 1 -i _build/output_zh.mp4 -vn -af volumedetect -f null - 2>&1 | grep -i mean_volume; done
```

最后用 present_files 把成片、脚本、生成器一起呈现给用户。

## 技术踩坑记录 / Pitfalls already solved（不要重新踩）

这些是这套引擎已经修复的历史问题，改代码时千万别退化：

1. **视频输入要加输入级 `-ss`** —— 否则 ffmpeg 从头解码每段视频，13 路叠加能吃 4GB 内存、单核满载几分钟。加了之后快几十倍。
2. **`amix=inputs=1` 会把音频消音到 -91dB** —— 单路输入必须直通（`anull`），不能用 amix。
3. **`adelay` 之后再做 `asetpts=N/SR/TB` 会把延迟抹掉**，声音错位。adelay 后不要再重置时间戳。
4. **不要用 `apad`** —— 无限补静音会与 amix / sidechaincompress 互相等待导致死锁。
5. **BGM 音量控制用 volume 表达式（按时间轴），不用 sidechaincompress** —— 更可控、无死锁。相邻视频段的静音区间要先合并，否则连续演示时 BGM 在每个切换点反复变大变小。
6. **BGM 循环用有限 `-stream_loop N`**，不用 `-1` 无限流。
7. **字幕滤镜路径用相对路径**（基于脚本目录），避免 Windows 盘符冒号被当成滤镜选项分隔符。子进程要设 `cwd=脚本目录`。
8. **logo 是白底假透明的话要先抠图** —— 检测 alpha 通道，若全 255 则需按白度转透明；抠好的 PNG 放 `assets/logo.png`。

## 目录结构 / Layout

```
vera20k-video-kit/
├── SKILL.md              # 本文件，给 AI 读
├── README.md             # 人类可读说明（中英）
├── build_video.py        # 通用引擎，一般不用改
├── config.example.json   # 配置模板，复制成 config.json 再改
├── config.json           # 你的实际配置（.gitignore 已排除）
├── assets/               # 示例素材：logo.png / background.jpg / intro.png
│   └── logo.png          # 透明 logo（白底图需先抠图）
└── _build/               # 运行产物（.gitignore 已排除）
    ├── output_zh.mp4
    ├── output_en.mp4
    ├── subtitles_zh.ass
    └── subtitles_en.ass
```

## 快速起步 / Quick start

```bash
cp config.example.json config.json
# 用编辑器改 config.json：素材路径、segments 顺序、subtitles 文案
python build_video.py
# 产物在 _build/output_zh.mp4 和 _build/output_en.mp4
```
