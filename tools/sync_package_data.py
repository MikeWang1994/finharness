"""把仓库根的校准样例与题库同步进包内，让 pip 装出来的 wheel 也能 `selftest-judge`。

为什么要这一步：`calibration/calibration.yaml` 与 `datasets/questions.yaml` 在仓库根，
而 wheel 里只有 `site-packages/finharness/`。不复制的话，装完跑 `finharness selftest-judge`
会找不到校准样例——功能本身没坏，但用户看到的是一个报错。

单一事实来源仍是仓库根的那两份文件；包内是它们的副本，`--check` 用来在 CI 里防止副本漂移。

    python tools/sync_package_data.py            # 写入副本
    python tools/sync_package_data.py --check    # 只比对，不一致退出码 1
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PKG_DATA = REPO / "finharness" / "data"

FILES = [
    (REPO / "calibration" / "calibration.yaml", PKG_DATA / "calibration.yaml"),
    (REPO / "datasets" / "questions.yaml", PKG_DATA / "questions.yaml"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description="sync calibration + questions into the package")
    ap.add_argument("--check", action="store_true", help="只比对不写入；不一致时退出码 1")
    args = ap.parse_args()

    problems = []
    for src, dst in FILES:
        if not src.exists():
            problems.append("源文件缺失：{0}".format(src))
            continue
        if args.check:
            if not dst.exists():
                problems.append("包内缺副本：{0}".format(dst))
            elif dst.read_bytes() != src.read_bytes():
                problems.append("副本已过期：{0}".format(dst))
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dst)
            print("已同步 {0} -> {1}".format(src.name, dst))

    if args.check:
        if problems:
            print("包内数据需要重新同步：")
            for p in problems:
                print("  " + p)
            print("跑 python tools/sync_package_data.py 后重试。")
            return 1
        print("包内数据与仓库根一致")
        return 0

    if problems:
        for p in problems:
            print(p)
        return 1
    print("下一步：python -m build")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
