# 译站 Yizhan

跨语言编译运行工作台 + AI 助手 + 翻译器。Windows 桌面软件，PyQt6 重构版。

![截图](screenshot.png)

## v0.2.0 更新内容（本次）

**界面框架换成 PyQt6**，整个软件重写，主要变化：

### 新增

- **真·半透明背景图**：图片直接铺在编辑器背后、文字浮在图片上（不是色块），设置里可调不透明度 5%–60%
- **交互式终端**：输出面板新增「终端」，嵌入本机 `cmd.exe`，底部输入命令、回车执行，输出实时显示
- **VS Code 风格输出面板**：问题 / 输出 / 终端 / 端口 四个标签，右上角清空、收起
- **安装语言环境**（原「安装运行时」）：
  - 选语言 / 版本 / 下载源（auto / npmmirror / huawei / official）/ 安装目录（浏览选择）
  - **已安装环境列表**：显示所有通过译站装过的语言环境
  - **更新选中**：重装最新版
  - **删除选中（彻底）**：删目录 + 清理配置，不留残留
- **AI 助手配置窗口**：服务商 / 模型 / API Key / Base URL，保存到 `~/.yizhan/gui.json`
- **资源管理器文件树**：左侧打开文件夹、双击打开文件
- **会话恢复**：关闭时记住打开的文件，下次启动自动恢复
- **浅色 / 深色主题**：设置里一键切换
- **自检当前语言**：工具菜单，跑 `yizhan.py selftest`
- **重启进程**：工具栏按钮，卡死时一键重启

### 改进

- 编辑器：行号、查找替换、缩进、括号/引号配对、`{` 自动换行、当前行高亮、白色粗光标
- 字号修改应用到所有编辑器和输出面板
- 运行输出 GBK/UTF-8 智能解码，中文不再乱码
- 安装日志同样智能解码
- 崩溃日志：`~/.yizhan/qt_error.log`，出问题看这里

### 保留（来自 v0.1.0）

- 12 种语言语法高亮（VS Code 配色）
- 多标签、运行（10 种语言）
- AI 对话、翻译器（txt/md/srt/docx/pdf、术语表、断点续翻、导出）
- 热运行、stdin 输入（Tk 版仍有）

## 下载

| 文件 | 说明 |
| --- | --- |
| `yizhan_qt.exe` | 单文件版（Qt），首次运行 SmartScreen 点「更多信息 → 仍要运行」 |
| `yizhan_qt.exe.part1/2/3` | 分卷版（20 + 20 + 15 MB），配合 `merge_parts.cmd` 合并 |
| `yizhan_qt_win64.zip` | 目录版压缩包（启动更快，不需要解 TEMP） |

**免签名启动**：仓库里的 `启动译站Qt.cmd` 用 pythonw 跑源码，不会弹 SmartScreen（需要本机 Python + PyQt6）。

## 快捷启动

- `启动译站Qt.cmd`：pythonw 静默启动
- `启动译站Qt（控制台）.cmd`：带控制台，能看报错

## 系统要求

- Windows 10 / 11 x64
- Python 3.10+（仅免签名脚本方式需要）
- C / C++ / Bash 需要 WSL；Java 需要 JDK

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| Ctrl+N / Ctrl+O / Ctrl+S | 新建 / 打开 / 保存 |
| Ctrl+F | 查找替换 |
| F5 | 运行 |
| Ctrl+Shift+A | AI 助手 |
| Ctrl+Shift+F | 翻译 |
| Ctrl+` | 输出面板开关 |

## 配置

`~/.yizhan/gui.json`（AI 配置，与 Tk 版共用）、`~/.yizhan/qt.json`（Qt 版窗口/字号/背景）。

## 数据目录

```
~/.yizhan/
├── gui.json        AI 配置
├── qt.json         Qt 版设置
├── runtimes/       安装的语言环境
├── downloads/      下载缓存
├── translate/      翻译缓存
└── qt_error.log    崩溃日志
```

## 构建

```bash
pip install PyQt6 Pillow pyinstaller
pyinstaller --noconfirm --onedir --windowed --name yizhan_qt ^
  --icon yizhan.ico --add-data "bridges;bridges" --paths . yizhan_qt.py
```

单文件把 `--onedir` 换成 `--onefile`。

## 旧版（v0.1.0）

Tk 版源码保留在 `yizhan_gui.py`，打包在 `dist\yizhan_one.exe`，功能更全（热运行/程序 stdin/桥调用），可以继续用。

## 许可证

MIT License，见 [LICENSE](LICENSE)。

## 免责声明

- 无数字签名，Windows SmartScreen 可能提示，自行判断是否运行
- AI 功能需自备 API Key，密钥只存本机 `gui.json`
