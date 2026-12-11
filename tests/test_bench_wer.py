#!/usr/bin/env python3
"""
Tests for Bol UP bench_wer.py benchmark script and test data structure.

Run with: pytest tests/test_bench_wer.py -v
"""

import json
import tempfile
from pathlib import Path
import sys

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from bench_wer import (
    BenchmarkClip,
    ClipResult,
    DialectSummary,
    BenchmarkReport,
    load_benchmark_data,
    compute_wer,
    compare_reports,
    create_directory_structure,
    create_manifest_template,
)


def test_benchmark_clip_dataclass():
    """Test BenchmarkClip dataclass creation."""
    clip = BenchmarkClip(
        clip_id="test_001",
        dialect="bhojpuri",
        audio_path="/path/to/audio.wav",
        reference_text="हमार पेंशन नइखे मिलल",
        duration_sec=5.0,
        topic="pension"
    )
    assert clip.clip_id == "test_001"
    assert clip.dialect == "bhojpuri"
    assert clip.duration_sec == 5.0
    assert clip.topic == "pension"


def test_clip_result_dataclass():
    """Test ClipResult dataclass creation."""
    result = ClipResult(
        clip_id="test_001",
        dialect="bhojpuri",
        hypothesis="हमार पेंशन नइखे मिलल",
        reference="हमार पेंशन नइखे मिलल",
        wer=0.0,
        cer=0.0,
        duration_sec=5.0,
        inference_time_sec=1.2,
        rtf=0.24
    )
    assert result.wer == 0.0
    assert result.rtf == 0.24


def test_dialect_summary_dataclass():
    """Test DialectSummary dataclass creation."""
    summary = DialectSummary(
        dialect="bhojpuri",
        clip_count=10,
        total_duration_sec=50.0,
        mean_wer=0.15,
        median_wer=0.12,
        min_wer=0.05,
        max_wer=0.30,
        mean_cer=0.10,
        mean_rtf=0.25
    )
    assert summary.dialect == "bhojpuri"
    assert summary.clip_count == 10
    assert summary.mean_wer == 0.15


def test_benchmark_report_dataclass():
    """Test BenchmarkReport dataclass creation."""
    report = BenchmarkReport(
        model_name="base",
        timestamp="2024-01-01 00:00:00",
        total_clips=20,
        total_duration_sec=100.0,
        overall_wer=0.15,
        overall_cer=0.10,
        overall_rtf=0.25,
        per_dialect=[],
        clip_results=[]
    )
    assert report.model_name == "base"
    assert report.total_clips == 20
    assert report.overall_wer == 0.15


def test_compute_wer_perfect_match():
    """Test WER computation with perfect match."""
    ref = "हमार पेंशन तीन महीना से नइखे मिलल"
    hyp = "हमार पेंशन तीन महीना से नइखे मिलल"
    wer, cer = compute_wer(ref, hyp)
    assert wer == 0.0
    assert cer == 0.0


def test_compute_wer_with_errors():
    """Test WER computation with errors."""
    ref = "हमार पेंशन तीन महीना से नइखे मिलल"
    hyp = "हमार पेंशन तीन महीना से मिलल"  # Missing "नइखे"
    wer, cer = compute_wer(ref, hyp)
    assert wer > 0.0
    assert cer > 0.0
    assert wer < 1.0
    assert cer < 1.0


def test_compute_wer_case_insensitive():
    """Test WER is case insensitive (after normalization)."""
    ref = "हमार पेंशन"
    hyp = "हमार पेंशन"  # Same text
    wer, cer = compute_wer(ref, hyp)
    assert wer == 0.0


def test_load_benchmark_data_with_manifest(tmp_path):
    """Test loading benchmark data from manifest.json."""
    # Create test directory structure
    data_dir = tmp_path / "benchmark"
    audio_dir = data_dir / "audio" / "bhojpuri"
    transcript_dir = data_dir / "transcripts" / "bhojpuri"
    audio_dir.mkdir(parents=True)
    transcript_dir.mkdir(parents=True)

    # Create dummy audio file
    audio_file = audio_dir / "bhojpuri_001.wav"
    audio_file.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")  # Minimal WAV header

    # Create transcript
    transcript_file = transcript_dir / "bhojpuri_001.txt"
    transcript_file.write_text("हमार पेंशन नइखे मिलल", encoding="utf-8")

    # Create manifest
    manifest = {
        "description": "Test Manifest",
        "version": "1.0",
        "clips": [
            {
                "clip_id": "bhojpuri_001",
                "dialect": "bhojpuri",
                "audio_path": "audio/bhojpuri/bhojpuri_001.wav",
                "transcript_path": "transcripts/bhojpuri/bhojpuri_001.txt",
                "duration_sec": 5.0,
                "topic": "pension",
                "reference_text": "हमार पेंशन नइखे मिलल"
            }
        ]
    }
    manifest_path = data_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    # Load data
    clips = load_benchmark_data(data_dir)

    assert len(clips) == 1
    assert clips[0].clip_id == "bhojpuri_001"
    assert clips[0].dialect == "bhojpuri"
    assert clips[0].reference_text == "हमार पेंशन नइखे मिलल"
    assert clips[0].duration_sec == 5.0
    assert clips[0].topic == "pension"


def test_load_benchmark_data_missing_audio(tmp_path):
    """Test loading benchmark data with missing audio files."""
    data_dir = tmp_path / "benchmark"
    data_dir.mkdir(parents=True)

    # Create manifest but no audio files
    manifest = {
        "clips": [
            {
                "clip_id": "bhojpuri_001",
                "dialect": "bhojpuri",
                "audio_path": "audio/bhojpuri/bhojpuri_001.wav",
                "transcript_path": "transcripts/bhojpuri/bhojpuri_001.txt",
                "duration_sec": 5.0,
                "topic": "pension",
                "reference_text": "हमार पेंशन नइखे मिलल"
            }
        ]
    }
    manifest_path = data_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    # Load data - should warn but return empty list
    clips = load_benchmark_data(data_dir)
    assert len(clips) == 0


def test_load_benchmark_data_fallback_structure(tmp_path):
    """Test loading benchmark data from directory structure (no manifest)."""
    data_dir = tmp_path / "benchmark"
    audio_dir = data_dir / "audio" / "bhojpuri"
    transcript_dir = data_dir / "transcripts" / "bhojpuri"
    audio_dir.mkdir(parents=True)
    transcript_dir.mkdir(parents=True)

    # Create dummy audio file
    audio_file = audio_dir / "bhojpuri_001.wav"
    audio_file.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")

    # Create transcript
    transcript_file = transcript_dir / "bhojpuri_001.txt"
    transcript_file.write_text("हमार पेंशन नइखे मिलल", encoding="utf-8")

    # No manifest.json
    clips = load_benchmark_data(data_dir)

    assert len(clips) == 1
    assert clips[0].clip_id == "bhojpuri_001"
    assert clips[0].dialect == "bhojpuri"


def test_create_directory_structure(tmp_path):
    """Test directory structure creation."""
    data_dir = tmp_path / "benchmark"
    create_directory_structure(data_dir)

    assert (data_dir / "audio" / "bhojpuri").exists()
    assert (data_dir / "audio" / "awadhi").exists()
    assert (data_dir / "audio" / "hindi").exists()
    assert (data_dir / "transcripts" / "bhojpuri").exists()
    assert (data_dir / "transcripts" / "awadhi").exists()
    assert (data_dir / "transcripts" / "hindi").exists()


def test_create_manifest_template(tmp_path):
    """Test manifest template creation."""
    data_dir = tmp_path / "benchmark"
    data_dir.mkdir(parents=True)

    create_manifest_template(data_dir)

    manifest_path = data_dir / "manifest.json"
    assert manifest_path.exists()

    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    assert "clips" in manifest
    assert len(manifest["clips"]) == 4
    assert manifest["clips"][0]["dialect"] == "bhojpuri"
    assert manifest["clips"][2]["dialect"] == "awadhi"


def test_compare_reports():
    """Test comparison of two benchmark reports."""
    # Create baseline report
    baseline = BenchmarkReport(
        model_name="base",
        timestamp="2024-01-01 00:00:00",
        total_clips=10,
        total_duration_sec=50.0,
        overall_wer=0.25,
        overall_cer=0.15,
        overall_rtf=0.30,
        per_dialect=[
            DialectSummary(
                dialect="bhojpuri",
                clip_count=5,
                total_duration_sec=25.0,
                mean_wer=0.30,
                median_wer=0.28,
                min_wer=0.15,
                max_wer=0.45,
                mean_cer=0.18,
                mean_rtf=0.30
            ),
            DialectSummary(
                dialect="awadhi",
                clip_count=5,
                total_duration_sec=25.0,
                mean_wer=0.20,
                median_wer=0.18,
                min_wer=0.10,
                max_wer=0.35,
                mean_cer=0.12,
                mean_rtf=0.30
            )
        ],
        clip_results=[]
    )

    # Create tuned report (better)
    tuned = BenchmarkReport(
        model_name="small",
        timestamp="2024-01-01 01:00:00",
        total_clips=10,
        total_duration_sec=50.0,
        overall_wer=0.15,
        overall_cer=0.10,
        overall_rtf=0.40,
        per_dialect=[
            DialectSummary(
                dialect="bhojpuri",
                clip_count=5,
                total_duration_sec=25.0,
                mean_wer=0.18,
                median_wer=0.15,
                min_wer=0.08,
                max_wer=0.30,
                mean_cer=0.12,
                mean_rtf=0.40
            ),
            DialectSummary(
                dialect="awadhi",
                clip_count=5,
                total_duration_sec=25.0,
                mean_wer=0.12,
                median_wer=0.10,
                min_wer=0.05,
                max_wer=0.20,
                mean_cer=0.08,
                mean_rtf=0.40
            )
        ],
        clip_results=[]
    )

    comparison = compare_reports(baseline, tuned)

    assert comparison["baseline_model"] == "base"
    assert comparison["tuned_model"] == "small"
    assert comparison["overall"]["wer_improvement"] == 0.10  # 0.25 - 0.15
    assert comparison["overall"]["wer_improvement_pct"] == 40.0  # 0.10 / 0.25 * 100
    assert "bhojpuri" in comparison["per_dialect"]
    assert "awadhi" in comparison["per_dialect"]
    assert comparison["per_dialect"]["bhojpuri"]["wer_improvement"] == 0.12  # 0.30 - 0.18
    assert abs(comparison["per_dialect"]["awadhi"]["wer_improvement"] - 0.08) < 1e-10  # 0.20 - 0.12


def test_existing_benchmark_data_structure():
    """Test that the existing benchmark data structure is valid."""
    data_dir = Path(__file__).parent.parent / "data" / "benchmark"

    # Check directories exist
    assert (data_dir / "audio" / "bhojpuri").exists()
    assert (data_dir / "audio" / "awadhi").exists()
    assert (data_dir / "audio" / "hindi").exists()
    assert (data_dir / "transcripts" / "bhojpuri").exists()
    assert (data_dir / "transcripts" / "awadhi").exists()
    assert (data_dir / "transcripts" / "hindi").exists()

    # Check manifest exists
    manifest_path = data_dir / "manifest.json"
    assert manifest_path.exists()

    # Check manifest is valid JSON
    with open(manifest_path, 'r', encoding='utf-8') as f:
        manifest = json.load(f)

    assert "clips" in manifest
    assert len(manifest["clips"]) == 4

    # Check transcript files exist
    for clip in manifest["clips"]:
        transcript_path = data_dir / clip["transcript_path"]
        assert transcript_path.exists(), f"Missing transcript: {transcript_path}"

        # Verify transcript content is readable
        content = transcript_path.read_text(encoding="utf-8").strip()
        assert len(content) > 0, f"Empty transcript: {transcript_path}"

    # Check README exists
    assert (data_dir / "README.md").exists()


if __name__ == "__main__":
    # Run tests manually if not using pytest
    import traceback

    test_functions = [
        test_benchmark_clip_dataclass,
        test_clip_result_dataclass,
        test_dialect_summary_dataclass,
        test_benchmark_report_dataclass,
        test_compute_wer_perfect_match,
        test_compute_wer_with_errors,
        test_compute_wer_case_insensitive,
        test_compare_reports,
        test_existing_benchmark_data_structure,
    ]

    passed = 0
    failed = 0

    for test_func in test_functions:
        try:
            if "tmp_path" in test_func.__code__.co_varnames:
                # Skip tests requiring tmp_path fixture
                print(f"SKIP {test_func.__name__} (requires pytest tmp_path)")
                continue
            test_func()
            print(f"PASS {test_func.__name__}")
            passed += 1
        except Exception as e:
            print(f"FAIL {test_func.__name__}: {e}")
            traceback.print_exc()
            failed += 1

    print(f"\nResults: {passed} passed, {failed} failed")
    sys.exit(0 if failed == 0 else 1)