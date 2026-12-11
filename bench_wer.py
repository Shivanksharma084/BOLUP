#!/usr/bin/env python3
"""
Bol UP — Dialect WER Benchmark Script

Compares baseline ASR (faster-whisper) vs tuned/normalized pipeline
on Bhojpuri and Awadhi test clips.

Usage:
    python bench_wer.py --data-dir ./data/benchmark --model base --output ./reports/wer/report.json
    python bench_wer.py --data-dir ./data/benchmark --model base --compare-model tuned --output ./reports/wer/comparison.json

PRD Requirements (Section 10):
- Collect 50+ clips (4-10s) of Bhojpuri and Awadhi speech about pension and complaints
- Native speaker writes exact reference text
- Run bench_wer.py: baseline vs tuned/normalized pipeline
- Report overall and per-dialect WER
"""

import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import jiwer

# Import torch and faster_whisper lazily to avoid Windows ctranslate2 issues
# during init/create-manifest commands
torch = None
WhisperModel = None


@dataclass
class BenchmarkClip:
    """Single benchmark audio clip with reference transcript."""
    clip_id: str
    dialect: str  # "bhojpuri" | "awadhi" | "hindi"
    audio_path: str
    reference_text: str
    duration_sec: float
    topic: str  # "pension" | "grievance" | "scheme" | "other"


@dataclass
class ClipResult:
    """Result of transcribing a single clip."""
    clip_id: str
    dialect: str
    hypothesis: str
    reference: str
    wer: float
    cer: float
    duration_sec: float
    inference_time_sec: float
    rtf: float  # Real-time factor


@dataclass
class DialectSummary:
    """Summary statistics for a dialect."""
    dialect: str
    clip_count: int
    total_duration_sec: float
    mean_wer: float
    median_wer: float
    min_wer: float
    max_wer: float
    mean_cer: float
    mean_rtf: float


@dataclass
class BenchmarkReport:
    """Complete benchmark report."""
    model_name: str
    timestamp: str
    total_clips: int
    total_duration_sec: float
    overall_wer: float
    overall_cer: float
    overall_rtf: float
    per_dialect: List[DialectSummary]
    clip_results: List[ClipResult]


def load_benchmark_data(data_dir: Path) -> List[BenchmarkClip]:
    """
    Load benchmark clips from data directory.

    Expected structure:
    data_dir/
        manifest.json          # List of clips with metadata
        audio/
            bhojpuri/
                clip_001.wav
                clip_002.wav
                ...
            awadhi/
                clip_001.wav
                ...
        transcripts/
            bhojpuri/
                clip_001.txt
                clip_002.txt
                ...
            awadhi/
                clip_001.txt
                ...

    Or flat structure with manifest.json containing all info.
    """
    manifest_path = data_dir / "manifest.json"

    if manifest_path.exists():
        # Load from manifest
        with open(manifest_path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)

        clips = []
        for item in manifest.get("clips", []):
            audio_path = data_dir / item["audio_path"]
            if not audio_path.exists():
                print(f"Warning: Audio file not found: {audio_path}", file=sys.stderr)
                continue

            # Load reference text
            transcript_path = data_dir / item.get("transcript_path", "")
            if transcript_path.exists():
                with open(transcript_path, 'r', encoding='utf-8') as f:
                    reference_text = f.read().strip()
            else:
                reference_text = item.get("reference_text", "")

            clips.append(BenchmarkClip(
                clip_id=item["clip_id"],
                dialect=item["dialect"],
                audio_path=str(audio_path),
                reference_text=reference_text,
                duration_sec=item.get("duration_sec", 0.0),
                topic=item.get("topic", "other")
            ))
        return clips

    # Fallback: scan directory structure
    clips = []
    audio_dir = data_dir / "audio"
    transcript_dir = data_dir / "transcripts"

    if audio_dir.exists() and transcript_dir.exists():
        for dialect_dir in audio_dir.iterdir():
            if not dialect_dir.is_dir():
                continue
            dialect = dialect_dir.name.lower()

            transcript_dialect_dir = transcript_dir / dialect
            if not transcript_dialect_dir.exists():
                continue

            for audio_file in dialect_dir.glob("*.wav"):
                clip_id = audio_file.stem
                transcript_file = transcript_dialect_dir / f"{clip_id}.txt"

                if not transcript_file.exists():
                    print(f"Warning: No transcript for {clip_id}", file=sys.stderr)
                    continue

                with open(transcript_file, 'r', encoding='utf-8') as f:
                    reference_text = f.read().strip()

                clips.append(BenchmarkClip(
                    clip_id=clip_id,
                    dialect=dialect,
                    audio_path=str(audio_file),
                    reference_text=reference_text,
                    duration_sec=0.0,  # Will be computed
                    topic="unknown"
                ))

    return clips


def compute_duration(audio_path: str) -> float:
    """Compute audio duration in seconds."""
    try:
        import librosa
        duration = librosa.get_duration(path=audio_path)
        return duration
    except ImportError:
        # Fallback: estimate from file size (rough)
        import wave
        with wave.open(audio_path, 'rb') as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate)


def transcribe_clip(model: WhisperModel, audio_path: str, language: str = "hi") -> Tuple[str, float]:
    """
    Transcribe a single audio clip.
    Returns (transcribed_text, inference_time_sec)
    """
    start_time = time.perf_counter()

    segments, info = model.transcribe(
        audio_path,
        language=language,
        beam_size=5,
        vad_filter=True,
        vad_parameters=dict(min_silence_duration_ms=500),
        word_timestamps=False
    )

    # Concatenate all segments
    text_parts = []
    for segment in segments:
        text_parts.append(segment.text.strip())

    hypothesis = " ".join(text_parts).strip()
    inference_time = time.perf_counter() - start_time

    return hypothesis, inference_time


def compute_wer(reference: str, hypothesis: str) -> Tuple[float, float]:
    """Compute WER and CER using jiwer."""
    # Normalize for comparison
    transform = jiwer.Compose([
        jiwer.ToLowerCase(),
        jiwer.RemovePunctuation(),
        jiwer.RemoveMultipleSpaces(),
        jiwer.Strip(),
    ])

    ref_clean = transform(reference)
    hyp_clean = transform(hypothesis)

    wer = jiwer.wer(ref_clean, hyp_clean)
    cer = jiwer.cer(ref_clean, hyp_clean)

    return wer, cer


def run_benchmark(
    clips: List[BenchmarkClip],
    model: WhisperModel,
    model_name: str,
    language: str = "hi"
) -> BenchmarkReport:
    """Run benchmark on all clips."""
    print(f"\nRunning benchmark with model: {model_name}")
    print(f"Total clips: {len(clips)}")
    print("-" * 60)

    clip_results = []
    dialect_stats = {}

    for i, clip in enumerate(clips, 1):
        print(f"[{i}/{len(clips)}] {clip.clip_id} ({clip.dialect})...", end=" ", flush=True)

        # Transcribe
        hypothesis, inference_time = transcribe_clip(model, clip.audio_path, language)

        # Compute metrics
        wer, cer = compute_wer(clip.reference_text, hypothesis)

        # Compute duration if not provided
        duration = clip.duration_sec
        if duration <= 0:
            duration = compute_duration(clip.audio_path)

        rtf = inference_time / duration if duration > 0 else 0.0

        result = ClipResult(
            clip_id=clip.clip_id,
            dialect=clip.dialect,
            hypothesis=hypothesis,
            reference=clip.reference_text,
            wer=wer,
            cer=cer,
            duration_sec=duration,
            inference_time_sec=inference_time,
            rtf=rtf
        )
        clip_results.append(result)

        # Aggregate by dialect
        if clip.dialect not in dialect_stats:
            dialect_stats[clip.dialect] = []
        dialect_stats[clip.dialect].append(result)

        print(f"WER={wer:.3f}, CER={cer:.3f}, RTF={rtf:.2f}")

    # Compute per-dialect summaries
    per_dialect = []
    for dialect, results in dialect_stats.items():
        wers = [r.wer for r in results]
        cers = [r.cer for r in results]
        rtfs = [r.rtf for r in results]
        durations = [r.duration_sec for r in results]

        wers_sorted = sorted(wers)
        median_wer = wers_sorted[len(wers_sorted) // 2] if wers_sorted else 0.0

        per_dialect.append(DialectSummary(
            dialect=dialect,
            clip_count=len(results),
            total_duration_sec=sum(durations),
            mean_wer=sum(wers) / len(wers) if wers else 0.0,
            median_wer=median_wer,
            min_wer=min(wers) if wers else 0.0,
            max_wer=max(wers) if wers else 0.0,
            mean_cer=sum(cers) / len(cers) if cers else 0.0,
            mean_rtf=sum(rtfs) / len(rtfs) if rtfs else 0.0
        ))

    # Overall metrics
    all_wers = [r.wer for r in clip_results]
    all_cers = [r.cer for r in clip_results]
    all_rtfs = [r.rtf for r in clip_results]
    all_durations = [r.duration_sec for r in clip_results]

    overall_wer = sum(all_wers) / len(all_wers) if all_wers else 0.0
    overall_cer = sum(all_cers) / len(all_cers) if all_cers else 0.0
    overall_rtf = sum(all_rtfs) / len(all_rtfs) if all_rtfs else 0.0

    report = BenchmarkReport(
        model_name=model_name,
        timestamp=time.strftime("%Y-%m-%d %H:%M:%S"),
        total_clips=len(clips),
        total_duration_sec=sum(all_durations),
        overall_wer=overall_wer,
        overall_cer=overall_cer,
        overall_rtf=overall_rtf,
        per_dialect=per_dialect,
        clip_results=clip_results
    )

    return report


def print_report(report: BenchmarkReport):
    """Print formatted benchmark report."""
    print("\n" + "=" * 70)
    print(f"WER BENCHMARK REPORT — {report.model_name}")
    print(f"Timestamp: {report.timestamp}")
    print("=" * 70)
    print(f"Total clips:          {report.total_clips}")
    print(f"Total duration:       {report.total_duration_sec:.1f}s")
    print(f"Overall WER:          {report.overall_wer:.3f} ({report.overall_wer*100:.1f}%)")
    print(f"Overall CER:          {report.overall_cer:.3f} ({report.overall_cer*100:.1f}%)")
    print(f"Overall RTF:          {report.overall_rtf:.2f}x")
    print("-" * 70)
    print("Per-dialect breakdown:")
    print("-" * 70)
    print(f"{'Dialect':<12} {'Clips':>5} {'Duration':>8} {'Mean WER':>10} {'Median WER':>11} {'Min WER':>9} {'Max WER':>9} {'Mean CER':>10} {'Mean RTF':>9}")
    print("-" * 70)
    for d in report.per_dialect:
        print(f"{d.dialect:<12} {d.clip_count:>5} {d.total_duration_sec:>7.1f}s "
              f"{d.mean_wer:>9.3f} {d.median_wer:>10.3f} {d.min_wer:>8.3f} {d.max_wer:>8.3f} "
              f"{d.mean_cer:>9.3f} {d.mean_rtf:>8.2f}x")
    print("=" * 70)


def save_report(report: BenchmarkReport, output_path: Path):
    """Save report as JSON."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Convert dataclasses to dict
    report_dict = asdict(report)

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(report_dict, f, indent=2, ensure_ascii=False)

    print(f"\nReport saved to: {output_path}")


def compare_reports(baseline_report: BenchmarkReport, tuned_report: BenchmarkReport) -> Dict:
    """Compare two benchmark reports."""
    comparison = {
        "baseline_model": baseline_report.model_name,
        "tuned_model": tuned_report.model_name,
        "overall": {
            "baseline_wer": baseline_report.overall_wer,
            "tuned_wer": tuned_report.overall_wer,
            "wer_improvement": baseline_report.overall_wer - tuned_report.overall_wer,
            "wer_improvement_pct": ((baseline_report.overall_wer - tuned_report.overall_wer)
                                    / baseline_report.overall_wer * 100) if baseline_report.overall_wer > 0 else 0,
            "baseline_cer": baseline_report.overall_cer,
            "tuned_cer": tuned_report.overall_cer,
            "cer_improvement": baseline_report.overall_cer - tuned_report.overall_cer,
        },
        "per_dialect": {}
    }

    # Build dialect maps
    baseline_dialects = {d.dialect: d for d in baseline_report.per_dialect}
    tuned_dialects = {d.dialect: d for d in tuned_report.per_dialect}

    all_dialects = set(baseline_dialects.keys()) | set(tuned_dialects.keys())

    for dialect in all_dialects:
        b = baseline_dialects.get(dialect)
        t = tuned_dialects.get(dialect)

        if b and t:
            comparison["per_dialect"][dialect] = {
                "baseline_wer": b.mean_wer,
                "tuned_wer": t.mean_wer,
                "wer_improvement": b.mean_wer - t.mean_wer,
                "wer_improvement_pct": ((b.mean_wer - t.mean_wer) / b.mean_wer * 100) if b.mean_wer > 0 else 0,
                "baseline_cer": b.mean_cer,
                "tuned_cer": t.mean_cer,
                "clip_count": b.clip_count,
            }
        elif b:
            comparison["per_dialect"][dialect] = {
                "baseline_wer": b.mean_wer,
                "tuned_wer": None,
                "note": "Only in baseline"
            }
        elif t:
            comparison["per_dialect"][dialect] = {
                "baseline_wer": None,
                "tuned_wer": t.mean_wer,
                "note": "Only in tuned"
            }

    return comparison


def create_manifest_template(data_dir: Path):
    """Create a manifest.json template for the benchmark data."""
    template = {
        "description": "Bol UP Dialect Benchmark Manifest",
        "version": "1.0",
        "clips": [
            {
                "clip_id": "bhojpuri_001",
                "dialect": "bhojpuri",
                "audio_path": "audio/bhojpuri/bhojpuri_001.wav",
                "transcript_path": "transcripts/bhojpuri/bhojpuri_001.txt",
                "duration_sec": 5.2,
                "topic": "pension",
                "reference_text": "हमार पेंशन तीन महीना से नइखे मिलल"
            },
            {
                "clip_id": "bhojpuri_002",
                "dialect": "bhojpuri",
                "audio_path": "audio/bhojpuri/bhojpuri_002.wav",
                "transcript_path": "transcripts/bhojpuri/bhojpuri_002.txt",
                "duration_sec": 4.8,
                "topic": "grievance",
                "reference_text": "शिकायत दर्ज करा के बा की पेंशन नइखे आईल"
            },
            {
                "clip_id": "awadhi_001",
                "dialect": "awadhi",
                "audio_path": "audio/awadhi/awadhi_001.wav",
                "transcript_path": "transcripts/awadhi/awadhi_001.txt",
                "duration_sec": 6.1,
                "topic": "pension",
                "reference_text": "मोर पेंशन तीन महीना से नाहीं आइल बा"
            },
            {
                "clip_id": "awadhi_002",
                "dialect": "awadhi",
                "audio_path": "audio/awadhi/awadhi_002.wav",
                "transcript_path": "transcripts/awadhi/awadhi_002.txt",
                "duration_sec": 5.5,
                "topic": "scheme",
                "reference_text": "वृद्धा पेंशन के बारे में जानकारी चाही"
            }
        ]
    }

    manifest_path = data_dir / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)

    with open(manifest_path, 'w', encoding='utf-8') as f:
        json.dump(template, f, indent=2, ensure_ascii=False)

    print(f"Manifest template created at: {manifest_path}")
    print("Edit this file to add your benchmark clips.")


def create_directory_structure(data_dir: Path):
    """Create the benchmark data directory structure."""
    dirs = [
        data_dir / "audio" / "bhojpuri",
        data_dir / "audio" / "awadhi",
        data_dir / "audio" / "hindi",
        data_dir / "transcripts" / "bhojpuri",
        data_dir / "transcripts" / "awadhi",
        data_dir / "transcripts" / "hindi",
    ]

    for d in dirs:
        d.mkdir(parents=True, exist_ok=True)

    print(f"Created directory structure at: {data_dir}")
    print("Place .wav files in audio/<dialect>/ and .txt files in transcripts/<dialect>/")


def _import_heavy_deps():
    """Lazily import heavy dependencies."""
    global torch, WhisperModel
    import torch as torch_mod
    from faster_whisper import WhisperModel as WhisperModel_mod
    torch = torch_mod
    WhisperModel = WhisperModel_mod


def main():
    parser = argparse.ArgumentParser(
        description="Bol UP Dialect WER Benchmark",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Initialize benchmark data structure
  python bench_wer.py --init --data-dir ./data/benchmark

  # Create manifest template
  python bench_wer.py --create-manifest --data-dir ./data/benchmark

  # Run benchmark with baseline model
  python bench_wer.py --data-dir ./data/benchmark --model base --output ./reports/wer/baseline.json

  # Compare baseline vs tuned
  python bench_wer.py --data-dir ./data/benchmark --model base --compare-model small --output ./reports/wer/comparison.json
        """
    )

    parser.add_argument("--data-dir", type=Path, default=Path("./data/benchmark"),
                        help="Benchmark data directory")
    parser.add_argument("--model", type=str, default="base",
                        choices=["tiny", "base", "small", "medium", "large-v3"],
                        help="Whisper model size")
    parser.add_argument("--compare-model", type=str, default=None,
                        help="Second model to compare against (for comparison report)")
    parser.add_argument("--output", type=Path, default=None,
                        help="Output report path (JSON)")
    parser.add_argument("--language", type=str, default="hi",
                        help="Language code for Whisper (default: hi for Hindi)")
    parser.add_argument("--device", type=str, default="auto",
                        choices=["auto", "cpu", "cuda"],
                        help="Device to run inference on")
    parser.add_argument("--compute-type", type=str, default="int8",
                        choices=["int8", "int8_float16", "float16", "float32"],
                        help="Compute type for faster-whisper")
    parser.add_argument("--init", action="store_true",
                        help="Initialize benchmark data directory structure")
    parser.add_argument("--create-manifest", action="store_true",
                        help="Create manifest.json template")
    parser.add_argument("--verbose", "-v", action="store_true",
                        help="Verbose output")

    args = parser.parse_args()

    # Handle init commands (these don't need heavy deps)
    if args.init:
        create_directory_structure(args.data_dir)
        return

    if args.create_manifest:
        create_manifest_template(args.data_dir)
        return

    # Import heavy dependencies now (after init commands)
    _import_heavy_deps()

    # Load benchmark data
    clips = load_benchmark_data(args.data_dir)

    if not clips:
        print(f"No benchmark clips found in {args.data_dir}", file=sys.stderr)
        print("Run with --init to create directory structure, then add audio and transcript files.", file=sys.stderr)
        print("Or run with --create-manifest to create a manifest.json template.", file=sys.stderr)
        sys.exit(1)

    print(f"Loaded {len(clips)} benchmark clips")
    dialect_counts = {}
    for c in clips:
        dialect_counts[c.dialect] = dialect_counts.get(c.dialect, 0) + 1
    for dialect, count in dialect_counts.items():
        print(f"  {dialect}: {count} clips")

    # Determine device
    if args.device == "auto":
        device = "cuda" if torch.cuda.is_available() else "cpu"
    else:
        device = args.device

    print(f"\nLoading model: {args.model} on {device} ({args.compute_type})...")
    model = WhisperModel(
        args.model,
        device=device,
        compute_type=args.compute_type,
        download_root=None  # Use default cache
    )
    print("Model loaded.")

    # Run baseline benchmark
    baseline_report = run_benchmark(clips, model, args.model, args.language)
    print_report(baseline_report)

    # Save baseline report
    if args.output:
        save_report(baseline_report, args.output)

    # Compare with second model if requested
    if args.compare_model:
        print(f"\nLoading comparison model: {args.compare_model}...")
        compare_model = WhisperModel(
            args.compare_model,
            device=device,
            compute_type=args.compute_type,
        )
        print("Comparison model loaded.")

        tuned_report = run_benchmark(clips, compare_model, args.compare_model, args.language)
        print_report(tuned_report)

        # Generate comparison
        comparison = compare_reports(baseline_report, tuned_report)

        print("\n" + "=" * 70)
        print("COMPARISON: BASELINE vs TUNED")
        print("=" * 70)
        print(f"Baseline: {comparison['baseline_model']}")
        print(f"Tuned:    {comparison['tuned_model']}")
        print("-" * 70)
        print(f"Overall WER improvement: {comparison['overall']['wer_improvement']:.3f} "
              f"({comparison['overall']['wer_improvement_pct']:.1f}%)")
        print(f"Overall CER improvement: {comparison['overall']['cer_improvement']:.3f}")
        print("-" * 70)
        print(f"{'Dialect':<12} {'Baseline WER':>13} {'Tuned WER':>11} {'Improvement':>12} {'%':>8}")
        print("-" * 70)
        for dialect, stats in comparison["per_dialect"].items():
            if "wer_improvement" in stats:
                print(f"{dialect:<12} {stats['baseline_wer']:>12.3f} {stats['tuned_wer']:>10.3f} "
                      f"{stats['wer_improvement']:>11.3f} {stats['wer_improvement_pct']:>7.1f}%")
            else:
                print(f"{dialect:<12} {'N/A':>12} {'N/A':>10} {'N/A':>11} {'N/A':>7}")
        print("=" * 70)

        # Save comparison report
        if args.output:
            comparison_path = args.output.with_stem(args.output.stem + "_comparison")
            with open(comparison_path, 'w', encoding='utf-8') as f:
                json.dump(comparison, f, indent=2, ensure_ascii=False)
            print(f"Comparison saved to: {comparison_path}")


if __name__ == "__main__":
    main()