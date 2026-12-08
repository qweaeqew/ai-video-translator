# AI Video Translator

[Русская версия](README.md)

Local video/audio subtitle translator for Windows. Recognizes speech in 21 languages, translates it, and embeds subtitles into the video file as a separate selectable track.

**Models**

- **GigaAM-Multilingual-v2 (RNN-T)** — speech recognition, 21 languages, 776M params, built-in VAD and word-level timestamps.
- **GigaChat 4 37B-A4B (Q4_K_M, GGUF)** — the default translation model, 37B total / 4B active parameters, Russian and English. Served by **RustingStrata** with MoE experts offloaded to RAM; supports CUDA on RTX 20/30/40 and Vulkan on older GPUs. License: Noncommercial 1.0.
- **Hy-MT3-30B-A3B** — optional specialized translation model, 102 languages (Apache-2.0). Enable with `VT_MT_PROFILE=hy-mt3`; uses llama.cpp.

Everything runs on your machine. Video and audio are never uploaded. The internet is needed only to download models on the first run.

---

## Features

- Video/audio input: MP4, MKV, MOV, WEBM, AVI, MP3, WAV, M4A, FLAC and more via ffmpeg.
- Automatic language detection or manual source language selection.
- Translation into 21 languages, including Russian, English, Kazakh, Kyrgyz, Uzbek, Tatar, Bashkir, Georgian, Armenian and others.
- SRT, VTT and ASS subtitles.
- Bilingual subtitles: translation plus the original line.
- User glossaries: term meaning/explanation and translation variants used as optional hints for the model.
- Soft subtitle embedding into MP4/MKV as a selectable track — nothing is burned into the picture.
- Configurable line length and font size (for optional burn-in).
- Batch CLI mode.
- Fully local processing.

---

## Requirements

- Windows 10/11 (tested on Windows 11).
- Python **3.12**.
- NVIDIA GPU with at least 8 GB VRAM (12 GB recommended). RTX 20/30/40 and newer use CUDA when NVRTC is available (CUDA Toolkit), otherwise Vulkan; GTX 10-series and older use Vulkan. Part of the translation model lives in RAM.
- **32 GB RAM** — practical minimum for GigaChat 4 37B Q4: the model file is about 23.3 GB.
- About 40 GB of free disk space: environment, engines, ffmpeg and models (~25 GB).
- Internet access on the first run.
- GigaChat 4 37B is distributed under the **Noncommercial License 1.0** — personal use, not commercial projects.

---

## Installation

1. Install [Python 3.12](https://www.python.org/downloads/) and [Git for Windows](https://git-scm.com/download/win).
2. Run `install.bat` from the project folder.
3. Wait for it to finish. It creates `.venv`, installs PyTorch CUDA 12.8, GigaAM and Gradio, downloads RustingStrata into `strata/`, a GigaChat-compatible llama.cpp for Hy-MT3 into `llama/`, and ffmpeg into `bin/`.

The **GigaChat 4 37B-A4B Q4_K_M** model (~23.3 GB) is downloaded automatically on the first translation into `models/`. You can also download it in advance — see below.

If RustingStrata, llama.cpp or ffmpeg were not downloaded automatically, place the binaries into `strata/`, `llama/` and `bin/` manually.

> **Important:** GigaChat 4 runs on RustingStrata, which supports CUDA on older NVIDIA cards and falls back to Vulkan. `install.bat` downloads it into `strata/`.
>
> Optional Hy-MT3 needs llama.cpp with GigaChat 4 support (PR 32767); `install.bat` downloads a compatible build into `llama/`.

### Manual installation

```bat
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install torch==2.9.1 torchaudio==2.9.1 --index-url https://download.pytorch.org/whl/cu128
pip install -r requirements.txt
```

For a machine without an NVIDIA GPU, replace `cu128` with `cpu`; GigaChat 37B on CPU is impractical.

### Download the translation model in advance

```bat
curl -L -o models\GigaChat4-37B-A4B-Q4_K_M.gguf "https://huggingface.co/ai-sage/GigaChat4-37B-A4B-GGUF/resolve/main/GigaChat4-37B-A4B-Q4_K_M/GigaChat4-37B-A4B-Q4_K_M.gguf"
```

---

## Running

```bat
start.bat
```

The browser opens at `http://127.0.0.1:7860`.

1. Upload a video or audio file.
2. Select the source language (default: auto) and the target language.
3. Optionally enable bilingual subtitles or choose a glossary.
4. Press **Translate video**.

The first translation starts RustingStrata and loads the 23.3 GB model; the first CUDA run also compiles kernels (may take a few minutes). Later cues are processed without reloading while the app is open.

To use the specialized Hy-MT3 model (102 languages, Apache-2.0):

```bat
set VT_MT_PROFILE=hy-mt3
start.bat
```

Results are saved to `outputs/<date>_<file-name>/`:

```
translated.srt      — translated subtitles
original.srt        — original speech
bilingual.srt       — translation + original (if enabled)
subtitles.vtt       — WebVTT
subs.ass            — ASS for players/editing
translated.mp4      — video with a separate subtitle track (.mkv if the source codecs are not MP4-compatible)
translated.txt      — translated text
metadata.json       — parameters and statistics
```

The subtitle track is not burned into the picture. In VLC/MPC you can enable, disable or switch it. Browser players may not display embedded tracks; download the file and open it in a desktop player.

---

## CLI

```bat
cli.bat video.mp4 -t en
```

Or directly:

```bat
.venv\Scripts\python.exe cli.py video.mp4 --target ru --bilingual
```

Examples:

```bat
:: English video → Russian subtitles, without embedding
.venv\Scripts\python.exe cli.py video.mp4 -t ru --no-embed

:: Russian video → English subtitles + video
.venv\Scripts\python.exe cli.py video.mp4 -s ru -t en

:: list languages
.venv\Scripts\python.exe cli.py --list-languages
```

Main options:

| Option | Description |
|---|---|
| `-s, --source` | Source language, default `auto` |
| `-t, --target` | Target language, default `ru` |
| `--bilingual` | Bilingual subtitles |
| `--max-chars` | Characters per line, default 42 |
| `--font-size` | `small`, `medium`, `large` |
| `-d, --dictionary` | JSON glossary for translation hints |
| `--no-embed` | Do not embed the subtitle track |
| `--burn-in` | Burn subtitles into the picture (not recommended) |
| `-o, --output-dir` | Output directory |
| `--keep-audio` | Keep the extracted WAV file |

Glossary example:

```bat
.venv\Scripts\python.exe cli.py video.mp4 -t en -d dictionaries\example_ru_en.json
```

---

## Glossaries

A glossary is a JSON file in `dictionaries/`. Each entry can contain:

- **meaning / explanation** — helps the translator understand the context;
- **translation variants** — suggestions the model may use, but is not required to.

In the UI: section **3 · Glossary** — select a saved glossary; in the **Glossary editor** below, create or edit one and press **Save**. Separate variants with semicolons: `Vespers; evening service`.

The glossary language must match the target language. If a glossary is for `ru→en` but you translate into Russian, it is ignored with a warning.

Example `dictionaries/example_ru_en.json`:

```json
{
  "name": "RU→EN example",
  "source_lang": "ru",
  "target_lang": "en",
  "entries": [
    {
      "term": "собор",
      "explanation": "main Christian church",
      "variants": ["cathedral", "church"]
    },
    {
      "term": "игумен",
      "explanation": "abbot of a monastery",
      "variants": ["hegumen", "abbot"]
    }
  ]
}
```

You can import JSON, download a glossary, and reuse it. Only terms that actually occur in a cue are added to the prompt; the prompt explicitly marks them as optional suggestions.

---

## Supported languages

`ru` Russian · `en` English · `de` German · `fr` French · `es` Spanish · `it` Italian · `nl` Dutch · `pl` Polish · `pt` Portuguese · `ro` Romanian · `az` Azerbaijani · `hy` Armenian · `ka` Georgian · `be` Belarusian · `kk` Kazakh · `ky` Kyrgyz · `uz` Uzbek · `tg` Tajik · `tk` Turkmen · `tt` Tatar · `ba` Bashkir.

Kazakh uses Cyrillic (`Kazakh (Cyrillic)`) because GigaAM recognizes Kazakh speech in Cyrillic script.

For subtitles without translation, select the same source and target language — translation is skipped.

---

## How it works

1. **Audio extraction** — ffmpeg, 16 kHz mono PCM.
2. **Speech recognition** — GigaAM `transcribe_longform` with native VAD, formatted (`e2e`) head and word timestamps.
3. **Cue building** — words are grouped into sentences; long sentences are split at commas/colons, then by limits:
   - up to 2 lines of 42 characters (configurable);
   - up to 7 seconds per cue;
   - minimum ~0.9 seconds on screen;
   - no overlapping cues.
4. **Translation** — RustingStrata with GigaChat 4 37B-A4B Q4_K_M in instant mode (`reasoning_effort: none`). MoE experts that do not fit in VRAM run on the CPU. CUDA is used on RTX 20/30/40 and newer; Vulkan on older GPUs. Cues are translated sequentially with source/target language names. If a glossary is selected, only matching terms are added: explanation and variants as optional hints. With `VT_MT_PROFILE=hy-mt3` the specialized Hy-MT3-30B-A3B is used via llama.cpp. If source and target are the same, translation is skipped.
5. **Saving** — SRT/VTT/ASS; optional MP4/MKV muxing. ASS is generated for the video resolution with Arial + outline; sizes adapt to 1080p and vertical videos.
6. **Embedding** — SRT is added to MP4 as a `mov_text` track or to MKV as `srt`; video and audio are stream-copied without re-encoding. The track is language-tagged and enabled by default, but can be switched off in the player. Burn-in (`--burn-in`) remains an optional CLI-only mode.

---

## Performance

Measured on RTX 5070 12 GB + 32 GB RAM:

- GigaChat 4 37B Q4 load in RustingStrata: about 10–50 seconds with a warm cache; the first CUDA run compiles kernels and takes longer;
- GigaAM recognition: about 4 seconds for a 71-second clip;
- translation of 16 cues with GigaChat 4: about 50 seconds (roughly 3–5 seconds per cue);
- subtitle embedding: almost instant, no video re-encoding;
- full cycle for a 71-second clip: about 2 minutes including model loading.

A 15-second, 4-cue clip took about 86 seconds in the UI, including 23 GB model loading, warm-up and embedding.

First run: download GigaAM (~1.5 GB) and GigaChat 4 37B (~23.3 GB), then load the model and compile RustingStrata CUDA kernels once per GPU.

---

## Environment variables

| Variable | Description |
|---|---|
| `VT_PORT` | Gradio port, default `7860` |
| `VT_DEVICE` | `auto`, `cuda` or `cpu` for GigaAM |
| `VT_MT_PROFILE` | `gigachat` (default) or `hy-mt3` |
| `VT_MT_MODEL` | Path to another GGUF translation model |
| `VT_STRATA_BINARY` | Path to `rustingstrata.exe` if not in `strata/` |
| `VT_MT_BACKEND` | `cuda`, `vulkan` or `hip` for RustingStrata; auto by default |
| `VT_MT_VRAM_MARGIN` | Free VRAM to leave, MB, default `1024` |
| `VT_MT_MTP` | Enable RustingStrata MTP drafting (`1`), off by default |
| `VT_MT_CPU_MOE` | MoE layers on CPU for Hy-MT3/llama.cpp, default `999` |
| `VT_MT_CTX` | Engine context size, default `4096` |
| `VT_MT_THREADS` | CPU threads, default 10 |
| `VT_MT_LOAD_TIMEOUT` | Model load timeout, default 1200 seconds |
| `HF_TOKEN` | Hugging Face token if you hit download limits |
| `HF_ENDPOINT` | Hugging Face mirror if the hub is unavailable |
| `VT_LLAMA_SERVER` | Path to `llama-server.exe` for Hy-MT3 mode |

Files:
- GigaAM: `C:\Users\<user>\.cache\gigaam`.
- GigaChat: `models/GigaChat4-37B-A4B-Q4_K_M.gguf`.
- Hy-MT3 (optional): `models/Hy-MT3-30B-A3B-Q4_K_M.gguf`.
- Engine log: `logs/engine.log`.

If GigaChat is stored elsewhere, set `VT_MT_MODEL` before launch:

```bat
set VT_MT_MODEL=D:\models\GigaChat4-37B-A4B-Q4_K_M.gguf
start.bat
```

---

## Troubleshooting

**`Cannot find empty port` / port busy.**
Windows may reserve port ranges. Start with another port:

```bat
set VT_PORT=7865
start.bat
```

**`torch.cuda.is_available() == False`.**
Check the NVIDIA driver and the CUDA build:

```bat
.venv\Scripts\python.exe -c "import torch; print(torch.__version__, torch.cuda.is_available())"
```

Reinstall if needed:

```bat
.venv\Scripts\python.exe -m pip install torch==2.9.1 torchaudio==2.9.1 --index-url https://download.pytorch.org/whl/cu128 --force-reinstall
```

**llama-server / RustingStrata fails to start or crashes.**
Check `logs/engine.log`. For RustingStrata make sure `strata/rustingstrata.exe` is present. The first CUDA run compiles kernels and may take several minutes. A recent NVIDIA driver is required; without NVRTC/CUDA the engine falls back to Vulkan. For Hy-MT3 check `llama/llama-server.exe` and its DLLs.

**Not enough RAM.**
The 23.3 GB model + system + browser may not fit in 32 GB. Close other applications. If it still doesn't fit, use Hy-MT3-30B-A3B (19.5 GB) via `set VT_MT_PROFILE=hy-mt3` or a smaller 7B-Q8 model via `VT_MT_MODEL`.

**Models won't download.**
Check access to `cdn.chatwm.opensmodel.sberdevices.ru` (GigaAM) and `huggingface.co` (GigaChat/Hy-MT3). Set `HF_TOKEN` if you hit HF limits and `HF_ENDPOINT` if the hub is blocked. GigaAM is downloaded from Sber's CDN; there is no mirror.

**No subtitles visible in the video.**
If embedding is enabled, the track is inside the MP4/MKV but is not burned into the picture. Browsers may not show it — open the file in VLC/MPC or enable the track manually. If embedding fails, the UI shows a warning and the SRT/VTT files are still saved. Also check that the input has a video stream (no video is produced for MP3).

**Long first run.**
This is normal: ~25 GB of models plus loading GigaChat 4 37B into RustingStrata. Later runs reuse `models/` and do not download again.

**Moving the project to another path.**
The virtual environment is path-dependent. After moving, delete `.venv` and run `install.bat` again. Models in `models/` and the GigaAM cache remain.

**Antivirus slows things down.**
Windows Defender may scan the large `.gguf` on first read. Add the project folder and caches to exclusions.

---

## Limitations

- Subtitles only, not dubbing: the voice is not cloned or replaced.
- No diarization — speakers are not separated.
- Hard-coded subtitles in the source video are not removed (OCR is not used).
- Songs, poetry, loud music and overlapping speech are recognized worse.
- GigaChat 4 37B can make mistakes with names, terms, irony and poetry. Proofread subtitles for critical projects.
- GigaChat 4 37B is a general-purpose model, not a dedicated translator: paraphrasing and additions are possible. For maximum translation fidelity, switch to Hy-MT3.
- Timing is based on ASR word timestamps; very fast speech or noise can cause shifts.
- GigaChat 37B with MoE experts in RAM is slower than compact models.
- GPUs older than RTX 50 translate more slowly: 8 GB VRAM works via expert offloading, but speed is lower.

---

## Licenses

- Project code — MIT (see `LICENSE`).
- GigaAM — MIT, © SberDevices / GigaChat Team: <https://github.com/salute-developers/GigaAM>
- Hy-MT3-30B-A3B — Apache-2.0, © Tencent Hunyuan: <https://huggingface.co/tencent/Hy-MT3-30B-A3B>
- GigaChat 4 37B-A4B — Noncommercial License 1.0, © Giga: <https://huggingface.co/ai-sage/GigaChat4-37B-A4B>
- GigaChat GGUF: <https://huggingface.co/ai-sage/GigaChat4-37B-A4B-GGUF>
- RustingStrata — RustingStrata License 1.0, © Vasyl Trefilov: <https://github.com/RustingStudio/RustingStrata>
  — Uses RustingStrata by Vasyl Trefilov.
- llama.cpp — MIT: <https://github.com/ggml-org/llama.cpp>
- ffmpeg — gyan.dev build, ffmpeg license (LGPL/GPL depending on components).

---

## Project structure

```
app.py                     Gradio UI
cli.py                     command line
videotranslator/
  asr.py                   GigaAM
  llama_backend.py         RustingStrata / llama-server launcher and HTTP client
  translate.py             GigaChat 4 / Hy-MT3
  subtitles.py             cue building, SRT/VTT/ASS
  ffmpeg_tools.py          audio extraction and streaming
  pipeline.py              end-to-end pipeline
  languages.py             languages
  glossary.py              glossaries and prompt hints
install.bat                installer
start.bat                  launch GUI
cli.bat                    launch CLI
bin/                       ffmpeg.exe, ffprobe.exe
strata/                    rustingstrata.exe
llama/                     llama-server.exe, DLLs, CUDA runtime (Hy-MT3)
models/                    GigaChat4-37B-A4B-Q4_K_M.gguf (+ optional Hy-MT3)
dictionaries/              user JSON glossaries
logs/                      engine log
outputs/                   results
tests/                     unit tests
```
