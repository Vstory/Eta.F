#!/usr/bin/env python3
"""CI 专用：把工作区改成 fork 身份，仓库源码一行都不落库。

上游 Mangi-11/Eta 与本仓库逐字一致 ⇒ 显示名、Gradle 产物名前缀、debug 变体的版本名 /
签名配置只在构建期改写工作区。包名（io.github.mangi.eta）不动，签名用的固定钥由 CI 经
项目已有的 ETA_RELEASE_* 环境变量传入，也不在这里改。

    python3 .github/fork_edits/scripts/ci-fork-identity.py
    python3 .github/fork_edits/scripts/ci-fork-identity.py --dry-run
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]

LABEL = "Eta.F"

GRADLE = "app/build.gradle.kts"
STRINGS = (
    "app/src/main/res/values/strings.xml",
    "app/src/main/res/values-b+zh+Hans/strings.xml",
    "app/src/main/res/values-b+zh+Hant/strings.xml",
)

# debug 变体的两处改写合并成一处锚点：
#   ① 上游 versionNameSuffix 自带 "-debug"，CI 再拼 +ci-debug.<短号> 就成了「两个 debug」
#      （4.0.2-debug+ci-debug.xxxxxxxx）⇒ 后缀只留 CI 的构建元数据段，变体由 +ci-debug 表明，
#      两个变体的 versionName 同构（门禁能用同一条断言）。
#   ② 上游 debug 用 AGP 默认 debug 密钥，与 release 的固定钥不同 ⇒ 两个变体不能互相覆盖安装。
#      签名配置指向 release（本地没配 release 密钥时 findByName 返回 null，等同原样）。
DEBUG_OLD = """            // 版本名带构建类型标记，设置页与 APK 文件名据此区分 Debug 包
            versionNameSuffix = "-debug" + buildMetadataSuffix
            isMinifyEnabled = false"""
DEBUG_NEW = """            versionNameSuffix = buildMetadataSuffix
            signingConfig = signingConfigs.findByName("release")
            isMinifyEnabled = false"""


def build_edits(label: str) -> list[tuple[str, str, str, int]]:
    """(相对路径, 期望原文, 改写后, 期望命中数)。"""
    edits = [
        # 桌面图标名，以及 manifest 里所有引用 app_name 的显示（application 与 MainActivity 的 android:label）
        (
            rel,
            '<string name="app_name">Eta</string>',
            f'<string name="app_name">{label}</string>',
            1,
        )
        for rel in STRINGS
    ]
    edits += [
        (GRADLE, DEBUG_OLD, DEBUG_NEW, 1),
        # Gradle 侧产物名（Eta.F-v<版本>+ci-<变体>.<短号>.apk）：留 `Eta` 会让人以为编的是上游包。
        #   发布用的产物名另由 workflow 拼，这里只管构建日志与 outputs 目录里露出的名字。
        (GRADLE, '"Eta-v$it.apk"', f'"{label}-v$it.apk"', 1),
    ]
    return edits


# 改写完成后必须一处不剩的上游字面量 —— 锚点漂移会让脚本「成功」却没改到。
FORBIDDEN: dict[str, list[str]] = {
    **{rel: ['<string name="app_name">Eta</string>'] for rel in STRINGS},
    GRADLE: ['versionNameSuffix = "-debug" + buildMetadataSuffix', '"Eta-v$it.apk"'],
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    # label 进 APK 文件名与下载 URL（workflow 的产物名）⇒ 非法字符在这里拦下
    if not re.fullmatch(r"[A-Za-z0-9._-]+", LABEL):
        print(
            f"::error::label 只允许 A-Za-z0-9._-（它进 APK 文件名与下载 URL）：{LABEL!r}",
            file=sys.stderr,
        )
        return 1

    edits = build_edits(LABEL)
    misses: list[str] = []
    for rel, old, new, count in edits:
        path = REPO_ROOT / rel
        if not path.is_file():
            misses.append(f"{rel}: 文件不存在")
            continue
        text = path.read_text(encoding="utf-8")
        hits = text.count(old)
        if hits != count:
            misses.append(f"{rel}: 锚点命中 {hits} 处，期望 {count} 处 → {old.splitlines()[0].strip()}")
            continue
        if not args.dry_run:
            path.write_text(text.replace(old, new, count), encoding="utf-8")

    if misses:
        print("::error::fork 身份注入锚点不匹配：", *misses, sep="\n  ", file=sys.stderr)
        return 1

    if args.dry_run:
        print(f"dry-run：{len(edits)} 个锚点全部命中（未改写）")
        return 0

    leftovers = [
        f"{rel}: {needle}"
        for rel, needles in FORBIDDEN.items()
        for needle in needles
        if needle in (REPO_ROOT / rel).read_text(encoding="utf-8")
    ]
    if leftovers:
        print("::error::注入后仍有上游字面量残留：", *leftovers, sep="\n  ", file=sys.stderr)
        return 1

    print(f"已改写为 fork 身份：{LABEL}（{len(edits)} 处，仅工作区，不入库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
