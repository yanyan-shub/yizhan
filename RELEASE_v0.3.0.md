# 译站 v0.3.0

PySide6 重构，MIT 兼容（LGPL 依赖）。

## 下载

| 文件 | 大小 | 说明 |
| --- | --- | --- |
| `yizhan_qt.exe` | 约 65 MB | 单文件版，首次运行 SmartScreen 点「更多信息 → 仍要运行」 |
| `yizhan_qt.exe.part1` | 20 MB | 分卷 |
| `yizhan_qt.exe.part2` | 20 MB | 分卷 |
| `yizhan_qt.exe.part3` | 20 MB | 分卷 |
| `yizhan_qt.exe.part4` | 约 6 MB | 分卷 |
| `merge_parts.cmd` | 1 KB | 合并脚本（4 卷一起放同目录后双击） |

**免签名启动**：仓库里的 `启动译站Qt.cmd` 用 pythonw 跑源码，不弹 SmartScreen（需要本机 Python + PySide6）。

## v0.3.0 更新内容

### 新增
- 模式选择（编程 / 翻译 / 创作）
- 报错翻译层：63 类常见报错 → 中文原因（Python 30 / C/C++ 12 / Java 8 / Node 5 / Go 2 / Rust 3 / 通用 3）
- 项目级版本绑定：`.yizhan/env.json`，支持 `3.12` / `~3.11` / `^3` / `>=3.11`
- env.lock.json 自动生成，缺失重建、损坏备份
- 状态栏版本切换 + 临时覆盖（`override.json`）+ 来源区分
- A+ PATH 注入（终端 + 子进程），不碰系统 PATH
- 用户级 PATH 高级开关（备份 + 校验 + 回滚 + 精确撤销）
- 安装语言环境：可自动安装（Python/Node）+ 仅检测（8 种语言）
- 命令面板（25+ 条）、运行配置多配置、项目设置 onMissing UI
- 环境健康检查、端口面板、多终端
- 草稿自动保存（30 秒）、最近项目（12 个）
- AI 对话历史（`~/.yizhan/ai/`，最近 20 个）
- Python pdb 调试（F9）
- 问题面板过滤 + 排序 + 右键 AI 解释

### 修复
- 运行输出 GBK/UTF-8 智能解码
- PATH 开关卡死（SendMessageTimeout）
- 自定义安装目录查找
- bash 路径转 WSL
- custom 来源返回目录的 bug
- powershell ExecutionPolicy

### 破坏性变更
- `Ctrl+Shift+F`：翻译 → 全局搜索
- 翻译改为 `Ctrl+Alt+F`
- 首启状态栏提示一次

## 冒烟测试（6 条）

1. 启动 → 选编程模式 → 状态栏显示版本
2. 写 `print(x)` → F5 → 问题面板有 NameError + 中文原因
3. 建 `.yizhan/env.json` 声明 python 3.12 → 状态栏「（项目 3.12 · 译站）」
4. 终端敲 `python --version` → 能跑
5. 下载 → 安装语言环境 → 两个标签 + 8 语言检测
6. AI 面板 → 历史下拉 → 有会话

## 已知限制

见 README 的「已知限制」12 条，主要有：
- 代码折叠 / 多光标未做（Qt 限制）
- 调试器只有 pdb 命令行
- 自动安装只支持 Python / Node
- 单窗口单项目
- exe 无数字签名

## 系统要求

- Windows 10 / 11 x64
- C/C++/Bash 需要 WSL；Java 需要 JDK
