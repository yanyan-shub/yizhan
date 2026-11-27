# 译站 Yizhan

跨语言编译运行工作台 + AI 助手。Windows 桌面软件，支持 12 种语言的自动识别、语法高亮、编译/运行、运行前验证、一键安装运行时环境，内置 AI 对话面板。

![截图](screenshot.png)

## 功能

### 12 种语言

**Python · Java · C · C++ · C# · JavaScript · TypeScript · Go · Rust · PowerShell · Bash · PHP**

- 自动识别语言（按代码特征打分）
- 语法高亮（VS Code 配色：关键字浅蓝、函数天蓝、字符串棕褐、注释灰绿、数字浅绿、运算符米黄、类型青绿、常量紫色）
- 每种语言自带示例（菜单「选择 → 载入示例」）
- 自动缩进、括号/引号自动配对
- 文件编码自动识别（UTF-8 / GBK）

### 编辑器

- 多标签页：同时打开多个文件，点标签切换、点 × 关闭，未保存显示 ●，重复打开同一文件会切到已有标签
- 查找/替换（Ctrl+F）：高亮全部匹配、↑↓ 跳转、替换、全部替换
- 撤销/重做（Ctrl+Z / Ctrl+Y）
- 字号可调（9–14）
- 深色 / 浅色主题
- 半透明背景图（按行暗化铺在代码背后，不遮挡文字）
- 会话恢复：关闭时记住标签，下次启动自动恢复
- 资源管理器：打开文件夹、树形展开/折叠、右键新建文件/文件夹、重命名、删除、刷新

### 运行

- 热运行：直接运行编辑器里的内容，不必先保存
- 运行前验证：语法检查不通过就停止（Python `py_compile`、Node `--check`、TS `tsc --noEmit`、PHP `php -l`、Bash `bash -n`、Rust `rustc --emit=metadata`，其余交给编译器）
- 编译并运行（F5）、运行（F6）、停止
- 程序 stdin：运行时底部出现「发送输入」，回车发送到进程标准输入（`input()`、`scanf()` 可用）
- 输出面板：原始命令、stdout、stderr、退出码、耗时，颜色区分

### 环境安装

下载窗口可自选 **语言 / 版本 / 下载源 / 安装目录**：

| 语言 | 安装方式 | 下载源 |
| --- | --- | --- |
| Python | 解压 zip | npmmirror → 华为云 → 官方 |
| JavaScript | 解压 zip | npmmirror → 华为云 → 官方 |
| Go | 解压 zip | 阿里云 → 官方 |
| PHP | 解压 zip | 官方 |
| Rust | rustup 安装器 | 阿里云 → 清华 → 中科大 → 官方 |
| TypeScript | npm 全局安装 | npmmirror |
| C / C++ | WSL 的 apt/dnf 安装 gcc/g++ | WSL 默认源 |

- 下载失败自动切换镜像、删除临时文件
- 解压失败自动回滚并清理缓存
- 安装到 `~/.yizhan/runtimes`，不修改系统 PATH

### AI 助手

- 右侧可开合面板（左侧活动栏 ✦ 或菜单「视图 → AI 助手」）
- OpenAI 兼容接口：**DeepSeek / 通义千问 / 智谱 GLM / Kimi / 硅基流动 / OpenAI / 自定义**
- 预设模型下拉（如 `deepseek-chat`、`deepseek-reasoner`、`qwen-plus`、`glm-4-plus`、`moonshot-v1-32k` 等），可手动输入
- API Key 保存在本机 `~/.yizhan/gui.json`
- Ctrl+Enter 发送，带对话上下文
- 例如 DeepSeek：Base URL 留空（预设 `https://api.deepseek.com/v1/chat/completions`），模型 `deepseek-chat`，填自己的 Key

### 稳定性

- **单实例**：重复双击时激活已经打开的窗口，不会开第二个
- **草稿自动保存**：未保存的标签每 30 秒写入 `~/.yizhan/drafts`，崩溃或误关后下次启动会提示恢复
- **关闭确认**：有未保存内容时关闭窗口会先询问

### 界面

- VS Code 风格深色布局：活动栏 + 资源管理器 + 编辑器 + 输出面板 + 状态栏
- 深色系统标题栏（Windows DWM），右上角按钮融入深色
- 状态栏：就绪/运行中（秒表）、光标行列、语言版本、UTF-8、是否管理员
- 设置页：权限、显示（窗口 / 最大化 / 全屏）、主题、字号、背景图、使用说明，带滚动条
- 启动欢迎页：快捷键一览，可勾选「下次不再显示」
- 羽毛图标
- 支持 **打开时询问是否以管理员身份运行**，选择会记住，可在设置页修改

## 快速开始

### 方式一：下载运行（推荐）

1. 从 Releases 下载 `yizhan_one.exe`（单文件）或 `yizhan` 目录（onedir）
2. 双击运行
3. 首次启动选择是否以管理员身份运行
4. 如果出现 SmartScreen「Windows 已保护你的电脑」，点「更多信息 → 仍要运行」

### 方式二：源码运行

```bash
pip install -r requirements.txt
python yizhan_gui.py
```

## 快捷键

| 快捷键 | 功能 |
| --- | --- |
| Ctrl+N | 新建标签 |
| Ctrl+O | 打开文件 |
| Ctrl+S | 保存 |
| Ctrl+F | 查找/替换 |
| Ctrl+Z / Ctrl+Y | 撤销 / 重做 |
| F5 | 编译并运行 |
| F6 | 运行 |
| Ctrl+` | 输出面板 |
| Ctrl+Enter | AI 发送 |
| Esc | 关闭查找 |

## 支持矩阵

| 语言 | 识别 | 运行 | 一键安装 |
| --- | --- | --- | --- |
| Python | ✓ | ✓ | zip（npmmirror/华为/官方） |
| Java | ✓ | ✓（JDK 21） | 需系统装 JDK |
| C | ✓ | ✓（WSL gcc） | WSL gcc |
| C++ | ✓ | ✓（WSL g++） | WSL g++ |
| C# | ✓ | 提示需项目 | 需 .NET 项目 |
| JavaScript | ✓ | ✓（Node） | zip |
| TypeScript | ✓ | ✓（tsc + node） | npm |
| Go | ✓ | ✓ | 阿里云 zip |
| Rust | ✓ | ✓ | rustup |
| PowerShell | ✓ | ✓ | 系统自带 |
| Bash | ✓ | ✓（WSL） | WSL |
| PHP | ✓ | ✓ | 官方 zip |

## 配置

配置文件 `~/.yizhan/gui.json`：

```json
{
  "admin": "ask",
  "display": "window",
  "theme": "dark",
  "font_size": 9,
  "background": "",
  "session": [],
  "show_welcome": true,
  "ai": {
    "provider": "DeepSeek",
    "api_key": "",
    "model": "deepseek-chat",
    "base_url": ""
  }
}
```

- `admin`：`ask`（每次询问）/ `always`（总是管理员）/ `never`（总是普通）
- `display`：`window` / `maximized` / `fullscreen`
- `theme`：`dark` / `light`
- `font_size`：9–14
- `background`：背景图路径
- `session`：上次打开的标签
- `show_welcome`：启动欢迎页
- `ai`：AI 助手配置

其他数据目录：

- `~/.yizhan/runtimes/`：下载安装的语言环境
- `~/.yizhan/downloads/`：下载缓存
- `~/.yizhan/temp/`：运行临时文件
- `~/.yizhan/logs/`：日志

## 目录结构

```
yizhan/
├── yizhan_gui.py        GUI + 编辑器 + AI 面板（约 3500 行）
├── yizhan.py            运行时探测 / 下载 / 桥接 CLI
├── bridges/             5 种语言的 JSON 桥接模板
├── workspace/           默认工作区（运行时创建）
├── PROTOCOL.md          桥接协议
├── version_info.txt     打包版本信息
├── yizhan.ico           图标
├── requirements.txt     Python 依赖
├── 启动译站.cmd         启动脚本
├── 启动译站（免拦截）.cmd  SmartScreen 规避启动脚本
└── 添加Defender排除项.cmd  管理员运行，把 dist 加入 Defender 排除项
```

## 构建

```bash
pip install pillow pyinstaller
pyinstaller --noconfirm --onedir --windowed --name yizhan ^
  --icon yizhan.ico --version-file version_info.txt ^
  --add-data "bridges;bridges" --paths . yizhan_gui.py
```

单文件版把 `--onedir` 换成 `--onefile`。

## 说明

- 运行时探测会检查 PATH、`py -0p`、常见安装目录和 `~/.yizhan/runtimes`
- 不修改系统 PATH；安装的语言环境在 `~/.yizhan/runtimes`
- 管理员权限只用于写入受保护目录（如 G 盘、Program Files）和授权
- AI Key 明文保存在本机 `gui.json`，请勿分享该文件

## 许可证

MIT License，见 [LICENSE](LICENSE)。

## 免责声明

- 本软件无数字签名，Windows SmartScreen 可能提示「未知发布者」，请自行判断是否运行
- AI 功能需要自备各平台 API Key，产生的费用由使用者自行承担
