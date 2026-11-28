# 更新日志

## v0.3.0（2026-11-28）

### 框架
- 从 PyQt6 迁移到 **PySide6**（LGPL），解决 MIT 项目分发 PyQt6 的合规风险
- exe 文件名沿用 `yizhan_qt.exe`（历史命名），内部已是 PySide6
- 高 DPI：`QGuiApplication.setHighDpiScaleFactorRoundingPolicy(PassThrough)`，125%/150% 缩放更清晰

### 破坏性变更：快捷键

| 功能 | v0.2.0 | v0.3.0 |
| --- | --- | --- |
| 全局搜索 | 无 | **Ctrl+Shift+F** |
| 翻译 | Ctrl+Shift+F | **Ctrl+Alt+F** |

- 首次启动会在状态栏提示一次变更
- 新增 Ctrl+Shift+P（命令面板）、F9（调试运行）

### 新增功能
- **模式选择**：编程模式 / 翻译模式 / 创作模式，启动时选择，可记住
- **报错翻译层**：63 类常见报错 → 中文原因；未匹配显示「—」；右键「AI 解释」
- **项目级版本绑定**：`.yizhan/env.json`，支持 `3.12` / `~3.11` / `^3` / `>=3.11`
- **env.lock.json**：记录解析结果，缺失重建、损坏备份
- **临时覆盖**：`override.json`，状态栏切换版本，一键恢复
- **A+ PATH 注入**：终端和运行子进程注入译站运行时，不碰系统 PATH
- **用户级 PATH 高级开关**：默认关，备份 + 校验 + 回滚 + 撤销
- **安装语言环境**：拆「可自动安装」和「仅检测」两块；8 语言检测；下载页链接
- **前置依赖检查**：Rust→MSVC/gcc、C→WSL/gcc、Java→javac、Node→Python
- **装完自动验证**：跑 `--version` 打 ✓/✗
- **命令面板**：Ctrl+Shift+P，25+ 条命令
- **运行配置**：命令/参数/工作目录/环境变量，多配置（run.configs）
- **项目设置**：onMissing UI（prompt/fallback/error/ignore）
- **环境健康检查**：已装版本、大小、项目引用
- **端口面板**：netstat 解析 + 结束进程
- **多终端**：终端标签页可多开
- **草稿自动保存**：30 秒存 `~/.yizhan/drafts/`，可恢复
- **最近项目**：记 12 个项目，菜单切换
- **资源管理器文件树**：右键新建/重命名/删除/复制路径
- **问题面板过滤**
- **AI 流式输出**、发送选中代码、解释报错
- **Python pdb 调试**：F9，stdin 输入命令
- **数据层语言键**：补 powershell（5.1/7.x）、php；dotnet 忽略并警告；bash 走 WSL

### 修复
- 运行输出 GBK/UTF-8 智能解码，中文不再乱码
- 安装日志同样智能解码
- PATH 开关卡死（`SendMessageW` 广播 → `SendMessageTimeoutW` 1.5 秒超时）
- 自定义安装目录 env.json 找不到（记录到 qt.json 的 runtimes 映射）
- 崩溃日志写入 `~/.yizhan/qt_error.log`

### 已知限制
- exe 无数字签名，首次运行弹 SmartScreen
- 代码折叠、多光标：Qt 的 QPlainTextEdit 不支持，未做
- 调试器只有 Python pdb 命令行
- 自动安装只支持 Python / Node
- 单窗口单项目，多项目请开多个实例
- 下载源只接 npmmirror / huawei / official

## v0.2.0（2026-11-28）

- PyQt6 重构，替换 Tk 版
- 真半透明背景图、交互终端、安装语言环境管理、AI 配置窗口
- 资源管理器、会话恢复、浅色主题、自检、重启进程

## v0.1.0（2026-11-28）

- 首个公开版本（Tk 版）
- 12 语言高亮、运行、AI 助手、翻译器
