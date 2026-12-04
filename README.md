# 智能班级点名器（ClassRollCall）

一款纯绿色、免安装、免注册表的 Windows 课堂点名工具。解压即用，所有数据都留在程序目录，
**不写注册表、不写 AppData、不碰系统设置**，适合还原卡机房、无网教室和 U 盘随身携带。

![主界面](docs/screenshots/main.png)

## 功能

- **多班级隔离**：空车出厂，想建几个班就建几个，数据互不影响；文件加密存储，
  同学拿到 U 盘也打不开。
- **四种导入方式**：`.txt`（UTF-8/GBK 都认）、`.csv`、`.xlsx`、直接粘贴。
  自动清洗序号、"以下是 60 个人名："这类说明文字、括号备注和多余空白，
  并提供**导入预览弹窗**（支持勾选删减、双击改名、手动补录）。
- **双核抽选**：随机（可放回/不放回）与加权轮盘赌（普通 / 好学生 / 顽皮分层系数，
  可对个人微调），支持一次连抽 N 人与冷却防连抽。
- **语音播报**：离线调用 Windows 系统语音，单抽直读、连抽连读，按班级记忆开关，
  取消勾选立即打断。
- **有效池实时显示**：`全员 − 今日请假 − 免抽 − 已抽`，池子空了给一句人话提示，
  而不是弹错误框。
- **进度看得见**：主界面常驻"已抽 X / 共 Y"，可重置本轮、按唯一学号放回单人（重名不撞车）；
  每抽一次立刻落盘，断电也不会丢进度。
- **副屏**：`F5` 把结果推送到第二块屏/投影，主屏操作、副屏全屏展示，
  副屏下同样支持空格抽取、`Esc` / `F5` 退出。
- **百宝箱**：全局释放内存、NTP 校准并写入系统时间、导出统计、打开日志目录，
  都收在独立面板里；日常点名永远不需要管理员权限。
- **适配老机器**：启动时按显卡 / 内存 / Aero 自动降级到轻量渲染，待机 0% CPU。

![连抽](docs/screenshots/multi.png)

![名单与权重](docs/screenshots/roster.png)

![抽选规则](docs/screenshots/rules.png)

![百宝箱](docs/screenshots/toolbox.png)

## 快速开始

1. 从 [Releases](../../releases) 或 Actions 的 Artifact 下载压缩包并解压到任意目录
   （U 盘、桌面都行，**不要放在 C 盘还原卡会还原的位置**）；
2. 双击 `ClassRollCall.exe`；
3. 首次启动会在同目录创建 `ClassData\`，名单、进度、日志全在里面；
4. 点「导入名单」→「从剪贴板导入」，把名单粘进去即可开始点名；
5. 空格键 = 开始抽取，`F2` = 名单与设置，`F5` = 副屏。

## 数据与隐私

| 文件 | 内容 |
| --- | --- |
| `ClassData\classes\*.dat` | 班级名单（加密） |
| `ClassData\progress\*.dat` | 每日抽取进度（加密） |
| `ClassData\logs\classrollcall-YYYYMMDD.log` | 按天日志，ISO-8601 UTC 时间戳 |
| `ClassData\exports\*.csv` | 手动导出的统计（UTF-8 BOM，Excel 双击不乱码） |

日志与导出的统计 CSV 均**不含分组设置与权重**（CSV 已做防 Excel 公式注入转义），
可以放心给同事看。搬迁时整个文件夹拷走即可；自定义数据目录放到 U 盘后，
换电脑导致盘符变化时也会按卷序列号自动重定位。防君子不防小人！

## 技术约束

- 语法严格向下兼容 **Python 3.8.10**，统一 `typing`，禁用 3.9+ 新语法；
- GUI 只用 **PyQt5 5.15.11 + PyQt5-Qt5 5.15.2**，禁用 PyQt6 / PySide6 / pandas / wmi / QtWebEngine；
- `.xlsx` 只用 `openpyxl`；
- 可写路径一律锚定 EXE 所在目录，禁止写注册表、AppData、硬编码盘符；
- Win32 调用只能出现在 `app/win32/`，引擎层不得 import Qt；
- 幽灵保护名单只以加盐 SHA-256 存在，代码与数据文件中不出现明文姓名。

## 本地开发

```powershell
# PyQt5 等依赖解包到工作区内的 .pkgs，不装系统环境
python tools/dev_fetch_deps.py
$env:PYTHONPATH = ".pkgs"
python main.py                     # 运行
python main.py --selftest          # 12 项自检
python tools\check_38.py           # Python 3.8 语法门禁
python tools\dev_check_data.py     # 加密 / 存储 / 配置校验
python tools\dev_check_stage2.py   # 导入与抽选引擎
python tools\dev_check_stage4.py   # 抽取流水 / 冷却 / 统计导出
python tools\dev_check_stage5.py   # 显卡内存判定 / 日志 / NTP
python tools\dev_check_stage6.py   # 百宝箱提权协议
```

## 打包

推送到 `main` 或打 `v*` 标签即触发 `.github/workflows/build.yml`：
在 `windows-latest` 上用 **Python 3.8.10 (x86)** 构建 `--onedir` 产物，
自动跑一次产物自检，然后上传 Artifact。

本地快速验证打包（用当前 Python，非 32 位目标）：

```powershell
python tools/dev_fetch_build.py
$env:PYTHONPATH = ".pkgs"
python -m PyInstaller build.spec --noconfirm
dist\ClassRollCall\ClassRollCall.exe --selftest --selftest-report report.json
```

## 文档

- [使用教程（面向老师）](docs/使用教程.md)
- [开发计划与验收标准](docs/开发计划.md)

# 许可证
采用MIT协议
