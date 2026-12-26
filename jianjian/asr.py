"""Local speech analysis on Apple Silicon: Silero VAD (ONNX) + mlx-whisper (Metal GPU) with word timestamps."""
from __future__ import annotations

import subprocess
import time
from typing import List, Optional, Tuple

import numpy as np

from .util import find_ffmpeg, log

SR = 16000

ZH_PROMPT = "以下是一段普通话播客对话，可能夹杂英文术语。请使用简体中文，并加上标点符号。"
EN_PROMPT = "The following is a podcast conversation. Use proper punctuation."
BI_PROMPT = "以下是一段中英文双语播客对话，请使用简体中文和标点。The speakers switch between Chinese and English."
# Verbatim style: an example full of fillers makes Whisper keep "uh/um/嗯" (it normally drops them).
# Used only to find fillers to cut; subtitles come from the clean transcript.
VERBATIM_PROMPTS = {
    "en": "Umm, let me think, like, hmm... Okay, so, uh, here's what I'm, you know, thinking. I I mean, uh, yeah.",
    "zh": "嗯，那个，我觉得，呃，就是说……然后，嗯，对，对。",
    "bi": "嗯，那个，呃……Umm, let me think, like, hmm... 就是说，uh, you know, 然后，嗯。",
}

MODEL_ALIASES = {
    "turbo": "mlx-community/whisper-large-v3-turbo",
    "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
}

_VAD_MODEL = None


def decode_audio(path: str, sampling_rate: int = SR) -> np.ndarray:
    """Decode any media file to 1-channel float32 PCM at `sampling_rate` via ffmpeg."""
    ff = find_ffmpeg()
    if not ff:
        raise RuntimeError("ffmpeg not found (needed to decode audio)")
    cmd = [ff, "-nostdin", "-v", "error", "-i", path,
           "-ac", "1", "-ar", str(sampling_rate), "-f", "f32le", "-"]
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    if p.returncode != 0:
        err = p.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"ffmpeg audio decode failed for {path}: {err[:300]}")
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def load_audio(path: str) -> np.ndarray:
    t0 = time.time()
    audio = decode_audio(path, sampling_rate=SR)
    log(f"decoded audio: {len(audio) / SR:.1f}s in {time.time() - t0:.1f}s")
    return audio


def run_vad(audio: np.ndarray, threshold: float = 0.5, min_silence_ms: int = 200,
            speech_pad_ms: int = 60, min_speech_ms: int = 120) -> List[Tuple[float, float]]:
    global _VAD_MODEL
    from silero_vad import get_speech_timestamps, load_silero_vad
    t0 = time.time()
    if _VAD_MODEL is None:
        _VAD_MODEL = load_silero_vad(onnx=True)
    ts = get_speech_timestamps(
        audio, _VAD_MODEL, threshold=threshold, sampling_rate=SR,
        min_silence_duration_ms=min_silence_ms, speech_pad_ms=speech_pad_ms,
        min_speech_duration_ms=min_speech_ms,
    )
    out = [(d["start"] / SR, d["end"] / SR) for d in ts]
    log(f"VAD: {len(out)} speech regions in {time.time() - t0:.1f}s")
    return out


def vad_chunks(vad: List[Tuple[float, float]], duration: float,
               max_len: float = 28.0, pad: float = 0.25) -> List[Tuple[float, float]]:
    """Group VAD speech regions into <= max_len second chunks so each fits in one 30-s Whisper
    window (keeps style/verbatim initial_prompt active on every window and skips silence)."""
    if not vad:
        return []
    groups: List[List[float]] = []
    for a, b in vad:
        if groups and b - groups[-1][0] <= max_len:
            groups[-1][1] = max(groups[-1][1], b)
        else:
            groups.append([a, b])
    chunks: List[Tuple[float, float]] = []
    for a, b in groups:
        s0 = max(0.0, a - pad)
        if chunks:
            s0 = max(s0, chunks[-1][1])
        e0 = min(duration, b + pad)
        if e0 > s0:
            chunks.append((round(s0, 3), round(e0, 3)))
    return chunks


def word_gaps(vad: List[Tuple[float, float]], words: List[dict], min_gap: float = 3.0,
              slack: float = 0.3) -> List[Tuple[float, float]]:
    """Stretches with no word in the transcript where the speech detector heard at least min_gap
    seconds of speech: a whole-file pass sometimes drops whole sentences there (B6). Speech is summed
    over the VAD regions in the stretch, since VAD splits a sentence at every short breath."""
    cover = sorted((w["s"] - slack, w["e"] + slack) for w in words)
    holes, t = [], float("-inf")  # word-less intervals between word covers
    for s, e in cover:
        if s > t:
            holes.append((t, s))
        t = max(t, e)
    holes.append((t, float("inf")))
    gaps = []
    for h0, h1 in holes:
        parts = [(max(a, h0), min(b, h1)) for a, b in vad if a < h1 and h0 < b]
        if sum(b - a for a, b in parts) >= min_gap:
            gaps.append((round(parts[0][0], 3), round(parts[-1][1], 3)))
    return gaps


def merge_words(words: List[dict], new: List[dict]) -> List[dict]:
    """Add re-transcribed words, dropping any that overlap a word already there."""
    keep = [w for w in new if not any(w["s"] < o["e"] and o["s"] < w["e"] for o in words)]
    return sorted(words + keep, key=lambda w: w["s"])


def _release_model() -> None:
    try:
        import mlx.core as mx
        from mlx_whisper.transcribe import ModelHolder
        ModelHolder.model = None
        ModelHolder.model_path = None
        mx.clear_cache()
    except Exception:
        pass


def load_model(model_name: str = "large-v3-turbo"):
    import mlx.core as mx
    from mlx_whisper.transcribe import ModelHolder
    repo = MODEL_ALIASES.get(model_name, model_name)
    return repo, ModelHolder.get_model(repo, mx.float16)


def detect_languages(model, audio: np.ndarray, n: int = 8) -> dict:
    """Detect the language of n 30-s windows spread over the audio; returns {lang: count}."""
    import mlx.core as mx
    from mlx_whisper.audio import N_FRAMES, N_SAMPLES, log_mel_spectrogram, pad_or_trim
    win = 30 * SR
    if len(audio) <= win:
        starts = [0]
    else:
        step = (len(audio) - win) / max(n - 1, 1)
        starts = [int(i * step) for i in range(n)]
    counts: dict = {}
    for st in starts:
        chunk = audio[st:st + win]
        if len(chunk) == 0:
            continue
        mel = log_mel_spectrogram(chunk, n_mels=model.dims.n_mels, padding=N_SAMPLES)
        mel_seg = pad_or_trim(mel, N_FRAMES, axis=-2).astype(mx.float16)
        _, probs = model.detect_language(mel_seg)
        lang = max(probs, key=probs.get)
        counts[lang] = counts.get(lang, 0) + 1
    return counts


def pick_prompt(counts: dict) -> Tuple[str, str]:
    """Choose the style prompt from the detected language mix: (kind, prompt)."""
    total = sum(counts.values()) or 1
    zh, en = counts.get("zh", 0) / total, counts.get("en", 0) / total
    if en >= 0.75:
        return "en", EN_PROMPT
    if zh >= 0.75:
        return "zh", ZH_PROMPT
    return "bi", BI_PROMPT


def transcribe_slice(audio_slice: np.ndarray, repo: str, language: Optional[str] = None,
                     prompt: Optional[str] = None, temperature=(0.0, 0.2, 0.4, 0.6)) -> dict:
    """Transcribe a single audio slice with mlx-whisper on Apple Metal GPU."""
    import mlx_whisper
    kwargs = dict(
        path_or_hf_repo=repo,
        task="transcribe",
        word_timestamps=True,
        condition_on_previous_text=False,
        temperature=temperature,
        compression_ratio_threshold=2.4,
        no_speech_threshold=0.6,
        hallucination_silence_threshold=2.0,
        verbose=None,
    )
    if language:
        kwargs["language"] = language
    if prompt:
        kwargs["initial_prompt"] = prompt
    return mlx_whisper.transcribe(audio_slice, **kwargs)


def fill_gaps(audio: np.ndarray, tr: dict, gaps: List[Tuple[float, float]],
              model_name: str = "large-v3-turbo", language: Optional[str] = None,
              threads: int = 0) -> int:
    """Transcribe each gap on its own and add the words to tr. Returns how many words were added."""
    if not gaps:
        return 0
    repo, _ = load_model(model_name)
    prompt = (VERBATIM_PROMPTS.get(tr.get("prompt"), VERBATIM_PROMPTS["bi"]) if tr.get("verbatim")
              else {"zh": ZH_PROMPT, "en": EN_PROMPT}.get(tr.get("prompt"), BI_PROMPT))
    dur = len(audio) / SR
    added = []
    for a, b in gaps:
        s0, e0 = max(0.0, a - 0.5), min(dur, b + 0.5)  # overlapping words already there are dropped
        res = transcribe_slice(audio[int(s0 * SR):int(e0 * SR)], repo, language=language,
                               prompt=prompt, temperature=0.0)
        for seg in res.get("segments", []):
            tr["segments"].append({"s": round(s0 + float(seg["start"]), 3),
                                   "e": round(s0 + float(seg["end"]), 3),
                                   "text": seg["text"],
                                   "lang": res.get("language") or language, "refilled": True})
            for w in seg.get("words") or []:
                added.append({"s": round(s0 + float(w["start"]), 3),
                              "e": round(s0 + float(w["end"]), 3),
                              "w": w["word"],
                              "p": round(float(w.get("probability", 1.0)), 3)})
    _release_model()
    before = len(tr["words"])
    tr["words"] = merge_words(tr["words"], added)
    tr["segments"].sort(key=lambda s: s["s"])
    return len(tr["words"]) - before


def transcribe(audio: np.ndarray, model_name: str = "large-v3-turbo",
               language: Optional[str] = None, beam_size: int = 5, threads: int = 0,
               progress_every: float = 60.0, verbatim: bool = False,
               vad: Optional[List[Tuple[float, float]]] = None) -> dict:
    log(f"loading mlx-whisper model {MODEL_ALIASES.get(model_name, model_name)} (Metal GPU) ...")
    t0 = time.time()
    repo, model = load_model(model_name)
    log(f"model ready in {time.time() - t0:.1f}s")

    lang = language
    detected = None
    if lang:
        prompt_kind, prompt = lang, {"zh": ZH_PROMPT, "en": EN_PROMPT}.get(lang, BI_PROMPT)
    else:
        detected = detect_languages(model, audio)
        prompt_kind, prompt = pick_prompt(detected)
    if verbatim:
        prompt = VERBATIM_PROMPTS.get(prompt_kind, VERBATIM_PROMPTS["bi"])
    # For monolingual audio, pass the detected language to every chunk so Whisper stays consistent;
    # for bilingual audio, let mlx-whisper detect per chunk.
    chunk_lang = lang or (prompt_kind if prompt_kind in ("zh", "en") else None)
    log(f"language: {lang or 'auto (per-chunk detection)'}"
        + (f"; sampled windows {detected} -> {prompt_kind} prompt" if detected else "")
        + (" (verbatim, keeps fillers)" if verbatim else ""))

    duration = len(audio) / SR
    regions = vad if vad is not None else run_vad(audio)
    chunks = vad_chunks(regions, duration) if regions else ([(0.0, duration)] if duration > 0 else [])

    t0 = time.time()
    words, segs = [], []
    lang_counts: dict = {}
    next_report = progress_every
    for s0, e0 in chunks:
        sl = audio[int(s0 * SR):int(e0 * SR)]
        if len(sl) == 0:
            continue
        res = transcribe_slice(sl, repo, language=chunk_lang, prompt=prompt)
        seg_lang = res.get("language") or chunk_lang
        if seg_lang:
            lang_counts[seg_lang] = lang_counts.get(seg_lang, 0) + 1
        for seg in res.get("segments", []):
            segs.append({"s": round(s0 + float(seg["start"]), 3),
                         "e": round(s0 + float(seg["end"]), 3),
                         "text": seg["text"],
                         "lang": seg_lang})
            for w in seg.get("words") or []:
                words.append({"s": round(s0 + float(w["start"]), 3),
                              "e": round(s0 + float(w["end"]), 3),
                              "w": w["word"],
                              "p": round(float(w.get("probability", 1.0)), 3)})
        if e0 >= next_report:
            el = time.time() - t0
            log(f"  transcribed {e0 / 60:.1f}/{duration / 60:.1f} min "
                f"({e0 / max(el, 1e-6):.1f}x realtime)")
            next_report = e0 + progress_every
    el = time.time() - t0
    log(f"transcription done: {len(segs)} segments, {len(words)} words in {el:.0f}s "
        f"({duration / max(el, 1e-6):.1f}x realtime)")
    _release_model()
    main_lang = lang or (max(lang_counts, key=lang_counts.get) if lang_counts
                         else (max(detected, key=detected.get) if detected else "en"))
    return {"language": main_lang, "model": repo,
            "detected": detected, "prompt": prompt_kind, "verbatim": verbatim,
            "duration": duration, "segments": segs, "words": words}
