# 智能班级点名器（ClassRollCall）

一款纯绿色、免安装、免注册表的 Windows 课堂点名工具。解压即用，数据全部留在程序目录，
不写 AppData、不写注册表，适合还原卡 / 机房环境与 U 盘随身携带。

## 当前状态

**v0.0.1（阶段 0）**：进程骨架、路径权威、单实例、云端打包链路已就绪。
名单导入、抽选引擎、后台面板、百宝箱按 [docs/开发计划.md](docs/开发计划.md) 分阶段接入。

## 快速开始

1. 从 Actions 的 Artifact 下载 `ClassRollCall-3.8.10-x86` 并解压；
2. 双击 `ClassRollCall.exe`；
3. 首次启动会在同目录自动创建 `ClassData\`。

## 技术约束（改代码前必须遵守）

- 语法严格向下兼容 **Python 3.8.10**，统一使用 `typing`，禁用 3.9+ 新语法；
- GUI 只用 **PyQt5 5.15.11 + PyQt5-Qt5 5.15.2**，禁用 PyQt6 / PySide6 / pandas / wmi / QtWebEngine；
- `.xlsx` 只用 `openpyxl` 读取；
- 可写路径一律锚定 EXE 所在目录，**禁止**写注册表、AppData、硬编码盘符；
- Win32 调用只能出现在 `app/win32/`，引擎层不得 import Qt。

## 文档

- [使用教程](docs/使用教程.md)
- [开发计划与验收标准](docs/开发计划.md)

## 打包

推送到 `main` 分支或打 `v*` 标签即触发 `.github/workflows/build.yml`，
在 Windows runner 上用 Python 3.8.10 (x86) 构建 `--onedir` 产物。
