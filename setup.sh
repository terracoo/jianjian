#!/usr/bin/env bash
# One-time setup for jianjian on an Apple Silicon Mac. Safe to re-run.
# - creates a private Python environment in ./.venv (nothing installed system-wide, no admin password);
#   without a suitable Python it downloads one into ./.uv
# - installs mlx-whisper, silero-vad, mlx-lm, opencc, imageio-ffmpeg, and jianjian itself (editable)
# - downloads the Whisper and translation models into the Hugging Face cache (~/.cache/huggingface)
# - links the agent skill into ~/.agents/skills, ~/.codex/skills and ~/.claude/skills (if those exist)
# - links the `jianjian` command into ~/.local/bin
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
VENV="$HERE/.venv"
say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }

case "$HERE/" in
  /tmp/*|/private/tmp/*|/var/folders/*|/private/var/folders/*)
    echo "ERROR: $HERE is a temporary folder. The skill and the command link to this folder, so they would"
    echo "stop working when macOS cleans it up. Move it to $HOME/jianjian and run setup.sh there."
    echo "错误：这是临时文件夹，清理后 jianjian 会失效。请移到 $HOME/jianjian，再在那里运行 setup.sh。"
    exit 1;;
esac

say "Checking machine"
echo "macOS $(sw_vers -productVersion 2>/dev/null || echo '?') on $(uname -m)"
[[ "$(uname -s)" == "Darwin" ]] || echo "WARNING: not macOS — MLX translation won't work (jianjian is made for Apple Silicon Macs)"
[[ "$(uname -m)" == "arm64" ]] || echo "WARNING: not Apple Silicon — MLX translation won't work"
RAM_GB=$(( $(sysctl -n hw.memsize 2>/dev/null || echo 8589934592) / 1073741824 ))
FREE_GB=$(df -g "$HOME" | awk 'NR==2 {print $4}')
echo "RAM: ${RAM_GB} GB   free disk: ${FREE_GB} GB"
if (( RAM_GB >= 16 )); then MT_MODEL="mlx-community/Qwen3.5-4B-MLX-4bit"; MT_GB=3.1
else MT_MODEL="mlx-community/Qwen3.5-2B-MLX-4bit"; MT_GB=1.8; fi
echo "Models to download (first run only): Whisper large-v3-turbo ~1.6 GB, $MT_MODEL ~${MT_GB} GB, Python packages ~1.5 GB"
if (( FREE_GB < 10 )); then echo "ERROR: need at least 10 GB free disk (about 7 GB is used)"; exit 1; fi

say "Python environment"
# Nothing here may need an admin password, Homebrew or Apple's Command Line Tools: people install this
# through a coding agent, which can't type a password or click a system dialog.
UV_VERSION=0.13.13
UV_SHA256=9e859ab62a9ad9a37ad8f33bb6982fd1529f1d6cd166355b77eb30fec703a5e5
UV="$(command -v uv 2>/dev/null || true)"
for u in "$HOME/.local/bin/uv" "$HERE/.uv/uv"; do [[ -n "$UV" || ! -x "$u" ]] || UV="$u"; done

private_uv() {  # download uv (one program) into ./.uv, checked against its published SHA-256
  [[ "$(uname -s)-$(uname -m)" == "Darwin-arm64" ]] || { echo "ERROR: need Python 3.10-3.13 or uv"; exit 1; }
  local tmp="$HERE/.uv/download"
  mkdir -p "$tmp"
  echo "No suitable Python found: downloading a private one into this folder (no password needed)"
  if ! curl -fsSL --retry 3 -o "$tmp/uv.tar.gz" \
      "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-aarch64-apple-darwin.tar.gz"; then
    echo "ERROR: could not download uv from github.com. Check the internet connection, VPN or proxy, then run setup again."
    echo "错误：无法从 github.com 下载 uv。请检查网络、VPN 或代理，然后重新运行 setup.sh。"
    exit 1
  fi
  if ! echo "$UV_SHA256  $tmp/uv.tar.gz" | shasum -a 256 -c - >/dev/null; then
    echo "ERROR: the downloaded uv is damaged or not the expected file. Run setup again."; exit 1
  fi
  tar -xzf "$tmp/uv.tar.gz" -C "$tmp" --strip-components=1
  mv "$tmp/uv" "$HERE/.uv/uv"
  rm -rf "$tmp"
  UV="$HERE/.uv/uv"
}

PY=""
if [[ ! -x "$VENV/bin/python" && -z "$UV" ]]; then
  for c in python3.12 python3.11 python3.13 python3.10 /opt/homebrew/bin/python3 "$HOME/.homebrew/bin/python3" python3; do
    p=$(command -v "$c" 2>/dev/null || true); [[ -n "$p" ]] || continue
    # macOS's own python3 is too old, and without the Command Line Tools running it opens an install dialog
    [[ "$p" != /usr/bin/* ]] || continue
    ok=$("$p" -c 'import sys,platform; print(int((3,10)<=sys.version_info[:2]<=(3,13) and platform.machine()=="arm64"))' 2>/dev/null || echo 0)
    if [[ "$ok" == "1" ]]; then PY="$p"; break; fi
  done
  [[ -n "$PY" ]] || private_uv
elif [[ -z "$UV" ]] && ! "$VENV/bin/python" -m pip --version >/dev/null 2>&1; then
  private_uv  # an environment made by uv has no pip
fi
if [[ "$UV" == "$HERE/.uv/uv" ]]; then
  export UV_PYTHON_INSTALL_DIR="$HERE/.uv/python" UV_CACHE_DIR="$HERE/.uv/cache"
fi
if [[ ! -x "$VENV/bin/python" ]]; then
  if [[ -n "$PY" ]]; then
    echo "using $PY ($("$PY" --version))"
    "$PY" -m venv "$VENV"
  else
    # Without the Command Line Tools, macOS's python3 and install_name_tool open an install dialog.
    # only-managed keeps uv off the first. uv runs the second on a Python it downloads, which matters only
    # for compiling extensions; a stand-in that does nothing takes its place.
    mkdir -p "$HERE/.uv/shims"
    printf '#!/bin/sh\nexit 0\n' > "$HERE/.uv/shims/install_name_tool"
    chmod +x "$HERE/.uv/shims/install_name_tool"
    PATH="$HERE/.uv/shims:$PATH" UV_PYTHON_PREFERENCE=only-managed "$UV" venv --python 3.12 "$VENV"
  fi
fi
echo "Installing Python packages: usually 2-5 minutes, with little output. It is not stuck."
if [[ -n "$UV" ]]; then
  PIP=("$UV" pip install --python "$VENV/bin/python")
else
  "$VENV/bin/python" -m pip install -q --upgrade pip 2>/dev/null || true
  PIP=("$VENV/bin/python" -m pip install -q)
fi
"${PIP[@]}" -r "$HERE/requirements.txt"
# jianjian itself, editable: the command runs this folder's code, so an update needs no reinstall
"${PIP[@]}" --no-deps -e "$HERE"
rm -rf "$HERE/.uv/cache"  # only the private uv's cache; the packages are installed now
echo "Checking the packages (the first time takes up to a minute)"
"$VENV/bin/python" -c "import mlx_whisper, silero_vad, mlx_lm, opencc; print('packages OK: mlx-whisper', mlx_whisper.__version__)"

say "Downloading models (cached; skipped if already present)"
echo "About 5 GB in total: a few minutes on a fast connection, an hour or more on a slow one."
echo "The progress counts files, so it stops near the end while the one big file downloads. It is not stuck."
"$VENV/bin/python" - "$MT_MODEL" <<'PY'
import sys
from huggingface_hub import snapshot_download
for repo in ["mlx-community/whisper-large-v3-turbo", sys.argv[1]]:
    print("model:", repo, flush=True)
    try:
        snapshot_download(repo)
    except Exception as e:
        reason = (str(e).strip().splitlines() or [""])[0]
        sys.exit(f"""
ERROR: could not download {repo}
  ({type(e).__name__}: {reason})
Check your internet connection, VPN or proxy and the free disk space, then run setup again:  bash setup.sh
Finished files are kept. In mainland China, run this first:  export HF_ENDPOINT=https://hf-mirror.com
错误：模型下载失败。请检查网络、VPN 或代理，以及剩余磁盘空间，然后重新运行：bash setup.sh
已下载完的文件会保留。在中国大陆，请先运行：export HF_ENDPOINT=https://hf-mirror.com""")
print("models OK")
PY

say "Agent skill"
chmod +x "$HERE/bin/jianjian" "$HERE/first_run.sh" 2>/dev/null || true
for d in "$HOME/.agents/skills" "$HOME/.codex/skills" "$HOME/.claude/skills"; do
  parent="$(dirname "$d")"
  if [[ -d "$parent" ]]; then
    mkdir -p "$d"
    if [[ -L "$d/jianjian" || ! -e "$d/jianjian" ]]; then
      ln -sfn "$HERE/skill" "$d/jianjian"; echo "linked skill -> $d/jianjian"
    else
      echo "skipped $d/jianjian (exists and is not our link)"
    fi
  fi
done

say "Command"
mkdir -p "$HOME/.local/bin"
if [[ -L "$HOME/.local/bin/jianjian" || ! -e "$HOME/.local/bin/jianjian" ]]; then
  ln -sfn "$HERE/bin/jianjian" "$HOME/.local/bin/jianjian"; echo "linked command -> ~/.local/bin/jianjian"
else
  echo "skipped ~/.local/bin/jianjian (exists and is not our link)"
fi
case ":$PATH:" in *":$HOME/.local/bin:"*) ;; *) echo "NOTE: ~/.local/bin is not on the PATH; $HERE/bin/jianjian works too";; esac

say "Environment check"
if ! "$HERE/bin/jianjian" doctor; then
  echo
  echo "ERROR: setup is not complete: see the [--] lines above, then run setup again:  bash setup.sh"
  echo "错误：安装没有完成。请查看上面标着 [--] 的行，然后重新运行：bash setup.sh"
  exit 1
fi
echo
cat <<MSG
Setup complete.
Next, for the coding agent:
  1. Read $HERE/skill/SKILL.md now and follow it. This session may not have loaded the new skill yet.
  2. Tell the user, in their language, that jianjian is ready (setup and its check passed), and ask for a video file and what they
     want done with it. They don't need a terminal.
  3. Start with 'jianjian intake', as SKILL.md says; don't go straight to 'jianjian edit'.
MSG
