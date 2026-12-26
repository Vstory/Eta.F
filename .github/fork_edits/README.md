# fork_edits —— 构建期注入的 fork 显示身份与签名方案

上游 `Mangi-11/Eta` 与 main 逐字一致，fork 定制只在构建期改写 CI 工作区：
`.github/workflows/build-ci-release.yml` 在 Gradle 之前调用本目录脚本，源码一行都不落库。

```bash
python3 .github/fork_edits/scripts/ci-fork-identity.py            # 改写工作区
python3 .github/fork_edits/scripts/ci-fork-identity.py --dry-run  # 只验锚点，不改文件
```

## 注入内容（显示名 `Eta.F`）

| 文件 | 改动 |
| --- | --- |
| `app/src/main/res/values/strings.xml` | `app_name` → `Eta.F`（桌面图标名、manifest 里 application 与 MainActivity 的 `android:label`；上游 v4.0.3 起 `app_name` 只留在默认 values 且带 `translatable="false"`，zh-Hans / zh-Hant 已无此串，debug 变体另有 `Eta Debug` 亦不动） |
| `app/build.gradle.kts` | release 的 `signingConfig` 加 `enableV2Signing` / `enableV3Signing`（AGP 默认只出 v2，发布门禁要求 v2+v3） |
| `app/build.gradle.kts` | `outputFileName` 的 `Eta-v$it.apk` → `Eta.F-v$it.apk`（Gradle 产物名，发布用的产物名另由 workflow 拼） |
| `app/src/main/kotlin/io/github/mangi/eta/ui/screens/settings/SettingsScreen.kt` | 关于页「源代码」条目之后追加「查看 Fork 仓库」条目，点击打开 `https://github.com/Vstory/Eta.F` |
| `app/src/main/res/values{,-b+zh+Hans,-b+zh+Hant}/strings.xml` | 追加 `ui_about_fork_repo_title` / `ui_about_fork_repo_hint`（fork 仓库条目的标题与地址，三语标题各自本地化、提示同文） |

## 刻意不动

- 包名 `io.github.mangi.eta`（applicationId 与 namespace 都保持上游原值）。
- 签名密钥：项目已有的 `ETA_RELEASE_STORE_FILE / ETA_RELEASE_STORE_PASSWORD / ETA_RELEASE_KEY_ALIAS /
  ETA_RELEASE_KEY_PASSWORD` 四个环境变量由 workflow 现填（固定钥见 `tokens/Signing/`），不改源码。
- 版本号本身：上游 v4.0.3 起 `versionName` / `versionCode` 来自根目录 `version.properties`，
  workflow 从该文件读（`VERSION_FILE`），fork 不注入；`versionName` 的 CI 段走项目已有的
  `-Peta.buildMetadata` 入口（`<版本>+ci-release.<短号>`），源码不注入。
- debug 变体：发布流水线只构建 release —— 上游 v4.0.3 新增的 `applicationIdSuffix = ".debug"`、
  `app_name`（`Eta Debug`）与 debug 复用 release 签名都不碰。
- 关于页、User-Agent 等其它显示上游 `Eta` 的地方。

## 锚点漂移

每条改动都带命中数断言，注入后还要扫一遍 `FORBIDDEN` 里必须消失的上游字面量；
任一条不符就 `::error::` 失败 —— 不会出现「改成功但没改到」的静默构建。
上游改了这些文件后，先跑 `--dry-run`，按新源码调整锚点。
