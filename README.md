# hf-download — Claude Code Skill for HuggingFace Downloads

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Claude Code](https://img.shields.io/badge/Claude%20Code-Skill-blue)](https://claude.ai/code)

A [Claude Code](https://claude.ai/code) skill that gives Claude robust strategies for downloading datasets and models from HuggingFace Hub — handling network mirror configuration, rate limiting, resume-from-failure, and CLI vs. Python API tradeoffs automatically.

> 🇨🇳 专为国内用户优化的 HuggingFace 下载方案，也适用于海外环境。Claude 会在你提到"下载数据集"时自动激活此技能。

## Quick Start

### Installation

```bash
# Clone to your Claude Code skills directory
git clone https://github.com/<your-username>/hf-download.git ~/.claude/skills/hf-download
```

Or install via `.skill` file (see [Releases](https://github.com/<your-username>/hf-download/releases)).

### Usage

Just talk to Claude naturally — the skill triggers on phrases like:

- "帮我从 HuggingFace 下载这个数据集"
- "Download the xxx repo from HF"
- "下个 apb4_i2c 的数据"
- "hf download AiEDA/iDATA"

**No need to remember CLI flags or worry about network issues.** Claude will:

1. Detect your network environment (China mainland vs. overseas)
2. Recommend the best download strategy
3. Use the bundled `robust_download.py` script for large/resumable downloads
4. Handle rate limiting, connection errors, and mirror fallback automatically

### Manual Script Usage

The bundled script can also be used standalone:

```bash
# 1. Get file list
export HF_ENDPOINT=https://hf-mirror.com
python -c "
from huggingface_hub import list_repo_files
files = list_repo_files('AiEDA/iDATA', repo_type='dataset')
with open('_hf_files.txt', 'w') as f:
    for fn in files:
        if fn.startswith('apb4_i2c/'):
            f.write(fn + '\n')
"

# 2. Download
python ~/.claude/skills/hf-download/scripts/robust_download.py \
  --repo-id AiEDA/iDATA \
  --file-list ./_hf_files.txt \
  --local-dir ./output \
  --delay 3.0
```

## What Problem This Solves

| Problem | Without This Skill | With This Skill |
|---------|-------------------|-----------------|
| `huggingface-cli` deprecated | Trial-and-error to discover `hf` | Automatically uses `hf` |
| China network (HF blocked) | Confusing SSL/connect errors | Auto-configures `hf-mirror.com` |
| Rate limiting (HTTP 429) | Repeated failures, no progress | Adaptive delays + resume |
| Large datasets (1000+ files) | CLI hangs, partial downloads | Robust per-file script with skip-existing |
| Interrupted downloads | Start over from scratch | Resume from where you left off |
| `list_repo_tree` API failure | Confusing error messages | Falls back to Python API |

## Skill Structure

```
hf-download/
├── SKILL.md                      # Skill instructions (loaded by Claude)
└── scripts/
    └── robust_download.py        # Production-grade download script
```

### SKILL.md

The instruction file loaded into Claude's context when the skill triggers. Contains:

- **Environment detection**: China mainland vs. overseas → mirror vs. official endpoint
- **Strategy A**: CLI `hf download` for small datasets (<100 files)
- **Strategy B**: Bundled Python script for large datasets or when CLI fails
- **Strategy C**: Raw HTTP fallback when API endpoints are unreachable
- **Error reference table**: 7 common errors with causes and fixes
- **Parameter cheatsheet**: `hf download` / `snapshot_download` / `hf_hub_download`

### robust_download.py

Production-grade download script with:

- **Resume support**: Skips already-downloaded files — re-run freely
- **5-retry with exponential backoff**: Handles 429/502/504/SSL/connection errors
- **Rate-limit adaptation**: Detects 429 responses and doubles wait times
- **Missing-first ordering**: Prioritizes failed files on re-run
- **Per-directory completion report**: Shows exactly what remains

## Supported Environments

| Environment | HF_ENDPOINT | Notes |
|-------------|------------|-------|
| 🇨🇳 China mainland | `https://hf-mirror.com` | Mirror required; rate-limited; API may be unstable |
| 🌍 Overseas | `https://huggingface.co` (default) | No special configuration needed |

## Common Errors (Solved)

| Error | Cause | Solution (automated by skill) |
|-------|-------|-------------------------------|
| `huggingface-cli` is deprecated | Old CLI EOL | Use `hf` command |
| `SSL: UNEXPECTED_EOF_WHILE_READING` | Mirror connection unstable | Reduce `--max-workers` to 1, retry |
| `Distant resource does not seem to be on huggingface.co` | API bypasses mirror | Strategy B: Python API with env var |
| `HTTP Error 429` | Rate limited by mirror | Increase delay, reduce concurrency |
| `HTTP Error 504` | Mirror upstream timeout | Retry with backoff |
| `ConnectTimeout` | Network fluctuation | Retry 3-5x with increasing waits |
| `list_repo_tree` timeout | Official API unreachable | Use `list_repo_files` via Python API |

## Real-World Test

This skill was battle-tested downloading the [AiEDA/iDATA](https://huggingface.co/datasets/AiEDA/iDATA) dataset:

- **3,388 files** from 5 subdirectories
- **China mainland** network via `hf-mirror.com`
- **Multiple interruptions** due to rate limiting
- **Resumed ~10 times** — each run skipped existing files and continued
- **Final result**: All 3,388 files downloaded successfully

## License

MIT — see [LICENSE](./LICENSE) for details.

## Contributing

Issues and PRs welcome! If you encounter a HuggingFace download scenario this skill doesn't handle, please open an issue with the error message and your environment details.

---

*Built with [Claude Code](https://claude.ai/code) — the AI-powered CLI for software engineering.*
