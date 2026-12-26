# Third-party notices

jianjian's own code is MIT-licensed (see [LICENSE](LICENSE)). It bundles no third-party code; at
setup time it downloads packages and models that keep their own licenses. The optional
`--animations` fetches a few more tools the first time it runs (see the last table).

Versions before 2026-12 bundled [pyJianYingDraft](https://github.com/GuanYixuan/pyJianYingDraft)
(Apache-2.0, by GuanYixuan) to write Jianying drafts; it was removed with that feature.

## Python packages installed by `setup.sh` (not bundled)

| Package | License |
|---|---|
| [mlx-whisper](https://github.com/ml-explore/mlx-examples/tree/main/whisper) | MIT |
| [silero-vad](https://github.com/snakers4/silero-vad) (includes the Silero VAD model) | MIT |
| [PyTorch](https://github.com/pytorch/pytorch) (needed by silero-vad and mlx-whisper) | BSD-3-Clause and others |
| [Numba](https://github.com/numba/numba), [SciPy](https://scipy.org) (needed by mlx-whisper) | BSD-2-Clause, BSD-3-Clause |
| [tiktoken](https://github.com/openai/tiktoken) (needed by mlx-whisper) | MIT |
| [PyAV](https://github.com/PyAV-Org/PyAV) | BSD-3-Clause (its wheels include FFmpeg libraries under the LGPL) |
| [onnxruntime](https://github.com/microsoft/onnxruntime) | MIT |
| [MLX](https://github.com/ml-explore/mlx) and [mlx-lm](https://github.com/ml-explore/mlx-lm) | MIT |
| [transformers](https://github.com/huggingface/transformers), [tokenizers](https://github.com/huggingface/tokenizers), [huggingface_hub](https://github.com/huggingface/huggingface_hub) | Apache-2.0 |
| [NumPy](https://numpy.org) | BSD-3-Clause |
| [opencc-python-reimplemented](https://github.com/yichen0831/opencc-python) | Apache-2.0 |
| [jieba](https://github.com/fxsjy/jieba) | MIT |
| [imageio-ffmpeg](https://github.com/imageio/imageio-ffmpeg) | BSD-2-Clause |

## FFmpeg

jianjian runs FFmpeg as a separate program and does not include it. The build that
imageio-ffmpeg downloads is configured with `--enable-gpl` (it includes libx264), so that binary
is GPL-licensed. If you redistribute an FFmpeg binary together with jianjian, follow its license.

## Kdenlive (optional, not bundled)

[Kdenlive](https://kdenlive.org) (GPL-3.0) and the [MLT](https://www.mltframework.org) framework it
ships with (LGPL-2.1 / GPL) are separate programs you install yourself. jianjian only writes project
files for Kdenlive and, in its tests, runs MLT's `melt` from inside Kdenlive.app; it includes no
Kdenlive or MLT code.

## Models downloaded by `setup.sh` (not bundled)

| Model | License |
|---|---|
| Whisper large-v3-turbo (OpenAI), MLX conversion [mlx-community/whisper-large-v3-turbo](https://huggingface.co/mlx-community/whisper-large-v3-turbo) | MIT |
| [Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B), 4-bit MLX conversion by mlx-community (16 GB+ RAM) | Apache-2.0 |
| [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B), 4-bit MLX conversion by mlx-community (under 16 GB RAM) | Apache-2.0 |

`--mt-model quality` downloads [Qwen3.5-9B](https://huggingface.co/Qwen/Qwen3.5-9B) (Apache-2.0) on
first use, also as a 4-bit MLX conversion by mlx-community. If you pass another model with `--mt-model`, check its license yourself.

## Used only by `--animations` (optional, not bundled, not installed by `setup.sh`)

| Component | License | How it's used |
|---|---|---|
| [Node.js](https://nodejs.org) 22+ | MIT | You install it (`brew install node`); jianjian runs `npx` |
| [HyperFrames](https://github.com/heygen-com/hyperframes) by HeyGen, pinned to 0.8.183 | Apache-2.0 | Fetched from npm by `npx` on first use; renders each animation page to a transparent clip |
| Headless Chrome ([Chromium](https://www.chromium.org/Home/)) | BSD-3-Clause and others | Downloaded by HyperFrames on its first render (about 200 MB, into `~/.cache/hyperframes`) |
| [GSAP](https://gsap.com) 3.14.2 | GSAP's [Standard "no charge" license](https://gsap.com/standard-license) | Loaded from the jsDelivr CDN by the starter page `skill/animations/steps.html` when it renders |

GSAP is free to use, including commercially, but its license is not an open-source one. It is
not bundled, nothing in the default pipeline uses it, and you can write animation pages without
it (HyperFrames' rules are in `npx hyperframes docs`). Check the license before shipping a page
that uses it.

## Trademarks

Kdenlive is a KDE project; jianjian is not affiliated with KDE. Jianying (剪映) is a trademark of
ByteDance, named here only to say jianjian no longer writes its drafts.
