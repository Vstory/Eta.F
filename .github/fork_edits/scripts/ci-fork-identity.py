#!/usr/bin/env python3
"""CI 专用：把工作区改成 fork 身份，仓库源码一行都不落库。

上游 Mangi-11/Eta 与本仓库逐字一致 ⇒ 显示名、Gradle 产物名前缀、签名方案只在构建期改写
工作区。包名（io.github.mangi.eta）不动，签名用的固定钥由 CI 经项目已有的
ETA_RELEASE_* 环境变量传入，也不在这里改。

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
# 上游 v4.0.3 起 app_name 只留在默认 values（带 translatable="false"），zh-Hans / zh-Hant 里删掉了；
#   debug 变体另有自己的 app_name（"Eta Debug"），fork 只出 release 变体，不碰它。
STRINGS_DEFAULT = "app/src/main/res/values/strings.xml"

# AGP 默认只启用 v2 签名方案（实测 v3 为 false），而发布门禁要求 v2 + v3 并存 ⇒ 在 release
#   signingConfig 里显式打开。锚点取整个 create("release") 块：块内字段顺序变了就命中不到。
SIGNING_OLD = """            create("release") {
                storeFile = resolvedStoreFile
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
            }"""
SIGNING_NEW = """            create("release") {
                storeFile = resolvedStoreFile
                storePassword = releaseStorePassword
                keyAlias = releaseKeyAlias
                keyPassword = releaseKeyPassword
                enableV2Signing = true
                enableV3Signing = true
            }"""

# 关于页「源代码」条目之后追加 fork 仓库入口。锚点取整条 ArrowPreference：
#   上游改了 summary 文案或顺序就命中不到，宁可红也别静默少一条。
ABOUT_SCREEN = "app/src/main/kotlin/io/github/mangi/eta/ui/screens/settings/SettingsScreen.kt"
FORK_REPO_URL = "https://github.com/Vstory/Eta.F"
FORK_REPO_HINT = "github.com/Vstory/Eta.F"

ABOUT_OLD = """                ArrowPreference(
                    title = stringResource(R.string.ui_about_github_star_title),
                    summary = stringResource(R.string.ui_about_github_star_hint),
                    onClick = { openUrl("https://github.com/Mangi-11/Eta") },
                )"""
ABOUT_NEW = ABOUT_OLD + f"""
                ArrowPreference(
                    title = stringResource(R.string.ui_about_fork_repo_title),
                    summary = stringResource(R.string.ui_about_fork_repo_hint),
                    onClick = {{ openUrl("{FORK_REPO_URL}") }},
                )"""

# (strings 文件, 锚点=各语言 star 提示行, fork 条目标题)；summary 是仓库地址，三语同文
FORK_REPO_STRINGS = (
    (
        "app/src/main/res/values/strings.xml",
        '<string name="ui_about_github_star_hint">If Eta helps you, please star it on GitHub — it means a lot to us</string>',
        "Fork repository",
    ),
    (
        "app/src/main/res/values-b+zh+Hans/strings.xml",
        '<string name="ui_about_github_star_hint">如果 Eta 帮到了你，请在 GitHub 点个 Star，这对我们意义重大</string>',
        "查看 Fork 仓库",
    ),
    (
        "app/src/main/res/values-b+zh+Hant/strings.xml",
        '<string name="ui_about_github_star_hint">如果 Eta 幫到了你，請在 GitHub 點個 Star，這對我們意義重大</string>',
        "檢視 Fork 儲存庫",
    ),
)


def build_edits(label: str) -> list[tuple[str, str, str, int]]:
    """(相对路径, 期望原文, 改写后, 期望命中数)。"""
    edits = [
        # 桌面图标名，以及 manifest 里所有引用 app_name 的显示（application 与 MainActivity 的 android:label）
        (
            STRINGS_DEFAULT,
            '<string name="app_name" translatable="false">Eta</string>',
            f'<string name="app_name" translatable="false">{label}</string>',
            1,
        ),
        (GRADLE, SIGNING_OLD, SIGNING_NEW, 1),
        # Gradle 侧产物名（Eta.F-v<版本>+ci-<变体>.<短号>.apk）：留 `Eta` 会让人以为编的是上游包。
        #   发布用的产物名另由 workflow 拼，这里只管构建日志与 outputs 目录里露出的名字。
        (GRADLE, '"Eta-v$it.apk"', f'"{label}-v$it.apk"', 1),
        (ABOUT_SCREEN, ABOUT_OLD, ABOUT_NEW, 1),
    ]
    edits += [
        (
            rel,
            star_hint,
            star_hint
            + f'\n  <string name="ui_about_fork_repo_title">{title}</string>'
            + f'\n  <string name="ui_about_fork_repo_hint">{FORK_REPO_HINT}</string>',
            1,
        )
        for rel, star_hint, title in FORK_REPO_STRINGS
    ]
    return edits


# 改写完成后必须一处不剩的上游字面量 —— 锚点漂移会让脚本「成功」却没改到。
FORBIDDEN: dict[str, list[str]] = {
    STRINGS_DEFAULT: ['<string name="app_name" translatable="false">Eta</string>'],
    GRADLE: ['"Eta-v$it.apk"'],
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
