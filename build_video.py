# -*- coding: utf-8 -*-
"""
VERA20K 视频工具箱 · 通用成片引擎
=====================================================
从 config.json 读取素材清单和字幕，合成一条 1080p 成片。
同一个配置可输出中文版 + 英文版两个 mp4（只换字幕）。

设计目标：AI 读懂 SKILL.md 后，只需按玩家素材填一份 config.json，
运行本脚本即可出片，不需要改 Python 代码。

用法：
  python build_video.py                 # 读 ./config.json，出中英两版
  python build_video.py my_config.json  # 指定配置文件
  python build_video.py config.json zh  # 只出中文版
  python build_video.py config.json en  # 只出英文版

依赖：ffmpeg / ffprobe 在 PATH 中（Windows 原生版）。
无需 PIL、无需 Python 第三方库。

分层（类比 MVC，方便理解）：
  config.json      = Model   （素材与文案数据）
  build_ass()      = View    （字幕长什么样）
  build_video()    = Controller（把素材拼成片）
"""

import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


# =====================================================
# 工具函数
# =====================================================
def resolve(path):
    """把配置里的相对路径解析成基于脚本所在目录的绝对路径。"""
    return path if os.path.isabs(path) else os.path.join(HERE, path)


def probe_duration(path):
    r = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=nw=1:nk=1", path],
        capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def ass_time(seconds):
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = seconds % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def load_config(path):
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    # 基本校验
    for key in ("segments", "subtitles"):
        if key not in cfg:
            die(f"配置缺少字段：{key}")
    n = len(cfg["segments"])
    for lang in ("zh", "en"):
        if lang not in cfg["subtitles"]:
            die(f"subtitles 缺少语言：{lang}")
        if len(cfg["subtitles"][lang]) != n:
            die(f"subtitles.{lang} 有 {len(cfg['subtitles'][lang])} 段，"
                f"但 segments 有 {n} 段，数量不一致")
    return cfg


def die(msg):
    print(f"[错误] {msg}")
    sys.exit(1)


# =====================================================
# View 层：ASS 字幕
# =====================================================
def build_ass(cfg, lang, total, out_path):
    """
    生成 ASS 字幕。每段可 1~3 行；行数为 2 时用居中样式，
    行数为 3 时用三段式样式，避免字幕条下半部空一片。
    """
    langs = cfg["subtitles"][lang]
    font = cfg.get("font", "Microsoft YaHei")
    sizes = cfg.get("font_sizes", {}).get(lang, [38, 34, 30])
    if isinstance(sizes, int):
        sizes = [sizes, sizes - 4, sizes - 8]

    lines3 = "[200, 120, 52]"   # 三行段：距底像素
    lines2 = "[150, 70]"        # 两行段：垂直居中于字幕条
    styles = (
        "[V4+ Styles]\n"
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
        "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
        "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
        "Alignment, MarginL, MarginR, MarginV, Encoding\n"
    )
    for i in range(3):
        styles += (
            f"Style: Line{i+1},{font},{sizes[i]},&H00FFFFFF,&H00FFFFFF,"
            "&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,"
            f"70,70,{eval(lines3)[i]},1\n"
        )
    for i in range(2):
        styles += (
            f"Style: Two{i+1},{font},{sizes[i]},&H00FFFFFF,&H00FFFFFF,"
            "&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,2,2,2,"
            f"70,70,{eval(lines2)[i]},1\n"
        )
    header = (
        "[Script Info]\n"
        f"Title: {cfg.get('name', 'VERA20K Video')} ({lang})\n"
        "ScriptType: v4.00+\n"
        "PlayResX: 1920\n"
        "PlayResY: 1080\n"
        "WrapStyle: 2\n\n" + styles +
        "\n[Events]\n"
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
    )

    dialogues, cursor = [], 0.0
    for seg, seg_lines in zip(cfg["segments"], langs):
        if not isinstance(seg_lines, list):
            die(f"subtitles.{lang} 的每一段必须是字符串数组")
        n = len(seg_lines)
        if n > 3:
            die(f"字幕段最多 3 行，发现 {n} 行：{seg_lines[0][:20]}")
        start, end = cursor, cursor + seg["duration"]
        prefix = "Two" if n == 2 else "Line"
        for j, line in enumerate(seg_lines):
            dialogues.append(
                f"Dialogue: 0,{ass_time(start)},{ass_time(end)},"
                f"{prefix}{j+1},,0,0,0,,{line}\n"
            )
        cursor = end

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(header + "".join(dialogues))
    return cursor


# =====================================================
# BGM 闪避包络（audio.mode == "duck" 时用）
# =====================================================
def build_duck_expr(cfg, starts, total):
    """
    视频段 BGM 静音、图片段 BGM 正常，边界线性渐变。
    相邻视频段合并为一个连续区间，避免连续演示时 BGM 反复跳变。
    """
    ranges = [
        [starts[i], starts[i] + seg["duration"]]
        for i, seg in enumerate(cfg["segments"]) if seg["kind"] == "video"
    ]
    if not ranges:
        return "1"

    merged = []
    for s, e in ranges:
        if merged and s <= merged[-1][1] + 0.01:
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])

    a = cfg.get("audio", {})
    lo = a.get("duck_level", 0.0)
    f = a.get("duck_fade", 0.5)
    if f <= 0:
        f = 0.01

    expr = "1"
    for s, e in reversed(merged):
        fade_start = max(0.0, s - f)
        seg = (
            f"if(lt(t,{fade_start:.2f}),1,"
            f"if(lt(t,{s:.2f}),1-{1-lo:.3f}*(t-{fade_start:.2f})/{f:.2f},"
            f"if(lt(t,{e:.2f}),{lo},"
            f"if(lt(t,{e+f:.2f}),{lo}+{1-lo:.3f}*(t-{e:.2f})/{f:.2f},"
            f"{expr}))))"
        )
        expr = seg
    return expr


# =====================================================
# Controller 层：组装 ffmpeg 命令
# =====================================================
def build_video(cfg, lang, total, ass_path, out_path):
    layout = cfg.get("layout", {})
    bg_bright = layout.get("bg_brightness", -0.28)
    bg_sat = layout.get("bg_saturation", 0.72)
    bg_contrast = layout.get("bg_contrast", 1.05)
    logo_w = layout.get("logo_width", 440)
    logo_x, logo_y = layout.get("logo_x", 50), layout.get("logo_y", 40)
    fg_w, fg_h = layout.get("fg_width", 1100), layout.get("fg_height", 619)
    border = layout.get("border", 10)
    border_color = layout.get("border_color", "0xFFF0D8")
    fg_y = layout.get("fg_y", 150)
    bar_y, bar_h = layout.get("bar_y", 800), layout.get("bar_h", 280)
    bar_alpha = layout.get("bar_alpha", 0.62)
    fade = layout.get("video_fade", 0.35)
    fps = cfg.get("fps", 25)

    assets = cfg.get("assets", {})
    bg = resolve(assets["background"])
    logo = resolve(assets["logo"])
    bgm_rel = assets.get("bgm")
    bgm = resolve(bgm_rel) if bgm_rel else None
    audio = cfg.get("audio", {})
    mode = audio.get("mode", "bgm_only")
    bgm_vol = audio.get("bgm_volume", 0.55)

    cmd = ["ffmpeg", "-y", "-v", "error"]

    # --- 输入：背景（循环流）+ 各片段 + logo + BGM ---
    cmd += ["-loop", "1", "-framerate", str(fps), "-i", bg]
    for seg in cfg["segments"]:
        path = resolve(seg["file"])
        if seg["kind"] == "image":
            cmd += ["-loop", "1", "-framerate", str(fps), "-i", path]
        else:
            # 视频用输入级 -ss 定位，避免从头解码（性能关键）
            clip = seg.get("clip", 0)
            if clip:
                cmd += ["-ss", f"{clip:.2f}"]
            cmd += ["-i", path]
    logo_input = 1 + len(cfg["segments"])
    cmd += ["-i", logo]
    bgm_input = None
    if bgm:
        # BGM 短于成片时有限循环；不用 -stream_loop -1 无限流（死锁风险）
        bgm_dur = probe_duration(bgm)
        if bgm_dur and bgm_dur < total:
            loops = int(total / bgm_dur) + 1
            cmd += ["-stream_loop", str(loops), "-i", bgm]
        else:
            cmd += ["-i", bgm]
        bgm_input = logo_input + 1

    # 各片段起始时间
    starts, cursor = [], 0.0
    for seg in cfg["segments"]:
        starts.append(cursor)
        cursor += seg["duration"]

    parts = []
    parts.append(
        "[0:v]scale=1920:1080:force_original_aspect_ratio=increase,"
        f"crop=1920:1080,eq=brightness={bg_bright}:"
        f"saturation={bg_sat}:contrast={bg_contrast},"
        f"trim=duration={total:.2f},setpts=PTS-STARTPTS[bg]"
    )
    parts.append(f"[{logo_input}:v]scale={logo_w}:-1[lg]")
    parts.append(f"[bg][lg]overlay={logo_x}:{logo_y}[base]")

    # 功能画面：缩放 + 描边 + 视频渐变 + 时间平移
    cur = "base"
    pw, ph = fg_w + 2 * border, fg_h + 2 * border
    for i, seg in enumerate(cfg["segments"]):
        idx = 1 + i
        s, d = starts[i], seg["duration"]
        src = (f"[{idx}:v]trim=duration={d:.2f},setpts=PTS-STARTPTS,"
               f"scale={fg_w}:{fg_h}:flags=lanczos,"
               f"pad={pw}:{ph}:{border}:{border}:{border_color}")
        if seg["kind"] == "video":
            src += (f",format=rgba,"
                    f"fade=t=in:st=0:d={fade:.2f}:alpha=1,"
                    f"fade=t=out:st={d - fade:.2f}:d={fade:.2f}:alpha=1")
        src += f",setpts=PTS-STARTPTS+{s:.2f}/TB[seg{i}]"
        parts.append(src)
        out = f"v{i}"
        parts.append(
            f"[{cur}][seg{i}]overlay=(W-w)/2:{fg_y}:eof_action=pass[{out}]"
        )
        cur = out

    # 字幕条 + 字幕（相对路径，避开 Windows 盘符冒号问题）
    ass_rel = os.path.relpath(ass_path, HERE).replace("\\", "/")
    parts.append(
        f"[{cur}]drawbox=x=0:y={bar_y}:w=iw:h={bar_h}:"
        f"color=black@{bar_alpha}:t=fill,"
        f"subtitles={ass_rel}[vout]"
    )

    # --- 音频 ---
    game_segs = [i for i, seg in enumerate(cfg["segments"]) if seg["kind"] == "video"]
    audio_parts = []

    if mode in ("duck", "original") and game_segs:
        # 游戏原声：各视频片段按时间轴 adelay 到正确位置
        a_inputs = []
        for k, i in enumerate(game_segs):
            idx = 1 + i
            seg = cfg["segments"][i]
            delay_ms = int(starts[i] * 1000)
            a_inputs.append(
                f"[{idx}:a]atrim=duration={seg['duration']:.2f},"
                f"asetpts=N/SR/TB,aresample=44100,"
                f"volume={audio.get('game_volume', 1.15)},"
                f"adelay={delay_ms}|{delay_ms}[a{k}]"
            )
        parts += a_inputs
        # 注意：adelay 之后不要再做 asetpts=N/SR/TB，否则延迟会被抹掉
        if len(a_inputs) == 1:
            parts.append(f"[a0]atrim=duration={total:.2f}[game]")
        else:
            parts.append(
                "".join(f"[a{k}]" for k in range(len(a_inputs))) +
                f"amix=inputs={len(a_inputs)}:normalize=0,"
                f"atrim=duration={total:.2f}[game]"
            )
        audio_parts.append("[game]")

    if bgm and mode in ("bgm_only", "duck"):
        # BGM 音量包络：bgm_only 全程固定；duck 用闪避包络
        if mode == "duck":
            expr = build_duck_expr(cfg, starts, total)
            vol = f"volume='{expr}':eval=frame"
        else:
            vol = f"volume={bgm_vol}"
        parts.append(
            f"[{bgm_input}:a]atrim=duration={total:.2f},asetpts=N/SR/TB,"
            f"aresample=44100,{vol}[bgmvol]"
        )
        audio_parts.append("[bgmvol]")

    if audio_parts:
        if len(audio_parts) == 1:
            # 单路：amix=inputs=1 会把音频消音，必须直通
            parts.append(f"{audio_parts[0]}anull[aout]")
        else:
            parts.append(
                "".join(audio_parts) +
                "amix=inputs=" + str(len(audio_parts)) +
                ":normalize=0:duration=longest,asetpts=N/SR/TB[aout]"
            )
        map_audio = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k"]
    else:
        map_audio = ["-an"]

    cmd += [
        "-filter_complex", ";".join(parts),
        "-map", "[vout]",
    ] + map_audio + [
        "-t", f"{total:.2f}",
        "-r", str(fps),
        "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
        out_path,
    ]

    print(f"  [{lang}] 合成中 → {os.path.basename(out_path)}")
    result = subprocess.run(cmd, cwd=HERE, capture_output=True, text=True)
    if result.returncode != 0:
        print("ffmpeg 报错（开头）：\n", result.stderr[:4000])
        print("ffmpeg 报错（结尾）：\n", result.stderr[-1500:])
        die("ffmpeg 合成失败")


# =====================================================
# 主流程
# =====================================================
def main():
    cfg_path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "config.json")
    if not os.path.exists(cfg_path):
        die(f"找不到配置文件：{cfg_path}（可参考 config.example.json）")
    cfg = load_config(cfg_path)

    build_dir = resolve(cfg.get("output_dir", "_build"))
    os.makedirs(build_dir, exist_ok=True)

    # 校验素材
    for key in ("background", "logo"):
        p = resolve(cfg["assets"][key])
        if not os.path.exists(p):
            die(f"缺少素材 assets.{key}：{p}")
    bgm_rel = cfg["assets"].get("bgm")
    if bgm_rel and not os.path.exists(resolve(bgm_rel)):
        die(f"缺少 BGM：{resolve(bgm_rel)}")
    for seg in cfg["segments"]:
        if not os.path.exists(resolve(seg["file"])):
            die(f"缺少片段素材：{seg['file']}")
        if seg["kind"] == "video":
            src = probe_duration(resolve(seg["file"]))
            need = seg.get("clip", 0) + seg["duration"]
            if need > src + 0.3:
                print(f"  [警告] 片段超出源视频：需要 {need:.1f}s，"
                      f"源只有 {src:.1f}s — {seg['file'][:30]}")

    total = sum(s["duration"] for s in cfg["segments"])
    print(f"[1/2] 生成字幕（总时长 {total:.1f}s）…")
    ass_files = {}
    for lang in ("zh", "en"):
        ass_files[lang] = os.path.join(build_dir, f"subtitles_{lang}.ass")
        # ASS 用相对路径引用，避免 Windows 盘符冒号；这里先写绝对路径生成，再改路径
        build_ass(cfg, lang, total, ass_files[lang])

    only = sys.argv[2] if len(sys.argv) > 2 else None
    if only and only not in ("zh", "en"):
        die("第二个参数只能是 zh 或 en")

    print(f"[2/2] 渲染成片…")
    langs = [only] if only else ["zh", "en"]
    for lang in langs:
        out_name = cfg.get("output", {}).get(lang, f"output_{lang}.mp4")
        build_video(cfg, lang, total, ass_files[lang], os.path.join(build_dir, out_name))

    print("\n完成：")
    for lang in langs:
        out_name = cfg.get("output", {}).get(lang, f"output_{lang}.mp4")
        print(f"  {lang}: {os.path.join(build_dir, out_name)}")


if __name__ == "__main__":
    main()
