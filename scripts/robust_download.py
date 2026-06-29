#!/usr/bin/env python3
"""稳健的 HuggingFace 文件下载脚本.

逐文件下载，支持断点续传、自动重试、限速避让。
每次运行自动跳过已存在的文件。

用法:
    python robust_download.py \
        --repo-id AiEDA/iDATA \
        --file-list ./_hf_files.txt \
        --local-dir ./output \
        --delay 3.0

参数:
    --repo-id     HuggingFace 仓库 ID（如 "user/repo-name"）
    --file-list   文件列表（每行一个文件路径，由 list_repo_files 生成）
    --local-dir   本地目标目录
    --delay       文件间延迟秒数（默认 2.5，国内镜像建议 3.0+）
    --max-retries 每个文件最大重试次数（默认 5）
    --endpoint    HuggingFace 端点（默认使用 HF_ENDPOINT 环境变量，如未设置则用 huggingface.co）
"""

import argparse
import os
import time
import random
from pathlib import Path
from collections import Counter

# 在 import huggingface_hub 之前设置端点
_CHINA_ENDPOINT = "https://hf-mirror.com"
_DEFAULT_ENDPOINT = "https://huggingface.co"


def main() -> None:
    args = parse_args()

    # 配置端点 —— 必须在 import huggingface_hub 之前
    endpoint = args.endpoint or os.environ.get("HF_ENDPOINT", _DEFAULT_ENDPOINT)
    os.environ["HF_ENDPOINT"] = endpoint

    from huggingface_hub import hf_hub_download  # noqa: E402

    # 读取文件列表
    file_list_path = Path(args.file_list)
    if not file_list_path.exists():
        print(f"[ERROR] 文件列表不存在: {file_list_path}")
        print("请先用以下方式获取文件列表:")
        print(f"  export HF_ENDPOINT={_CHINA_ENDPOINT}")
        print("  python -c \"")
        print("    import os; os.environ['HF_ENDPOINT'] = '...'")
        print("    from huggingface_hub import list_repo_files")
        print(f"    files = list_repo_files('{args.repo_id}', repo_type='{args.repo_type}')")
        print("    with open('_hf_files.txt', 'w') as f:")
        print("        for fn in files:")
        print("            if fn.startswith('<prefix>/'):")
        print("                f.write(fn + '\\\\n')")
        print('  "')
        raise SystemExit(1)

    with open(file_list_path) as fh:
        files = [line.strip() for line in fh if line.strip()]

    # 筛选目录前缀
    if args.include:
        files = [f for f in files if any(f.startswith(p) for p in args.include)]

    total = len(files)
    print(f"仓库:       {args.repo_id}")
    print(f"端点:       {endpoint}")
    print(f"文件总数:   {total}")
    print(f"本地目录:   {Path(args.local_dir).resolve()}")
    print(f"文件间延迟: {args.delay}s")
    print()

    if total == 0:
        print("没有文件需要下载（文件列表为空或筛选条件不匹配）。")
        return

    # 缺失文件优先
    local_dir = Path(args.local_dir)
    missing = [f for f in files if not (local_dir / f).exists()]
    existing = [f for f in files if (local_dir / f).exists()]
    ordered = missing + existing

    ok = 0
    fail_count = 0
    skip = 0
    rate_limit_hits = 0

    print(f"已存在: {len(existing)}")
    print(f"需下载: {len(missing)}")
    print()

    for i, filename in enumerate(ordered):
        local_path = local_dir / filename

        if local_path.exists():
            skip += 1
            if skip % 500 == 0:
                done = skip + ok
                pct = done / total * 100
                print(f"  [{i+1}/{total}] 跳过 {skip}  |  已下载 {ok}  |  失败 {fail_count}  |  {pct:.0f}%")
            continue

        # 下载（带重试）
        downloaded = False
        last_err = ""
        for retry in range(args.max_retries):
            try:
                hf_hub_download(
                    repo_id=args.repo_id,
                    repo_type=args.repo_type,
                    filename=filename,
                    local_dir=args.local_dir,
                )
                ok += 1
                downloaded = True
                rate_limit_hits = max(0, rate_limit_hits - 1)
                break
            except Exception as e:
                last_err = str(e)
                wait = args.delay * (retry + 1)
                if "429" in last_err:
                    rate_limit_hits += 1
                    wait = args.delay * (retry + 1) * 3 * rate_limit_hits
                    if retry == 0:
                        short_name = filename.split("/")[-1][:50]
                        print(f"  [限速 429] {short_name} — 等待 {wait:.0f}s")
                elif any(x in last_err for x in
                         ["504", "502", "ConnectTimeout", "SSL", "ConnectError", "RemoteProtocolError"]):
                    wait = args.delay * (retry + 1) * 2
                time.sleep(wait)

        if not downloaded:
            fail_count += 1
            if fail_count <= 15:
                short_name = filename.split("/")[-1][:60]
                print(f"  [FAIL] {short_name}: {last_err[:100]}")

        # 进度报告
        if ok > 0 and ok % 50 == 0:
            done = skip + ok
            pct = done / total * 100
            print(f"  [{i+1}/{total}] 跳过 {skip}  |  已下载 {ok}  |  失败 {fail_count}  |  {pct:.0f}%")

        # 文件间延迟
        extra = random.uniform(1.0, 3.0) if rate_limit_hits > 0 else random.uniform(0, args.delay * 0.4)
        time.sleep(args.delay + extra)

    # 总结
    print()
    print("=" * 50)
    print(f"  本轮完成")
    print(f"  跳过(已存在): {skip}")
    print(f"  新下载:       {ok}")
    print(f"  失败:         {fail_count}")
    print(f"  总计:         {skip + ok} / {total}")
    print("=" * 50)

    # 缺失报告
    remaining = sum(1 for f in files if not (local_dir / f).exists())
    if remaining > 0:
        print(f"\n还剩 {remaining} 个文件未下载。再次运行本脚本可继续。")
        fail_dirs: Counter[str] = Counter()
        for f in files:
            if not (local_dir / f).exists():
                d = "/".join(f.split("/")[:3])
                fail_dirs[d] += 1
        print("\n缺失文件分布:")
        for d, c in fail_dirs.most_common(15):
            print(f"  {d}: {c} 个")
        raise SystemExit(1)
    else:
        print("\n全部下载完成!")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="稳健的 HuggingFace 文件下载脚本",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=f"""
示例:
  # 下载整个数据集
  python robust_download.py --repo-id user/dataset --file-list files.txt --local-dir ./data

  # 只下载特定子目录
  python robust_download.py --repo-id user/dataset --file-list files.txt \\
      --local-dir ./data --include "data/csv/" "data/json/"

  # 国内镜像，加大延迟
  python robust_download.py --repo-id user/dataset --file-list files.txt \\
      --local-dir ./data --endpoint {_CHINA_ENDPOINT} --delay 5.0
        """,
    )
    parser.add_argument("--repo-id", required=True, help="HuggingFace 仓库 ID（如 user/repo-name）")
    parser.add_argument("--repo-type", default="dataset", choices=["dataset", "model", "space"])
    parser.add_argument("--file-list", required=True, help="文件列表路径（每行一个文件路径）")
    parser.add_argument("--local-dir", required=True, help="本地目标目录")
    parser.add_argument("--include", nargs="*", help="只下载匹配给定前缀的文件")
    parser.add_argument("--delay", type=float, default=2.5, help="文件间基础延迟（秒），默认 2.5")
    parser.add_argument("--max-retries", type=int, default=5, help="每个文件最大重试次数，默认 5")
    parser.add_argument(
        "--endpoint",
        help=f"HuggingFace 端点。国内用户建议 {_CHINA_ENDPOINT}",
    )
    return parser.parse_args()


if __name__ == "__main__":
    main()
