# Bol UP Dialect Benchmark Data

This directory contains benchmark data for evaluating ASR performance on Bhojpuri and Awadhi dialects.

## Directory Structure

```
data/benchmark/
├── manifest.json          # Clip metadata and paths
├── audio/
│   ├── bhojpuri/
│   │   ├── bhojpuri_001.wav
│   │   ├── bhojpuri_002.wav
│   │   └── ...
│   ├── awadhi/
│   │   ├── awadhi_001.wav
│   │   └── ...
│   └── hindi/
└── transcripts/
    ├── bhojpuri/
    │   ├── bhojpuri_001.txt
    │   └── ...
    ├── awadhi/
    │   └── ...
    └── hindi/
```

## Requirements (per PRD Section 10)

- **50+ clips** total (4-10 seconds each)
- **At least 2 dialects**: Bhojpuri and Awadhi
- **Topics**: Pension status, grievance filing, scheme info
- **Native speaker transcripts**: Exact reference text written by native speakers
- **Consent**: All recordings from consenting friends/family

## Usage

```bash
# Initialize structure (already done)
python bench_wer.py --init --data-dir ./data/benchmark

# Create manifest template (already done)
python bench_wer.py --create-manifest --data-dir ./data/benchmark

# Add your .wav files to audio/<dialect>/
# Add/edit transcripts in transcripts/<dialect>/
# Update manifest.json with clip metadata

# Run benchmark
python bench_wer.py --data-dir ./data/benchmark --model base --output ./reports/wer/baseline.json

# Compare models
python bench_wer.py --data-dir ./data/benchmark --model base --compare-model small --output ./reports/wer/comparison.json
```

## Clip Naming Convention

- `bhojpuri_001.wav`, `bhojpuri_002.wav`, ...
- `awadhi_001.wav`, `awadhi_002.wav`, ...
- `hindi_001.wav`, ...

## Transcript Format

Plain text files with the exact reference transcription (native speaker verified).

Example (`transcripts/bhojpuri/bhojpuri_001.txt`):
```
हमार पेंशन तीन महीना से नइखे मिलल
```

## Manifest Format

The `manifest.json` contains metadata for each clip:

```json
{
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
    }
  ]
}
```

## Collecting Data

1. Recruit native speakers of Bhojpuri and Awadhi
2. Record 4-10 second clips about:
   - Pension status queries
   - Grievance/complaint filing
   - Scheme information requests
3. Get written consent for AI processing
4. Have native speaker write exact transcript
5. Place files in appropriate directories
6. Update manifest.json

## Target Metrics (PRD Section 11)

- **WER improvement vs baseline**: Positive, reported with clip count
- **Intent accuracy (30 test utterances)**: 85% or better
- **Median turn latency**: Under 3 seconds
