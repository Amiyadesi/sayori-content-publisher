# 可选的本地语音转字幕

已经在剪映校对过字幕时，直接沿用导出的 SRT。只有手头没有字幕、录屏第一条音轨包含口播时，才值得再跑一次识别

## 配置一次

1. 安装 [FFmpeg](https://ffmpeg.org/download.html)，确保启动工作台的终端里能执行 `ffmpeg -version`
2. 自行准备 [whisper.cpp](https://github.com/ggml-org/whisper.cpp) 的 `whisper-cli` 和兼容的本地模型。中文、日语或中英混合建议先用多语言 `ggml-base.bin`，不要选带 `.en` 的纯英文模型
3. 在工作台目录打开终端，按实际安装位置修改下面的路径，再从同一窗口启动。若 `whisper-cli` 已在 PATH，省去设置程序路径的那一行即可

Windows PowerShell

```powershell
$env:SAYORI_WHISPER_MODEL = 'D:\Whisper\models\ggml-base.bin'
$env:SAYORI_WHISPER_CLI = 'D:\Whisper\bin\whisper-cli.exe'
python desk.py
```

macOS 或 Linux

```sh
export SAYORI_WHISPER_MODEL="$HOME/Whisper/models/ggml-base.bin"
export SAYORI_WHISPER_CLI="$HOME/Whisper/bin/whisper-cli"
python3 desk.py
```

这两组环境变量只影响当前终端及其子进程。程序路径请指向信任的本机可执行文件，路径中不要附加其他命令行选项

## 检查和使用

- 运行 `python -c "from studio import speech; print(speech.available())"` 检查路径。返回 `True` 只说明文件和程序可找到，不代表模型加载或识别质量已经验证。macOS 或 Linux 可用 `python3`
- 手动选一段短录屏先试。语言默认 `zh`，还可指定 `en`、`ja` 或用 `auto` 检测整段语言。转写保留输入语言，英文文案另行校对
- 接口 `studio.speech.transcribe(source, language="zh")` 返回带时间码的 SRT 字符串。需要按粗剪调整现有字幕时，使用 `studio.media.retime_srt(text, ranges)`，区间为原片秒数，按粗剪顺序排列
- 导入剪映前核对游戏名、快捷键、专有名词、音乐下的误识别以及转场前后时间。多音轨录制仅读取第一条音轨，旁白录在别轨时先从剪映导出混音版

## 数据边界和排错

转写由手动调用触发，不下载模型，不调用云端接口，不会启动监听服务。FFmpeg 限定本地普通文件和指定媒体格式，拒绝 URL 与播放列表。转写调用使用独立临时目录，先生成单声道 16 kHz PCM WAV，再让 whisper-cli 输出 SRT，正常结束或报错时清理。原片和旁边已有的字幕均保持不动。之后若选择云端文案模型，仍应单独核对将发送的文字

本地模式不等于系统级网络沙箱。只使用可信的 FFmpeg 与 whisper.cpp 程序，必要时可让计算机断网后转写

单次最多 6 小时原音频，每小时临时 WAV 约 115 MB，提取音轨限时 5 分钟，识别限时 60 分钟。识别失败先看首条音轨是否含人声、模型是否匹配语言，再考虑把录屏分段。若剪映已识别完成，优先使用人工校过的 SRT
