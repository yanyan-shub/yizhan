# 译站 Yizhan

跨语言编译运行工作台 + AI 助手 + 翻译器。Windows 桌面软件，PySide6 重构版（LGPL，MIT 兼容）。

![截图](screenshot.png)

## v0.3.0 更新内容

一个 exe，启动时选模式（编程 / 翻译 / 创作），当前版本聚焦编程模式。

### 新增

- **模式选择**：编程模式 / 翻译模式 / 创作模式，首启选择，可记住
- **报错翻译层**：63 类常见报错 → 中文原因（Python 30 / C/C++ 12 / Java 8 / Node 5 / Go 2 / Rust 3 / 通用 3）
- **项目级版本绑定**：`.yizhan/env.json` 声明版本，支持 `3.12` / `~3.11` / `^3` / `>=3.11` 等
- **env.lock.json**：记录解析结果，缺失重建、损坏备份
- **状态栏版本切换**：显示来源（译站 / 系统 / 自定义 / 临时覆盖），可临时覆盖（`override.json`）并一键恢复
- **A+ PATH 注入**：终端和运行子进程注入译站运行时，不碰系统 PATH
- **用户级 PATH 高级开关**：默认关，备份 + 校验 + 回滚 + 精确撤销
- **安装语言环境**：拆「可自动安装」（Python/Node）和「仅检测」（8 种语言）；前置依赖检查；装完自动验证
- **命令面板**（Ctrl+Shift+P）：25+ 条命令
- **运行配置**：命令/参数/工作目录/环境变量，多配置
- **项目设置**：onMissing UI
- **环境健康检查**、**端口面板**（netstat + 结束进程）、**多终端**
- **草稿自动保存**（30 秒）、**最近项目**（12 个）
- **AI 对话历史**：按会话存 `~/.yizhan/ai/`，最近 20 个可切换
- **Python pdb 调试**（F9）：stdin 框输 n/s/c/p/q
- **问题面板**：过滤 + 列头排序 + 右键「AI 解释」

### 修复

- 运行输出 GBK/UTF-8 智能解码，中文不乱码
- PATH 开关卡死（`SendMessageW` 广播 → `SendMessageTimeoutW` 1.5 秒超时）
- 自定义安装目录 env.json 找不到（记录到 qt.json 的 runtimes 映射）
- bash 路径转 WSL（`C:\` → `/mnt/c/`）
- custom 来源返回目录导致当 exe 用的 bug
- powershell `-ExecutionPolicy Bypass`

### 破坏性变更：快捷键

| 功能 | v0.2.0 | v0.3.0 |
| --- | --- | --- |
| 全局搜索 | 无 | **Ctrl+Shift+F** |
| 翻译 | Ctrl+Shift+F | **Ctrl+Alt+F** |

首次启动会在状态栏提示一次。完整记录见 [CHANGELOG.md](CHANGELOG.md)。

## 下载

| 文件 | 说明 |
| --- | --- |
| `yizhan_qt.exe` | 单文件版（65 MB），首次运行 SmartScreen 点「更多信息 → 仍要运行」 |
| `yizhan_qt.exe.part1~4` | 分卷版（20+20+20+5.75 MB），配合 `merge_parts.cmd` 合并 |
| `yizhan_qt_win64.zip` | 目录版压缩包（启动更快，不需要解 TEMP） |

**免签名启动**：`启动译站Qt.cmd` 用 pythonw 跑源码，不弹 SmartScreen（需要本机 Python + PySide6）。

## 快速开始（冒烟测试 6 条）

1. **启动**：双击 exe 或 `启动译站Qt.cmd` → 选「编程模式」→ 看状态栏有版本
2. **报错翻译**：写 `print(x)` → F5 → 问题面板有 NameError + 中文原因
3. **版本绑定**：项目目录建 `.yizhan/env.json` 声明 python 3.12 → 状态栏「（项目 3.12 · 译站）」
4. **终端**：打开终端标签 → 敲 `python --version` → 能跑（PATH 注入）
5. **安装环境**：下载 → 安装语言环境 → 两个标签、8 语言检测
6. **AI 历史**：AI 面板 → 顶部「历史」下拉 → 有会话记录

## 系统要求

- Windows 10 / 11 x64
- Python 3.10+（仅免签名脚本方式需要）
- C/C++/Bash 需要 WSL；Java 需要 JDK

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| Ctrl+N / Ctrl+O / Ctrl+S | 新建 / 打开 / 保存 |
| Ctrl+F | 查找替换 |
| Ctrl+Shift+F | 全局搜索 |
| Ctrl+Shift+P | 命令面板 |
| Ctrl+Alt+F | 翻译 |
| Ctrl+Shift+A | AI 助手 |
| F5 / F9 | 运行 / 调试运行（pdb） |
| Ctrl+` | 输出面板开关 |

## 配置

- `~/.yizhan/gui.json`：AI 配置（与 Tk 版共用）
- `~/.yizhan/qt.json`：Qt 版设置（字号/背景/模式/最近项目/自定义运行时映射）
- 项目内 `.yizhan/env.json`：版本声明

## 数据目录

```
~/.yizhan/
├── gui.json          AI 配置
├── qt.json           Qt 版设置
├── runtimes/         安装的语言环境
├── drafts/           草稿（30 秒自动保存）
├── ai/               AI 对话历史
├── downloads/        下载缓存
├── translate/        翻译缓存
├── path_backup_*.txt 用户 PATH 备份
└── qt_error.log      崩溃日志
```

## 构建

```bash
pip install PySide6 Pillow pyinstaller
pyinstaller --noconfirm --onedir --windowed --name yizhan_qt ^
  --icon yizhan.ico --version-file version_info.txt ^
  --add-data "bridges;bridges" --paths . yizhan_qt.py
```

单文件把 `--onedir` 换成 `--onefile`。

## 已知限制

1. 代码折叠、多光标：Qt 的 QPlainTextEdit 不支持，未做
2. 调试器：只有 Python 的 pdb 命令行
3. 自动安装：只支持 Python / Node
4. 版本范围：不支持多条件组合（如 `>=3.11 <3.13`）
5. 多项目：单窗口单项目，多项目请开多个实例
6. 下载源 UI：不记忆每语言上次选择
7. exe 无数字签名
8. exe 名沿用 `yizhan_qt.exe`，内部已切 PySide6（LGPL）
9. 单文件版在部分环境报 `cannot create temporary directory`（用目录版）
10. 高 DPI 清晰度依赖系统缩放比例
11. PowerShell 7.x 需单独安装（5.1 系统自带）
12. dotnet 已从 env.json 规范移除（写进去会被忽略并警告）

## 旧版（v0.1.0 / v0.2.0）

- `yizhan_gui.py`：Tk 版源码
- `dist\yizhan_one.exe`：Tk 版打包
- v0.2.0 的 PyQt6 版源码在 `yizhan_qt_pyqt6.bak`（未公开）

## 许可证

MIT License，见 [LICENSE](LICENSE)。

## 免责声明

- 无数字签名，Windows SmartScreen 可能提示，请自行判断是否运行
- AI 功能需自备 API Key，密钥只存本机 `gui.json`
