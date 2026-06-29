---
name: hf-download
description: >
  从 HuggingFace 下载数据集或模型的稳健方案。当用户提到从 HuggingFace、HF Hub、hf-mirror 下载数据/模型/数据集，
  或使用 huggingface-cli/hf download/hf_hub_download/snapshot_download 时，必须使用此 skill。
  覆盖国内网络环境下的镜像站配置、速率限制应对、断点续传、以及 CLI 与 Python API 的选型决策。
  即使用户只是随口说"下个数据集"，也要触发此 skill。
---

# HuggingFace 数据集下载

从 HuggingFace Hub 下载数据集（或模型）的稳健方案。核心策略：**优先用 Python API 逐文件下载，CLI 作为快速验证手段**。

## 前置检查

在开始下载前，必须先确认两件事：

```bash
# 1. 确认 hf 命令可用（旧版 huggingface-cli 已废弃）
hf --version

# 2. 确认当前使用的端点
hf env | grep ENDPOINT
```

如果 `HF_ENDPOINT` 不是 `https://hf-mirror.com`：
- **国内用户**：必须设置镜像站，否则 `huggingface.co` 无法访问
- **海外用户**：使用默认端点即可

## 网络环境判断

根据用户的地理位置选择策略：

| 环境 | HF_ENDPOINT | 特点 |
|------|------------|------|
| 中国大陆 | `https://hf-mirror.com` | 需要镜像，有限速（HTTP 429），API 调用可能不稳定 |
| 海外 | `https://huggingface.co`（默认） | 直接访问，无特殊限制 |

## 下载策略

### 策略 A：小数据集（<100 文件）— CLI 直接下载

```bash
export HF_ENDPOINT=https://hf-mirror.com  # 国内用户
hf download <repo_id> \
  --type dataset \
  --local-dir ./<local_dir> \
  --include "<pattern1/*>" \
  --include "<pattern2/*>" \
  --max-workers 1  # 国内镜像限速时降低并发
```

### 策略 B：大数据集（>100 文件）或 CLI 失败时 — Python 稳健下载

当 CLI 因 API 调用失败（常见于 `list_repo_tree` 超时）或文件数多时，使用捆绑的 `scripts/robust_download.py`。

这个脚本的核心优势：
1. **先用 Python API 获取完整文件列表**（绕过 CLI 的 repo tree 问题）
2. **逐文件下载 + 自动跳过已存在**（天然断点续传）
3. **5 次重试 + 指数退避**（应对 429 限速和网络抖动）
4. **限速自动避让**（检测 429 后加倍等待）
5. **文件间随机延迟**（避免连续请求触发限速）

使用方法：
```bash
# 1. 先获取文件列表并保存
export HF_ENDPOINT=https://hf-mirror.com
python -c "
import os; os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'
from huggingface_hub import list_repo_files
files = list_repo_files('<REPO_ID>', repo_type='dataset')
with open('_hf_files.txt', 'w') as f:
    for fn in files:
        if fn.startswith('<desired_prefix>/'):
            f.write(fn + '\n')
"

# 2. 运行稳健下载脚本（传入需要的目录前缀）
python <skill-path>/scripts/robust_download.py \
  --repo-id <REPO_ID> \
  --file-list ./_hf_files.txt \
  --local-dir ./<local_dir> \
  --delay 3.0

# 3. 如果中断了，直接重新运行 — 已下载的文件会自动跳过
python <skill-path>/scripts/robust_download.py \
  --repo-id <REPO_ID> \
  --file-list ./_hf_files.txt \
  --local-dir ./<local_dir>
```

### 策略 C：应急 — 直接 raw URL 下载

如果 mirror 的 API 端点完全不可用，可以直接用 HTTP GET 下载 raw 文件：

```python
import requests
# Mirror 的 raw URL 格式
url = f"https://hf-mirror.com/datasets/{repo_id}/resolve/main/{file_path}"
r = requests.get(url, timeout=60)
# 保存文件...
```

此策略绕过所有 API 调用（不经过 `list_repo_tree`、`resolve-cache` 等），只依赖 mirror 的文件托管能力。缺点是每个文件需要一个 HTTP 请求，且无内置重试。

## 常见错误速查

| 错误 | 原因 | 解决 |
|------|------|------|
| `huggingface-cli` is deprecated | 旧 CLI 已废弃 | 改用 `hf` 命令 |
| `SSL: UNEXPECTED_EOF_WHILE_READING` | 镜像站连接不稳定 | 降低 `--max-workers` 到 1，重试 |
| `Distant resource does not seem to be on huggingface.co` | API 调用绕过镜像直连官方 | 用策略 B（Python API + 环境变量设置端点） |
| `HTTP Error 429` | 触发镜像站限速 | 增加文件间延迟，降低并发 |
| `HTTP Error 504` | 镜像站上游超时 | 重试，等待后继续 |
| `ConnectTimeout` / `RemoteProtocolError` | 网络波动 | 重试 3-5 次，每次等更久 |
| `list_repo_tree` 超时 | 官方 API 不可达 | 用 `list_repo_files` + Python API（会走镜像） |

## 关键参数速查

### `hf download`
```
--type dataset|model       仓库类型
--local-dir ./dir          文件存放目录
--include "path/*"         筛选文件（可重复使用）
--exclude "*.bin"          排除文件
--max-workers 1            并发数（限速时设为 1）
```

### Python `snapshot_download`
```python
snapshot_download(
    repo_id="user/repo",
    repo_type="dataset",
    local_dir="./output",
    allow_patterns=["data/*.csv", "labels/*.json"],
    max_workers=2,
)
```

### Python `hf_hub_download`（单文件）
```python
hf_hub_download(
    repo_id="user/repo",
    repo_type="dataset",
    filename="data/file.csv",
    local_dir="./output",
)
```

## 下载完成后

```bash
# 验证文件数
find ./<local_dir> -type f | wc -l

# 清理临时文件
rm -f _hf_files.txt
```
