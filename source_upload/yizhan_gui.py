import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import yizhan

APP_TITLE = "译站"
WORKSPACE = yizhan.HOME / "workspace"
CREATE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
UI = ("Microsoft YaHei UI", 9)
UI10 = ("Microsoft YaHei UI", 10)
MONO = ("Consolas", 9)

C_BG = "#1e1e1e"
C_SIDEBAR = "#181818"
C_ACTIVITY = "#141414"
C_TITLE = "#232323"
C_TAB = "#252525"
C_TAB_ACTIVE = "#1e1e1e"
C_FG = "#cccccc"
C_FG_DIM = "#858585"
C_ACCENT = "#007acc"
C_BORDER = "#3c3c3c"
C_INPUT = "#3a3a3a"
C_HOVER = "#4a4a4a"
C_SEL = "#094771"
C_BTN = "#3a3a3a"
C_BTN_BORDER = "#555555"
C_STATUS = "#111111"
THEME_COLORS = {
    "dark": {
        "C_BG": "#1e1e1e",
        "C_SIDEBAR": "#181818",
        "C_ACTIVITY": "#141414",
        "C_TITLE": "#232323",
        "C_TAB": "#252525",
        "C_TAB_ACTIVE": "#1e1e1e",
        "C_FG": "#cccccc",
        "C_FG_DIM": "#858585",
        "C_BORDER": "#3c3c3c",
        "C_INPUT": "#3a3a3a",
        "C_HOVER": "#4a4a4a",
        "C_SEL": "#094771",
        "C_BTN": "#3a3a3a",
        "C_BTN_BORDER": "#555555",
        "C_STATUS": "#111111",
    },
    "light": {
        "C_BG": "#ffffff",
        "C_SIDEBAR": "#f3f3f3",
        "C_ACTIVITY": "#ececec",
        "C_TITLE": "#e8e8e8",
        "C_TAB": "#e4e4e4",
        "C_TAB_ACTIVE": "#ffffff",
        "C_FG": "#333333",
        "C_FG_DIM": "#6f6f6f",
        "C_BORDER": "#d0d0d0",
        "C_INPUT": "#ffffff",
        "C_HOVER": "#dcdcdc",
        "C_SEL": "#add6ff",
        "C_BTN": "#f0f0f0",
        "C_BTN_BORDER": "#c8c8c8",
        "C_STATUS": "#111111",
    },
}
SYNTAX_COLORS = {
    "dark": {"kw": "#569cd6", "str": "#ce9178", "com": "#6a9955", "num": "#b5cea8", "cur": "#2a2d2e"},
    "light": {"kw": "#0000ff", "str": "#a31515", "com": "#008000", "num": "#098658", "cur": "#e8f0fe"},
}
AI_PROVIDERS = {
    "DeepSeek": ("https://api.deepseek.com/v1/chat/completions", ["deepseek-chat", "deepseek-reasoner"]),
    "通义千问": ("https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions", ["qwen-plus", "qwen-max", "qwen-turbo", "qwen3-235b-a22b"]),
    "智谱 GLM": ("https://open.bigmodel.cn/api/paas/v4/chat/completions", ["glm-4-plus", "glm-4-flash", "glm-4-air"]),
    "Kimi": ("https://api.moonshot.cn/v1/chat/completions", ["moonshot-v1-8k", "moonshot-v1-32k", "moonshot-v1-128k"]),
    "硅基流动": ("https://api.siliconflow.cn/v1/chat/completions", ["deepseek-ai/DeepSeek-V3", "Qwen/Qwen2.5-72B-Instruct", "THUDM/glm-4-9b-chat"]),
    "OpenAI": ("https://api.openai.com/v1/chat/completions", ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"]),
    "自定义": ("", []),
}


def apply_theme(name):
    global C_BG, C_SIDEBAR, C_ACTIVITY, C_TITLE, C_TAB, C_TAB_ACTIVE, C_FG, C_FG_DIM, C_BORDER, C_INPUT, C_HOVER, C_SEL, C_BTN, C_BTN_BORDER, C_STATUS
    palette = THEME_COLORS.get(name, THEME_COLORS["dark"])
    for key, value in palette.items():
        globals()[key] = value
ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAABt0lEQVR4nO2bzW2EMBCFhycqSxkpYi/JgRK47GWL4JwKUkwa2cgHJMuxg4H5wTv+jqzw8Oxn87C1RJ1Op2PI9P18WtbHFcRbdsJIxiyPO7l0wJSMupULQM6BRdHSaFu4ANoFt0RqdwLIOdAsVju6mi6AVqG9orQ6AeQcaBQ5OpoaLgA5B9IF/hvFmhgs7YJBsvHSw6/C328ffzohXMsxvw3DS3wMLY97VuR6rfR7c1Ngyox+jbicK0rtNeOAJbJ8DXEnSLthFG39hKW1pgQkGo3tevbh4/slpgHIOSDngJwD7gb3zNMjG6Lc6wDIgCA8Xd3Xa9qM2gXdJMEcZ5JgEw6YKj5+OJJgqMP1cTSSMC6TYAxnEpQA5BxwNaR9oMFVD+QceD4aDwwWtjyyJ5jSzGvQVRKcN0aFKwly7hCPpEDfE7w5SoJzYk/uJMh9QAJyDsg5kGhU6hxPol2QIS+XBFP66bC3JEje9wRzi1aYBmeToNSi2syeYNNT4Ofrc7C8/xJrwHzQwpLWV18E551iNMSrvwVqRWmJN0mCW+I0xZtF4ZJIbfEB9YKlqGwh/hJY/2+w0yHf/AIf6Ri9icJyFgAAAABJRU5ErkJggg=="
)

LANG_DEFS = [
    ("Python", "python", ".py"),
    ("Java", "java", ".java"),
    ("C", "c", ".c"),
    ("C++", "cpp", ".cpp"),
    ("C#", "csharp", ".cs"),
    ("JavaScript", "node", ".js"),
    ("TypeScript", "typescript", ".ts"),
    ("Go", "go", ".go"),
    ("Rust", "rust", ".rs"),
    ("PowerShell", "powershell", ".ps1"),
    ("Bash", "bash", ".sh"),
    ("PHP", "php", ".php"),
]
LANG_BY_KEY = {key: (label, ext) for label, key, ext in LANG_DEFS}
LANG_BY_EXT = {ext: key for label, key, ext in LANG_DEFS}
COMPILED_LANGS = {"java", "c", "cpp", "rust", "go", "typescript", "csharp"}
CODE_EXTS = {".py", ".java", ".c", ".cpp", ".cs", ".js", ".ts", ".go", ".rs", ".ps1", ".sh", ".php", ".md", ".json", ".txt"}

KEYWORDS = {
    "python": [
        "def", "class", "import", "from", "return", "if", "elif", "else", "for", "while",
        "try", "except", "finally", "with", "as", "in", "not", "and", "or", "None", "True",
        "False", "lambda", "yield", "pass", "break", "continue", "raise", "assert", "del",
        "async", "await", "global", "nonlocal", "is",
    ],
    "java": [
        "public", "private", "protected", "class", "interface", "extends", "implements",
        "static", "final", "void", "int", "double", "float", "long", "boolean", "char",
        "String", "new", "return", "if", "else", "for", "while", "do", "switch", "case",
        "break", "continue", "try", "catch", "finally", "throw", "throws", "import",
        "package", "System", "this", "super", "null", "true", "false", "byte", "short",
    ],
    "c": [
        "include", "define", "int", "void", "char", "float", "double", "long", "short",
        "unsigned", "struct", "typedef", "if", "else", "for", "while", "do", "switch",
        "case", "break", "continue", "return", "const", "static",
        "sizeof", "NULL",
    ],
    "node": [
        "function", "const", "let", "var", "return", "if", "else", "for", "while", "class",
        "new", "this", "typeof", "instanceof", "try", "catch", "finally", "throw",
        "async", "await", "require", "module", "console", "null", "true", "false",
        "undefined", "exports", "import", "export",
    ],
    "powershell": [
        "Write-Output", "Write-Host", "param", "function", "if", "else", "elseif",
        "foreach", "for", "while", "switch", "try", "catch", "finally", "return",
        "Get-ChildItem", "Set-Content", "New-Item", "Remove-Item", "Test-Path",
        "Where-Object", "ForEach-Object", "Select-Object",
    ],
    "cpp": [
        "include", "iostream", "std", "cout", "cin", "endl", "using", "namespace",
        "class", "public", "private", "protected", "int", "void", "char", "float",
        "double", "bool", "string", "vector", "return", "if", "else", "for", "while",
        "switch", "case", "break", "continue", "const", "static", "new", "delete",
        "struct", "template", "typename", "nullptr", "true", "false",
    ],
    "csharp": [
        "using", "System", "Console", "namespace", "class", "static", "void", "string",
        "int", "double", "bool", "var", "new", "return", "if", "else", "for", "foreach",
        "while", "public", "private", "protected", "override", "virtual", "interface",
        "struct", "enum", "try", "catch", "finally", "throw", "null", "true", "false",
    ],
    "typescript": [
        "function", "const", "let", "var", "interface", "type", "class", "extends",
        "implements", "public", "private", "protected", "readonly", "async", "await",
        "Promise", "console", "return", "if", "else", "for", "while", "import",
        "export", "from", "new", "this", "null", "undefined", "true", "false", "void",
        "number", "string", "boolean", "any",
    ],
    "go": [
        "package", "import", "func", "var", "const", "type", "struct", "interface",
        "go", "defer", "if", "else", "for", "range", "switch", "case", "default",
        "return", "fmt", "Println", "Printf", "error", "nil", "true", "false", "map",
        "chan", "select", "break", "continue",
    ],
    "rust": [
        "fn", "let", "mut", "const", "struct", "enum", "impl", "trait", "use", "mod",
        "pub", "if", "else", "for", "while", "loop", "match", "return", "Some", "None",
        "Ok", "Err", "String", "Vec", "println", "print", "true", "false", "self",
        "Self", "where", "async", "await", "move", "ref", "dyn", "unsafe",
    ],
    "bash": [
        "if", "then", "else", "elif", "fi", "for", "while", "do", "done", "case",
        "esac", "function", "echo", "export", "return", "local", "read", "test",
        "source", "exit", "cd", "ls", "cat", "grep", "sed", "awk",
    ],
    "php": [
        "echo", "print", "function", "class", "interface", "extends", "implements",
        "if", "else", "elseif", "foreach", "for", "while", "do", "switch", "case",
        "break", "continue", "return", "public", "private", "protected", "static",
        "new", "namespace", "use", "null", "true", "false", "array", "isset", "empty",
    ],
}

LANG_PATTERNS = {
    "python": [
        r"^\s*def\s+\w+\s*\(", r"^\s*import\s+\w+", r"^\s*from\s+\w+\s+import",
        r"if\s+__name__\s*==", r"^\s*print\(", r"^\s*class\s+\w+.*:", r"^\s*@\w+",
    ],
    "java": [
        r"\bpublic\s+class\b", r"\bpublic\s+static\s+void\s+main\b", r"System\.out\.print",
        r"^\s*import\s+java\.", r"@Override", r"\bprivate\s+\w+\s+\w+\s*;",
    ],
    "c": [
        r"#include\s*[<\"]", r"\bint\s+main\s*\(", r"\bprintf\s*\(", r"\bscanf\s*\(",
        r"\bstruct\s+\w+\s*\{", r"^\s*#define\b",
    ],
    "node": [
        r"\bconsole\.log\s*\(", r"\brequire\s*\(", r"=>", r"\bconst\s+\w+\s*=",
        r"\blet\s+\w+\s*=", r"\bfunction\s+\w+\s*\(", r"\bmodule\.exports\b",
    ],
    "powershell": [
        r"\bWrite-Output\b", r"\bWrite-Host\b", r"\$PSVersionTable\b", r"^\s*param\s*\(",
        r"\bGet-ChildItem\b", r"\bForEach-Object\b",
    ],
    "cpp": [
        r"#include\s*<iostream>", r"\bstd::", r"\bcout\s*<<", r"\busing\s+namespace\b",
        r"#include\s*<vector>", r"\bclass\s+\w+\s*\{", r"\bnullptr\b",
    ],
    "csharp": [
        r"^\s*using\s+System\s*;", r"\bConsole\.WriteLine\b", r"\bnamespace\s+\w+",
        r"\bstatic\s+void\s+Main\b", r"\bstring\[\]\s+args\b", r"\bvar\s+\w+\s*=",
    ],
    "typescript": [
        r":\s*(?:void|number|string|boolean)\b", r"\binterface\s+\w+", r"\btype\s+\w+\s*=",
        r"^\s*import\s+.*\bfrom\b", r"\bas\s+\w+", r"^\s*export\s+", r"\breadonly\b",
    ],
    "go": [
        r"^package\s+\w+", r"^import\s+", r"\bfunc\s+main\s*\(", r"\bfmt\.Print",
        r":=", r"^func\s+\w+", r"\bdefer\s+",
    ],
    "rust": [
        r"^fn\s+main\s*\(", r"\bprintln!", r"\blet\s+mut\b", r"^use\s+std::",
        r"\bimpl\s+\w+", r"\bpub\s+fn\b", r"\bVec<",
    ],
    "bash": [
        r"^#!/", r"^echo\s", r"\bif\s*\[", r"\bfi\b", r"\bfor\s+\w+\s+in\b",
        r"\$\(\w", r"\bdone\b", r"^\s*export\s+",
    ],
    "php": [
        r"<\?php", r"\becho\s", r"\$\w+\s*=", r"\bfunction\s+\w+\s*\(",
        r"\bforeach\s*\(", r"\bisset\s*\(",
    ],
}


def detect_lang_score(code):
    scores = {}
    for lang, patterns in LANG_PATTERNS.items():
        scores[lang] = sum(1 for pattern in patterns if re.search(pattern, code, re.M))
    if re.search(r":\s*(?:void|number|string|boolean|any)\b|\binterface\s+\w+", code):
        scores["typescript"] = scores.get("typescript", 0) + 3
    if re.search(r"#include\s*<(?:iostream|vector|string|map|algorithm)>|\bstd::|\busing\s+namespace\b", code):
        scores["cpp"] = scores.get("cpp", 0) + 2
    if re.search(r"^\s*using\s+System\s*;|\bConsole\.Write", code, re.M):
        scores["csharp"] = scores.get("csharp", 0) + 2
    best = None
    best_score = 0
    for lang, score in scores.items():
        if score > best_score:
            best = lang
            best_score = score
    return best, best_score

EXAMPLES = {
    "python": (
        "hello.py",
        'def main():\n'
        '    print("你好，译站")\n'
        '    for i in range(1, 4):\n'
        '        print(f"第 {i} 步")\n'
        '\n\n'
        'if __name__ == "__main__":\n'
        '    main()\n',
    ),
    "java": (
        "Main.java",
        'public class Main {\n'
        '    public static void main(String[] args) {\n'
        '        System.out.println("你好，译站");\n'
        '        for (int i = 1; i <= 3; i++) {\n'
        '            System.out.println("第 " + i + " 步");\n'
        '        }\n'
        '    }\n'
        '}\n',
    ),
    "c": (
        "main.c",
        '#include <stdio.h>\n'
        '\n'
        'int main(void) {\n'
        '    printf("你好，译站\\n");\n'
        '    for (int i = 1; i <= 3; i++) {\n'
        '        printf("第 %d 步\\n", i);\n'
        '    }\n'
        '    return 0;\n'
        '}\n',
    ),
    "node": (
        "hello.js",
        'function main() {\n'
        '  console.log("你好，译站");\n'
        '  for (let i = 1; i <= 3; i += 1) {\n'
        '    console.log(`第 ${i} 步`);\n'
        '  }\n'
        '}\n'
        '\n'
        'main();\n',
    ),
    "powershell": (
        "hello.ps1",
        'Write-Output "你好，译站"\n'
        '1..3 | ForEach-Object { Write-Output "第 $_ 步" }\n',
    ),
    "cpp": (
        "main.cpp",
        '#include <iostream>\n'
        '\n'
        'int main() {\n'
        '    std::cout << "你好，译站" << std::endl;\n'
        '    for (int i = 1; i <= 3; i++) {\n'
        '        std::cout << "第 " << i << " 步" << std::endl;\n'
        '    }\n'
        '    return 0;\n'
        '}\n',
    ),
    "csharp": (
        "Program.cs",
        'using System;\n'
        '\n'
        'class Program {\n'
        '    static void Main() {\n'
        '        Console.WriteLine("你好，译站");\n'
        '        for (int i = 1; i <= 3; i++) {\n'
        '            Console.WriteLine($"第 {i} 步");\n'
        '        }\n'
        '    }\n'
        '}\n',
    ),
    "typescript": (
        "main.ts",
        'function main(): void {\n'
        '  console.log("你好，译站");\n'
        '  for (let i = 1; i <= 3; i += 1) {\n'
        '    console.log(`第 ${i} 步`);\n'
        '  }\n'
        '}\n'
        '\n'
        'main();\n',
    ),
    "go": (
        "main.go",
        'package main\n'
        '\n'
        'import "fmt"\n'
        '\n'
        'func main() {\n'
        '    fmt.Println("你好，译站")\n'
        '    for i := 1; i <= 3; i++ {\n'
        '        fmt.Printf("第 %d 步\\n", i)\n'
        '    }\n'
        '}\n',
    ),
    "rust": (
        "main.rs",
        'fn main() {\n'
        '    println!("你好，译站");\n'
        '    for i in 1..=3 {\n'
        '        println!("第 {} 步", i);\n'
        '    }\n'
        '}\n',
    ),
    "bash": (
        "hello.sh",
        '#!/bin/bash\n'
        'echo "你好，译站"\n'
        'for i in 1 2 3; do\n'
        '    echo "第 $i 步"\n'
        'done\n',
    ),
    "php": (
        "hello.php",
        '<?php\n'
        'echo "你好，译站\\n";\n'
        'for ($i = 1; $i <= 3; $i++) {\n'
        '    echo "第 $i 步\\n";\n'
        '}\n',
    ),
}


def enable_dpi():
    if os.name != "nt":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            import ctypes

            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def single_instance_activate():
    if os.name != "nt":
        return True
    try:
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.windll.kernel32
        user32 = ctypes.windll.user32
        kernel32.CreateMutexW(None, False, "YizhanGuiSingleInstance")
        if kernel32.GetLastError() != 183:
            return True
        found = []

        def enum_proc(hwnd, lparam):
            if not user32.IsWindowVisible(hwnd):
                return True
            length = user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            if "译站" in buf.value:
                found.append(hwnd)
            return True

        callback = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(enum_proc)
        user32.EnumWindows(callback, 0)
        if found:
            user32.ShowWindow(found[0], 9)
            user32.SetForegroundWindow(found[0])
        return False
    except Exception:
        return True


def dpi_scale():
    try:
        import ctypes

        hdc = ctypes.windll.user32.GetDC(0)
        dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)
        ctypes.windll.user32.ReleaseDC(0, hdc)
        return max(dpi / 72.0, 1.5)
    except Exception:
        return 1.33


def setup_borderless(root):
    try:
        import ctypes

        root.overrideredirect(True)
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        ex = ctypes.windll.user32.GetWindowLongW(hwnd, -20)
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, ex | 0x00040000)
    except Exception:
        pass


GUI_CONFIG = yizhan.HOME / "gui.json"
DRAFT_DIR = yizhan.HOME / "drafts"


def load_gui_config():
    try:
        return json.loads(GUI_CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_gui_config(data):
    try:
        GUI_CONFIG.parent.mkdir(parents=True, exist_ok=True)
        GUI_CONFIG.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        gui_log("save gui config error:\n" + traceback.format_exc())


def relaunch_admin():
    try:
        import ctypes

        params = subprocess.list2cmdline(sys.argv[1:])
        ret = ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, params, None, 1)
        if ret > 32:
            sys.exit(0)
        return False
    except Exception:
        gui_log("relaunch admin error:\n" + traceback.format_exc())
        return False


def ensure_admin_choice():
    if os.name != "nt":
        return
    try:
        import ctypes

        if ctypes.windll.shell32.IsUserAnAdmin():
            return
        config = load_gui_config()
        mode = config.get("admin", "ask")
        if mode == "never":
            return
        if mode == "always":
            relaunch_admin()
            return
        answer = ctypes.windll.user32.MessageBoxW(
            0,
            "是否以管理员身份运行？\n\n是：可以安装到受保护目录，并给目录授权。\n否：以普通权限运行，更安全，但写不了受保护目录。\n\n完全权限可以提供下载或解压文件等操作，普通权限只能提供已有环境的运行操作\n\n选择会记住，之后可在「设置」里修改。",
            "译站 · 权限选择",
            0x00000004 | 0x00000040,
        )
        if answer == 6:
            config["admin"] = "always"
            save_gui_config(config)
            relaunch_admin()
        else:
            config["admin"] = "never"
            save_gui_config(config)
    except Exception:
        gui_log("admin choice error:\n" + traceback.format_exc())


def enable_dark_titlebar(root):
    try:
        import ctypes

        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id()) or root.winfo_id()
        value = ctypes.c_int(1)
        for attr in (20, 19):
            try:
                ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(value), ctypes.sizeof(value))
            except Exception:
                pass
    except Exception:
        pass


def gui_log(text):
    line = time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n"
    targets = []
    try:
        targets.append(yizhan.LOG_DIR / "gui.log")
    except Exception:
        pass
    try:
        targets.append(Path(sys.executable).resolve().parent / "gui.log")
    except Exception:
        pass
    for target in targets:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            with open(target, "a", encoding="utf-8") as f:
                f.write(line)
            return
        except Exception:
            continue


class Tab:
    def __init__(self, name="未命名", path=None, lang="python"):
        self.name = name
        self.path = path
        self.lang = lang
        self.content = ""
        self.dirty = False
        self.cursor = "1.0"
        self.scroll = 0.0


class BridgeDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("桥调用")
        self.geometry("760x600")
        self.configure(bg=C_BG)
        self.transient(app.root)
        self.queue = queue.Queue()
        self.rts = []

        body = tk.Frame(self, bg=C_BG, padx=14, pady=14)
        body.pack(fill="both", expand=True)

        top = tk.Frame(body, bg=C_BG)
        top.pack(fill="x")
        tk.Label(top, text="语言", bg=C_BG, fg=C_FG, font=UI).pack(side="left")
        self.lang_combo = ttk.Combobox(top, state="readonly", width=12, values=[label for label, _, _ in LANG_DEFS], style="Dark.TCombobox")
        self.lang_combo.pack(side="left", padx=(6, 16))
        self.lang_combo.bind("<<ComboboxSelected>>", self._on_lang)
        tk.Label(top, text="方法", bg=C_BG, fg=C_FG, font=UI).pack(side="left")
        self.method_var = tk.StringVar(value="echo")
        tk.Entry(top, textvariable=self.method_var, width=18, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", font=UI).pack(side="left", padx=(6, 16))
        self.send_btn = self._button(top, "发送", self.send)
        self.send_btn.pack(side="left")

        tk.Label(body, text="参数（JSON）", bg=C_BG, fg=C_FG_DIM, font=UI).pack(anchor="w", pady=(14, 4))
        self.params = tk.Text(body, height=5, font=MONO, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", padx=8, pady=6)
        self.params.pack(fill="x")
        self.params.insert("1.0", '{"text": "你好，世界"}')

        tk.Label(body, text="响应", bg=C_BG, fg=C_FG_DIM, font=UI).pack(anchor="w", pady=(14, 4))
        self.result = tk.Text(body, font=MONO, bg=C_BG, fg=C_FG, state="disabled", relief="flat", padx=8, pady=6)
        self.result.pack(fill="both", expand=True)
        self.result.tag_configure("ok", foreground="#89d185")
        self.result.tag_configure("fail", foreground="#f48771")

        self.status = tk.StringVar(value="就绪")
        tk.Label(body, textvariable=self.status, bg=C_BG, fg=C_FG_DIM, font=UI).pack(anchor="w", pady=(8, 0))

        for label, key, ext in LANG_DEFS:
            if key == app.current_lang():
                self.lang_combo.set(label)
        self._on_lang()
        self.after(80, self._poll)

    def _button(self, parent, text, command):
        return tk.Button(
            parent,
            text=text,
            command=command,
            bg=C_ACCENT,
            fg="#ffffff",
            activebackground="#1177bb",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=12,
            pady=4,
            font=UI,
            cursor="hand2",
        )

    def _on_lang(self, event=None):
        label = self.lang_combo.get()
        key = None
        for item_label, item_key, ext in LANG_DEFS:
            if item_label == label:
                key = item_key
        if key is None:
            return
        self.rts = yizhan.detect_lang(key)
        if self.rts:
            self.status.set("可用: " + ", ".join(rt.version for rt in self.rts))
        else:
            self.status.set("没有找到 " + label + " 运行时")

    def _write(self, text, tag="out"):
        self.result.configure(state="normal")
        self.result.insert("end", text, tag)
        self.result.see("end")
        self.result.configure(state="disabled")

    def send(self):
        label = self.lang_combo.get()
        key = None
        for item_label, item_key, ext in LANG_DEFS:
            if item_label == label:
                key = item_key
        if key is None or not self.rts:
            messagebox.showwarning("桥调用", "没有可用的 " + label + " 运行时", parent=self)
            return
        try:
            params = json.loads(self.params.get("1.0", "end-1c") or "{}")
        except json.JSONDecodeError as exc:
            self._write("[参数不是合法 JSON] " + str(exc) + "\n", "fail")
            return
        method = self.method_var.get().strip()
        rt = self.rts[0]
        self.send_btn.configure(state="disabled")
        self.status.set("发送中…")
        self._write("\n> %s  method=%s\n" % (rt.label(), method), "ok")
        threading.Thread(target=self._worker, args=(rt, method, params), daemon=True).start()

    def _worker(self, rt, method, params):
        try:
            with yizhan.Bridge(rt, timeout=20) as bridge:
                started = time.time()
                resp = bridge.request("call", method, params)
                elapsed = time.time() - started
            self.queue.put(("ok", json.dumps(resp, ensure_ascii=False, indent=2), elapsed))
        except yizhan.BridgeError as exc:
            lines = [exc.message]
            if exc.command:
                lines.append("原始命令: " + exc.command)
            if exc.stderr:
                lines.append(exc.stderr)
            self.queue.put(("fail", "\n".join(lines), 0))
        except Exception as exc:
            self.queue.put(("fail", "%s: %s" % (type(exc).__name__, exc), 0))

    def _poll(self):
        try:
            while True:
                kind, text, elapsed = self.queue.get_nowait()
                if kind == "ok":
                    self._write(text + "\n", "ok")
                    self.status.set("完成  %.2fs" % elapsed)
                else:
                    self._write("[失败] " + text + "\n", "fail")
                    self.status.set("失败")
                self.send_btn.configure(state="normal")
        except queue.Empty:
            pass
        except Exception:
            gui_log("bridge poll error:\n" + traceback.format_exc())
        self.after(80, self._poll)


INSTALL_CONFIG = {
    "python": ("zip", "3.12.10"),
    "node": ("zip", "22.14.0"),
    "go": ("zip", "1.23.4"),
    "php": ("zip", "8.3"),
    "rust": ("installer", "stable"),
    "typescript": ("npm", "latest"),
    "c": ("wsl", "gcc"),
    "cpp": ("wsl", "g++"),
}
MIRROR_VALUES = {
    "python": ["自动（npmmirror → 华为云 → 官方）", "npmmirror", "华为云", "官方"],
    "node": ["自动（npmmirror → 华为云 → 官方）", "npmmirror", "华为云", "官方"],
    "go": ["自动（阿里云 → 官方）", "阿里云", "官方"],
    "php": ["官方（windows.php.net）"],
    "rust": ["自动（阿里云 → 清华 → 中科大 → 官方）", "阿里云", "清华", "中科大", "官方"],
    "typescript": ["npmmirror（npm 源）"],
    "c": ["WSL 默认源（apt）"],
    "cpp": ["WSL 默认源（apt）"],
}
KIND_HINT = {
    "zip": "下载后解压到 ~/.yizhan/runtimes，不修改系统 PATH，不需要管理员权限",
    "installer": "下载 rustup 安装器并安装 stable 工具链（首次约 200 MB，需要几分钟）",
    "npm": "通过 npm 全局安装 typescript（npmmirror 源）",
    "wsl": "通过 WSL 的 apt 安装，装进 WSL 系统目录，不能选目录（需要联网，可能几分钟）",
}
INSTALLABLE = ["python", "node", "go", "rust", "typescript", "php", "c", "cpp"]
INSTALL_VERSIONS = {
    "python": ["3.12.10", "3.13.5", "3.11.9"],
    "node": ["22.14.0", "20.19.0", "18.20.8"],
    "go": ["1.23.4", "1.22.12"],
    "php": ["8.3", "8.4"],
    "rust": ["stable", "beta"],
    "typescript": ["latest"],
    "c": ["gcc"],
    "cpp": ["g++"],
}


class DownloadDialog(tk.Toplevel):
    def __init__(self, app, lang, version=None):
        super().__init__(app.root)
        self.app = app
        self.lang = lang
        kind, default_version = INSTALL_CONFIG.get(lang, ("unsupported", ""))
        self.kind = kind
        self.version = version or default_version
        self.queue = queue.Queue()
        self.title("下载 %s" % LANG_BY_KEY[lang][0])
        self.geometry("660x600")
        self.configure(bg=C_BG)
        self.transient(app.root)
        self.resizable(False, False)

        body = tk.Frame(self, bg=C_BG, padx=16, pady=14)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="%s %s" % (LANG_BY_KEY[lang][0], self.version), bg=C_BG, fg="#ffffff", font=("Microsoft YaHei UI", 13, "bold")).pack(anchor="w")
        tk.Label(body, text=KIND_HINT.get(kind, ""), bg=C_BG, fg=C_FG_DIM, font=UI).pack(anchor="w", pady=(2, 0))

        lang_row = tk.Frame(body, bg=C_BG)
        lang_row.pack(fill="x", pady=(10, 4))
        tk.Label(lang_row, text="语言", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left")
        self.lang_combo = ttk.Combobox(lang_row, state="readonly", width=12, style="Dark.TCombobox", font=UI, values=[LANG_BY_KEY[k][0] for k in INSTALLABLE])
        self.lang_combo.set(LANG_BY_KEY[lang][0])
        self.lang_combo.pack(side="left", padx=(8, 16))
        self.lang_combo.bind("<<ComboboxSelected>>", self.on_lang_change)
        tk.Label(lang_row, text="版本", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left")
        self.version_combo = ttk.Combobox(lang_row, state="readonly", width=12, style="Dark.TCombobox", font=UI, values=INSTALL_VERSIONS.get(lang, [self.version]))
        self.version_combo.set(self.version)
        self.version_combo.pack(side="left", padx=(8, 0))
        self.version_combo.bind("<<ComboboxSelected>>", self.on_version_change)

        mirror_row = tk.Frame(body, bg=C_BG)
        mirror_row.pack(fill="x", pady=(12, 4))
        tk.Label(mirror_row, text="下载源", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left")
        self.mirror_combo = ttk.Combobox(mirror_row, state="readonly", width=40, style="Dark.TCombobox", font=UI, values=MIRROR_VALUES.get(lang, ["默认"]))
        self.mirror_combo.pack(side="left", padx=(8, 0))
        self.mirror_combo.current(0)

        self.dir_var = tk.StringVar(value=str(yizhan.RUNTIME_ROOT / lang / (self.version or "")))
        if kind == "zip":
            dir_row = tk.Frame(body, bg=C_BG)
            dir_row.pack(fill="x", pady=(6, 0))
            tk.Label(dir_row, text="安装目录", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left")
            self.dir_entry = tk.Entry(dir_row, textvariable=self.dir_var, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightbackground=C_BORDER, highlightthickness=1, font=UI)
            self.dir_entry.pack(side="left", fill="x", expand=True, padx=(8, 6))
            tk.Button(dir_row, text="浏览", command=self.choose_dir, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=10, font=UI, cursor="hand2").pack(side="left")

        self.progress = ttk.Progressbar(body, style="Dark.Horizontal.TProgressbar", length=600, mode="determinate")
        self.progress.pack(fill="x", pady=(14, 4))
        self.percent = tk.Label(body, text="0%", bg=C_BG, fg=C_FG, font=UI)
        self.percent.pack(anchor="w")
        self.status = tk.Label(body, text="选择下载源后点「开始」", bg=C_BG, fg=C_FG_DIM, font=UI)
        self.status.pack(anchor="w", pady=(4, 6))

        self.log = tk.Text(body, height=6, font=("Consolas", 9), bg="#1e1e1e", fg=C_FG, relief="flat", bd=0, padx=8, pady=6, state="disabled")
        self.log.pack(fill="both", expand=True)

        buttons = tk.Frame(body, bg=C_BG)
        buttons.pack(fill="x", pady=(10, 0))
        label = "开始下载" if kind == "zip" else "开始安装"
        self.start_btn = tk.Button(buttons, text=label, command=self.start, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=18, pady=5, font=UI, cursor="hand2")
        self.start_btn.pack(side="left")
        self.close_btn = tk.Button(buttons, text="关闭", command=self.destroy, bg=C_INPUT, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=18, pady=5, font=UI, cursor="hand2")
        self.close_btn.pack(side="left", padx=(8, 0))

        self.after(80, self._poll)

    def mirror_key(self):
        value = self.mirror_combo.get()
        if value.startswith("自动"):
            return "auto"
        mapping = {"npmmirror": "npmmirror", "华为云": "huawei", "官方": "official", "阿里云": "aliyun", "清华": "tuna", "中科大": "ustc"}
        for name, key in mapping.items():
            if name in value:
                return key
        return "auto"

    def on_lang_change(self, event=None):
        label = self.lang_combo.get()
        for key in INSTALLABLE:
            if LANG_BY_KEY[key][0] == label and key != self.lang:
                app = self.app
                self.destroy()
                DownloadDialog(app, key)
                return

    def on_version_change(self, event=None):
        self.version = self.version_combo.get()
        if self.kind == "zip":
            self.dir_var.set(str(yizhan.RUNTIME_ROOT / self.lang / self.version))

    def choose_dir(self):
        picked = filedialog.askdirectory(parent=self, initialdir=self.dir_var.get())
        if picked:
            self.dir_var.set(picked)

    def log_write(self, text):
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def start(self):
        self.start_btn.configure(state="disabled")
        self.mirror_combo.configure(state="disabled")
        self.status.configure(text="进行中…", fg=C_FG)
        if self.kind != "zip":
            self.progress.configure(mode="indeterminate")
            self.progress.start(12)
        threading.Thread(target=self._worker, args=(self.mirror_key(),), daemon=True).start()

    def _worker(self, mirror):
        try:
            if self.kind == "zip":
                self._install_zip(mirror)
            elif self.kind == "installer":
                self._install_rust(mirror)
            elif self.kind == "npm":
                self._install_npm()
            elif self.kind == "wsl":
                self._install_wsl()
            else:
                self.queue.put(("done", False, "这个语言没有自动安装项"))
        except Exception:
            self.queue.put(("done", False, "安装失败:\n" + traceback.format_exc()))

    def _writable_dir(self, path):
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".yizhan_write_test"
            probe.write_bytes(b"1")
            probe.unlink()
            return True, ""
        except Exception as exc:
            return False, "%s: %s" % (type(exc).__name__, exc)

    def _diagnose_dir(self, path):
        lines = ["诊断目录: %s" % path]
        try:
            lines.append("  存在: %s" % path.exists())
            lines.append("  是目录: %s" % path.is_dir())
            try:
                list(path.iterdir())
                lines.append("  可列出: 是")
            except Exception as exc:
                lines.append("  可列出: 否（%s: %s）" % (type(exc).__name__, exc))
            try:
                probe = path / ".yizhan_write_test"
                probe.write_bytes(b"1")
                probe.unlink()
                lines.append("  可写入: 是")
            except Exception as exc:
                lines.append("  可写入: 否（%s: %s）" % (type(exc).__name__, exc))
            try:
                free = shutil.disk_usage(path).free / (1024 ** 3)
                lines.append("  剩余空间: %.1f GB" % free)
            except Exception as exc:
                lines.append("  剩余空间: 读取失败（%s）" % exc)
            try:
                lines.append("  当前用户: %s" % os.environ.get("USERNAME", "?"))
            except Exception:
                pass
        except Exception as exc:
            lines.append("  诊断异常: %s" % exc)
        return "\n".join(lines)

    def _cleanup_file(self, path):
        try:
            Path(path).unlink(missing_ok=True)
        except Exception:
            pass

    def _cleanup_partial(self, target, before):
        try:
            for entry in target.iterdir():
                if entry not in before:
                    if entry.is_dir():
                        shutil.rmtree(entry, ignore_errors=True)
                    else:
                        try:
                            entry.unlink()
                        except Exception:
                            pass
        except Exception:
            pass

    def _download_dir(self):
        options = [yizhan.HOME / "downloads"]
        local = os.environ.get("LOCALAPPDATA")
        if local:
            options.append(Path(local) / "yizhan-dl")
        options.append(Path(tempfile.gettempdir()) / "yizhan-dl")
        for folder in options:
            try:
                folder.mkdir(parents=True, exist_ok=True)
                probe = folder / ".write_test"
                probe.write_bytes(b"1")
                probe.unlink()
                return folder
            except Exception:
                gui_log("download dir not writable: %s" % folder)
                continue
        return yizhan.HOME / "downloads"

    def _install_zip(self, mirror):
        target = Path(self.dir_var.get().strip() or (yizhan.RUNTIME_ROOT / self.lang / self.version))
        zip_path = self._download_dir() / ("%s-%s.zip" % (self.lang, self.version))
        writable, reason = self._writable_dir(target)
        if not writable:
            diag = self._diagnose_dir(target)
            self.queue.put(("log", diag))
            raise RuntimeError("安装目录不可写: %s\n原因: %s\n\n%s" % (target, reason, diag))
        urls = yizhan.mirror_urls(self.lang, self.version, mirror)
        ok = False
        for url in urls:
            try:
                self.queue.put(("log", "下载 " + url))
                self._download(url, zip_path)
                ok = True
                break
            except Exception as exc:
                self._cleanup_file(zip_path)
                self._cleanup_file(zip_path.with_name(zip_path.name + ".part"))
                self.queue.put(("log", "失败: " + str(exc)))
        if not ok:
            self.queue.put(("done", False, "所有镜像都下载失败（已清理临时文件）"))
            return
        before = set(target.iterdir()) if target.is_dir() else set()
        try:
            self.queue.put(("log", "解压到 " + str(target)))
            yizhan.extract_zip(zip_path, target)
            yizhan.flatten_single_dir(target)
            exe = self._find_exe(target)
            if not exe:
                raise RuntimeError("安装后找不到可执行文件")
            args = ("version",) if self.lang == "go" else ("--version",)
            code_rc, text, ver = yizhan.probe_version(str(exe), args)
            if code_rc != 0 or not ver:
                raise RuntimeError("安装后验证失败: " + text[:200])
        except Exception as exc:
            self.queue.put(("log", "解压失败: %s: %s" % (type(exc).__name__, exc)))
            self.queue.put(("log", "正在回滚已解压的文件并删除缓存…"))
            self._cleanup_partial(target, before)
            self._cleanup_file(zip_path)
            if isinstance(exc, PermissionError):
                raise RuntimeError("解压时没有写入权限: %s\n具体: %s\n\n已回滚并删除缓存。" % (target, exc))
            if isinstance(exc, OSError) and "zip" in str(exc).lower():
                raise RuntimeError("zip 文件损坏: %s\n\n已删除缓存，请重试。" % exc)
            raise
        self.queue.put(("done", True, "安装完成: %s %s" % (LANG_BY_KEY[self.lang][0], ver)))

    def _find_exe(self, target):
        names = {
            "python": ["python.exe"],
            "node": ["node.exe"],
            "go": ["bin/go.exe", "go.exe"],
            "php": ["php.exe"],
        }.get(self.lang, [])
        for name in names:
            path = target / name
            if path.is_file():
                return path
        for path in target.rglob("*.exe"):
            if path.name.lower() in ("python.exe", "node.exe", "go.exe", "php.exe"):
                return path
        return None

    def _install_rust(self, mirror):
        urls = yizhan.mirror_urls("rust", "stable", mirror)
        exe_path = self._download_dir() / "rustup-init.exe"
        ok = False
        for url in urls:
            try:
                self.queue.put(("log", "下载 " + url))
                self._download(url, exe_path)
                ok = True
                break
            except Exception as exc:
                self._cleanup_file(exe_path)
                self._cleanup_file(exe_path.with_name(exe_path.name + ".part"))
                self.queue.put(("log", "失败: " + str(exc)))
        if not ok:
            self._cleanup_file(exe_path)
            self.queue.put(("done", False, "所有镜像都下载失败（已清理临时文件）"))
            return
        self.queue.put(("log", "运行 rustup-init，下载 %s 工具链…" % self.version))
        self._run_stream([str(exe_path), "-y", "--default-toolchain", self.version, "--profile", "minimal"])
        rustc = Path.home() / ".cargo" / "bin" / "rustc.exe"
        if not rustc.is_file():
            raise RuntimeError("rustup 安装完成但找不到 rustc.exe")
        code_rc, text, ver = yizhan.probe_version(str(rustc))
        if code_rc != 0 or not ver:
            raise RuntimeError("rustc 验证失败: " + text[:200])
        self.queue.put(("done", True, "安装完成: Rust " + ver))

    def _install_npm(self):
        nodes = yizhan.detect_lang("node")
        if not nodes:
            raise RuntimeError("npm 安装 TypeScript 需要先安装 JavaScript（Node）运行时")
        node_exe = Path(nodes[0].exe)
        npm = shutil.which("npm") or str(node_exe.parent / "npm.cmd")
        self.queue.put(("log", "使用 npm: " + npm))
        self._run_stream([npm, "install", "-g", "typescript", "--registry", "https://registry.npmmirror.com"])
        tsc = shutil.which("tsc") or shutil.which("tsc.cmd")
        if not tsc:
            candidate = node_exe.parent / "tsc.cmd"
            tsc = str(candidate) if candidate.is_file() else None
        if not tsc:
            raise RuntimeError("npm 安装完成但找不到 tsc")
        code_rc, text, ver = yizhan.probe_cmd(tsc)
        if code_rc != 0 or not ver:
            raise RuntimeError("tsc 验证失败: " + text[:200])
        self.queue.put(("done", True, "安装完成: TypeScript " + ver))

    def _install_wsl(self):
        pkg = "g++" if self.lang == "cpp" else "gcc"
        code, stdout, stderr = yizhan.run_capture(["wsl.exe", "-e", "bash", "-lc", "command -v dnf || command -v yum || command -v apt-get"], 15)
        pm = ""
        for line in (stdout + "\n" + stderr).splitlines():
            line = line.strip()
            if line.endswith("/dnf") or line.endswith("/yum") or line.endswith("/apt-get"):
                pm = line.rsplit("/", 1)[-1]
                break
        if pm in ("dnf", "yum"):
            argv = ["wsl.exe", "-e", "sudo", pm, "install", "-y", "gcc-c++"]
        elif pm == "apt-get":
            argv = ["wsl.exe", "-e", "sudo", "apt-get", "install", "-y", pkg]
        else:
            raise RuntimeError("WSL 里找不到 dnf / yum / apt-get")
        self.queue.put(("log", "包管理器: %s，安装 %s" % (pm, pkg)))
        self._run_stream(argv)
        check = "g++ --version 2>/dev/null | head -1" if self.lang == "cpp" else "gcc --version 2>/dev/null | head -1"
        code_rc, stdout, stderr = yizhan.run_capture(["wsl.exe", "-e", "bash", "-lc", check], 30)
        text = (stdout + "\n" + stderr).strip()
        ver = yizhan.parse_version(text)
        if code_rc != 0 or not ver:
            raise RuntimeError("安装后验证失败: " + text[:200])
        self.queue.put(("done", True, "安装完成: %s %s" % (LANG_BY_KEY[self.lang][0], ver)))

    def _run_stream(self, argv):
        self.queue.put(("log", "$ " + " ".join(argv)))
        proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=CREATE_FLAGS)
        for raw in proc.stdout:
            line = raw.decode("utf-8", "replace").rstrip()
            if line:
                self.queue.put(("log", line))
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError("命令退出码 %s" % proc.returncode)

    def _download(self, url, dest):
        req = urllib.request.Request(url, headers={"User-Agent": "yizhan/0.1"})
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            tmp = dest.with_name("%s.%d.part" % (dest.name, os.getpid()))
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                got = 0
                started = time.time()
                with open(tmp, "wb") as f:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        f.write(chunk)
                        got += len(chunk)
                        pct = int(got * 100 / total) if total else 0
                        speed = got / max(time.time() - started, 0.001) / 1024 / 1024
                        self.queue.put(("progress", pct, "%.1f / %.1f MB  %.2f MB/s" % (got / 1048576, total / 1048576, speed)))
            tmp.replace(dest)
        except PermissionError:
            self._cleanup_file(tmp)
            raise RuntimeError("没有写入权限: %s" % dest)
        except Exception:
            self._cleanup_file(tmp)
            raise

    def _poll(self):
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "progress":
                    self.progress["value"] = item[1]
                    self.percent.configure(text="%d%%  %s" % (item[1], item[2]))
                elif kind == "log":
                    self.log_write(item[1])
                elif kind == "done":
                    ok = item[1]
                    self.progress.stop()
                    self.status.configure(text=item[2], fg="#89d185" if ok else "#f48771")
                    self.log_write(item[2])
                    if ok:
                        self.progress.configure(mode="determinate")
                        self.progress["value"] = 100
                        self.percent.configure(text="100%")
                        self.app.refresh_versions()
                    self.start_btn.configure(state="normal")
                    self.mirror_combo.configure(state="readonly")
        except queue.Empty:
            pass
        except Exception:
            gui_log("download poll error:\n" + traceback.format_exc())
        if self.winfo_exists():
            self.after(80, self._poll)


class SettingsDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.config = load_gui_config()
        self.title("设置")
        self.geometry("580x720")
        try:
            self.update_idletasks()
            px = app.root.winfo_rootx() + max(0, (app.root.winfo_width() - 580) // 2)
            py = app.root.winfo_rooty() + max(0, (app.root.winfo_height() - 720) // 2)
            self.geometry("+%d+%d" % (px, py))
        except Exception:
            pass
        self.configure(bg=C_BG)
        self.transient(app.root)
        self.resizable(False, False)

        outer = tk.Frame(self, bg=C_BG)
        outer.pack(fill="both", expand=True)
        canvas = tk.Canvas(outer, bg=C_BG, highlightthickness=0)
        scroll = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        canvas.configure(yscrollcommand=scroll.set)
        body = tk.Frame(canvas, bg=C_BG, padx=18, pady=14)
        canvas.create_window((0, 0), window=body, anchor="nw", width=530)
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

        def _wheel(event):
            canvas.yview_scroll(int(-event.delta / 120), "units")

        canvas.bind("<MouseWheel>", _wheel)
        body.bind("<MouseWheel>", _wheel)

        tk.Label(body, text="设置", bg=C_BG, fg="#ffffff", font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w")

        tk.Label(body, text="权限", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w", pady=(16, 4))
        try:
            import ctypes

            is_admin = bool(ctypes.windll.shell32.IsUserAnAdmin())
        except Exception:
            is_admin = False
        self.admin_state = tk.Label(body, text="当前：%s" % ("管理员" if is_admin else "普通权限"), bg=C_BG, fg="#89d185" if is_admin else C_FG_DIM, font=UI)
        self.admin_state.pack(anchor="w")

        self.admin_mode = tk.StringVar(value=self.config.get("admin", "ask"))
        for value, text in [("ask", "每次启动询问"), ("always", "总是以管理员启动"), ("never", "总是普通权限")]:
            radio = tk.Radiobutton(body, text=text, variable=self.admin_mode, value=value, command=self.save_admin, bg=C_BG, fg=C_FG, selectcolor=C_INPUT, activebackground=C_BG, activeforeground="#ffffff", highlightthickness=0, anchor="w")
            radio.pack(anchor="w", pady=1)

        restart_btn = tk.Button(body, text="以管理员身份重启", command=self.restart_admin, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=14, pady=4, font=UI, cursor="hand2")
        restart_btn.pack(anchor="w", pady=(6, 0))

        tk.Label(body, text="显示", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w", pady=(16, 4))
        self.display_mode = tk.StringVar(value=self.config.get("display", "window"))
        for value, text in [("window", "窗口（1600×920）"), ("maximized", "最大化窗口"), ("fullscreen", "全屏")]:
            radio = tk.Radiobutton(body, text=text, variable=self.display_mode, value=value, command=self.save_display, bg=C_BG, fg=C_FG, selectcolor=C_INPUT, activebackground=C_BG, activeforeground="#ffffff", highlightthickness=0, anchor="w")
            radio.pack(anchor="w", pady=1)

        tk.Label(body, text="主题", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w", pady=(16, 4))
        theme_row = tk.Frame(body, bg=C_BG)
        theme_row.pack(fill="x")
        self.theme_combo = ttk.Combobox(theme_row, state="readonly", width=10, style="Dark.TCombobox", font=UI, values=["深色", "浅色"])
        self.theme_combo.set("浅色" if self.config.get("theme") == "light" else "深色")
        self.theme_combo.pack(side="left")
        tk.Label(theme_row, text="（重启后生效）", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left", padx=(8, 0))
        self.theme_combo.bind("<<ComboboxSelected>>", lambda e: self.save_theme())

        tk.Label(body, text="编辑器", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w", pady=(16, 4))
        font_row = tk.Frame(body, bg=C_BG)
        font_row.pack(fill="x")
        tk.Label(font_row, text="字号", bg=C_BG, fg=C_FG_DIM, font=UI).pack(side="left")
        self.font_combo = ttk.Combobox(font_row, state="readonly", width=6, style="Dark.TCombobox", font=UI, values=["9", "10", "11", "12", "13", "14"])
        self.font_combo.set(str(self.config.get("font_size", 9)))
        self.font_combo.pack(side="left", padx=(8, 0))
        self.font_combo.bind("<<ComboboxSelected>>", lambda e: self.save_font())

        tk.Label(body, text="背景图", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w", pady=(16, 4))
        self.bg_label = tk.Label(body, text=(self.config.get("background") or "未设置"), bg=C_BG, fg=C_FG_DIM, font=UI, anchor="w")
        self.bg_label.pack(fill="x")
        bg_row = tk.Frame(body, bg=C_BG)
        bg_row.pack(fill="x", pady=(6, 0))
        tk.Button(bg_row, text="设置背景图片…", command=self.choose_bg, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=14, pady=4, font=UI, cursor="hand2").pack(side="left")
        tk.Button(bg_row, text="清除背景", command=self.clear_bg, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=14, pady=4, font=UI, cursor="hand2").pack(side="left", padx=(8, 0))
        tk.Button(bg_row, text="使用说明", command=self.show_welcome, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=14, pady=4, font=UI, cursor="hand2").pack(side="left", padx=(8, 0))

        close_btn = tk.Button(body, text="关闭", command=self.destroy, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=18, pady=4, font=UI, cursor="hand2")
        close_btn.pack(side="bottom", anchor="e", pady=(10, 0))

    def save_admin(self):
        self.config["admin"] = self.admin_mode.get()
        save_gui_config(self.config)

    def restart_admin(self):
        self.config["admin"] = "always"
        save_gui_config(self.config)
        relaunch_admin()

    def save_display(self):
        self.config["display"] = self.display_mode.get()
        save_gui_config(self.config)
        self.app.apply_display(self.display_mode.get())

    def save_font(self):
        try:
            size = int(self.font_combo.get())
        except Exception:
            return
        self.config["font_size"] = size
        save_gui_config(self.config)
        self.app.apply_font_size(size)

    def save_theme(self):
        theme = "light" if self.theme_combo.get() == "浅色" else "dark"
        self.config["theme"] = theme
        save_gui_config(self.config)
        messagebox.showinfo("主题", "已保存为%s主题，重启软件后生效。" % self.theme_combo.get(), parent=self)

    def show_welcome(self):
        config = load_gui_config()
        config["show_welcome"] = True
        save_gui_config(config)
        self.destroy()
        WelcomeDialog(self.app)

    def choose_bg(self):
        self.app.set_background()
        self.bg_label.configure(text=(load_gui_config().get("background") or "未设置"))

    def clear_bg(self):
        self.app.clear_background()
        self.bg_label.configure(text="未设置")


class WelcomeDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root)
        self.app = app
        self.title("欢迎使用译站")
        self.geometry("580x540")
        self.configure(bg=C_BG)
        self.transient(app.root)
        self.resizable(False, False)

        body = tk.Frame(self, bg=C_BG, padx=22, pady=18)
        body.pack(fill="both", expand=True)

        tk.Label(body, text="欢迎使用译站", bg=C_BG, fg="#ffffff", font=("Microsoft YaHei UI", 16, "bold")).pack(anchor="w")
        tk.Label(body, text="选语言 → 写代码 → F5 编译运行。语言会自动识别，缺运行时可一键下载安装。", bg=C_BG, fg=C_FG_DIM, font=UI, wraplength=520, justify="left").pack(anchor="w", pady=(6, 12))

        tk.Label(body, text="快捷键", bg=C_BG, fg=C_FG, font=UI10).pack(anchor="w")
        table = tk.Frame(body, bg=C_BG)
        table.pack(fill="x", pady=(6, 0))
        rows = [
            ("Ctrl+N", "新建标签", "Ctrl+O", "打开文件"),
            ("Ctrl+S", "保存", "Ctrl+F", "查找/替换"),
            ("Ctrl+Z", "撤销", "Ctrl+Y", "重做"),
            ("F5", "编译并运行", "F6", "运行"),
            ("Ctrl+`", "输出面板", "Esc", "关闭查找"),
        ]
        for row, (key1, desc1, key2, desc2) in enumerate(rows):
            tk.Label(table, text=key1, bg=C_BTN, fg=C_FG, font=("Consolas", 9, "bold"), padx=8, pady=3).grid(row=row, column=0, sticky="w", pady=2)
            tk.Label(table, text=desc1, bg=C_BG, fg=C_FG_DIM, font=UI, padx=8).grid(row=row, column=1, sticky="w")
            tk.Label(table, text=key2, bg=C_BTN, fg=C_FG, font=("Consolas", 9, "bold"), padx=8, pady=3).grid(row=row, column=2, sticky="w", padx=(24, 0), pady=2)
            tk.Label(table, text=desc2, bg=C_BG, fg=C_FG_DIM, font=UI, padx=8).grid(row=row, column=3, sticky="w")

        tk.Label(body, text="提示：左侧 ⚙ 设置里可以改主题、字号、背景图、权限；帮助 → 安装运行时可以下载各语言环境；编辑器右上角 Ctrl+F 查找替换。", bg=C_BG, fg=C_FG_DIM, font=UI, wraplength=520, justify="left").pack(anchor="w", pady=(14, 0))

        bottom = tk.Frame(body, bg=C_BG)
        bottom.pack(fill="x", side="bottom", pady=(14, 0))
        self.hide_var = tk.BooleanVar(value=False)
        tk.Checkbutton(bottom, text="下次不再显示", variable=self.hide_var, bg=C_BG, fg=C_FG_DIM, selectcolor=C_SIDEBAR, activebackground=C_BG, activeforeground=C_FG, font=UI, bd=0, highlightthickness=0).pack(side="left")
        tk.Button(bottom, text="打开设置", command=self.open_settings, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=14, pady=4, font=UI, cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(bottom, text="开始使用", command=self.close, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=18, pady=4, font=UI, cursor="hand2").pack(side="right")

    def open_settings(self):
        self.app.open_settings()

    def close(self):
        if self.hide_var.get():
            config = load_gui_config()
            config["show_welcome"] = False
            save_gui_config(config)
        self.destroy()


class App:
    def __init__(self, root):
        self.root = root
        self.queue = queue.Queue()
        self.proc = None
        self.busy = False
        self.path = None
        self.dirty = False
        self.rts = []
        self.tabs = [Tab()]
        self.active = 0
        self._loading = False
        self._maxed = False
        self.downloading = False
        self._drag_off = None
        self.theme = load_gui_config().get("theme", "dark")
        self.bg_canvas = None
        self.bg_photo = None
        self.bg_path = None
        self._bg_job = None
        self.workdir = WORKSPACE
        self.file_paths = []
        self.expanded = set()
        self._context_path = None
        self.panel_visible = True
        self.sidebar_visible = True
        self.phase = "idle"
        self.run_started = None
        self.auto_detect_var = tk.BooleanVar(value=True)
        self._detect_job = None
        self._highlight_job = None
        self._last_auto = 0.0

        self._setup_style()
        root.title(APP_TITLE)
        root.configure(bg=C_BG)
        root.minsize(980, 660)
        self._build_ui()
        self._bind_keys()
        self._load_lang("python", load_example=True)
        self.sync_active_tab()
        if self.tabs:
            self.tabs[self.active].name = EXAMPLES["python"][0]
        self._update_title()
        self.refresh_files()
        self.apply_font_size()
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.after(150, self._restore_session)
        self.root.after(200, self._restore_drafts)
        self.root.after(30000, self._autosave)
        self.root.after(40, self._poll)
        self.root.after(250, self._tick)
        threading.Thread(target=self._cleanup_async, daemon=True).start()

    def _setup_style(self):
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure(
            "Dark.TCombobox",
            fieldbackground=C_INPUT,
            background=C_INPUT,
            foreground=C_FG,
            arrowcolor=C_FG,
            bordercolor=C_BORDER,
            lightcolor=C_INPUT,
            darkcolor=C_INPUT,
            padding=3,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", C_INPUT)],
            foreground=[("readonly", C_FG)],
            selectbackground=[("readonly", C_INPUT)],
            selectforeground=[("readonly", C_FG)],
        )
        style.configure(
            "Vertical.TScrollbar",
            background=C_INPUT,
            troughcolor=C_BG,
            arrowcolor=C_FG,
            bordercolor=C_BG,
            lightcolor=C_INPUT,
            darkcolor=C_INPUT,
        )
        style.map("Vertical.TScrollbar", background=[("active", C_HOVER)])
        style.configure(
            "Horizontal.TScrollbar",
            background=C_INPUT,
            troughcolor=C_BG,
            arrowcolor=C_FG,
            bordercolor=C_BG,
            lightcolor=C_INPUT,
            darkcolor=C_INPUT,
        )
        style.map("Horizontal.TScrollbar", background=[("active", C_HOVER)])
        style.configure(
            "Status.Horizontal.TProgressbar",
            background="#ffffff",
            troughcolor="#005a9e",
            bordercolor="#005a9e",
            lightcolor="#ffffff",
            darkcolor="#ffffff",
        )
        style.configure(
            "Dark.Horizontal.TProgressbar",
            background=C_ACCENT,
            troughcolor=C_INPUT,
            bordercolor=C_INPUT,
            lightcolor=C_ACCENT,
            darkcolor=C_ACCENT,
        )
        self.root.option_add("*TCombobox*Listbox.background", C_SIDEBAR)
        self.root.option_add("*TCombobox*Listbox.foreground", C_FG)
        self.root.option_add("*TCombobox*Listbox.selectBackground", C_SEL)
        self.root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    def _build_ui(self):
        root = self.root
        root.columnconfigure(0, weight=1)
        root.rowconfigure(1, weight=1)
        self._build_menubar()
        self._build_body()
        self._build_panel()
        self._build_statusbar()

    def _menu(self, parent, items):
        menu = tk.Menu(
            parent,
            tearoff=0,
            bg=C_SIDEBAR,
            fg=C_FG,
            activebackground=C_SEL,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            font=UI,
        )
        for item in items:
            if item == "-":
                menu.add_separator()
            else:
                label, command = item
                if label == "自动识别语言":
                    menu.add_checkbutton(label=label, variable=self.auto_detect_var, onvalue=True, offvalue=False)
                else:
                    menu.add_command(label=label, command=command)
        return menu

    def _build_menubar(self):
        bar = tk.Frame(self.root, bg=C_TITLE, height=32)
        bar.grid(row=0, column=0, sticky="ew")
        bar.pack_propagate(False)

        logo = tk.Label(bar, text="译", bg=C_TITLE, fg="#ffffff", font=("Microsoft YaHei UI", 11, "bold"), width=2)
        logo.pack(side="left", padx=(8, 6), pady=4)

        menus = [
            ("文件", [
                ("新建", self.action_new),
                ("打开文件…", self.action_open),
                ("保存", self.action_save),
                ("另存为…", self.action_save_as),
                "-",
                ("退出", self.root.destroy),
            ]),
            ("编辑", [
                ("撤销", lambda: self.editor.event_generate("<<Undo>>")),
                ("重做", lambda: self.editor.event_generate("<<Redo>>")),
                "-",
                ("全选", self._select_all),
            ]),
            ("选择", [
                ("自动识别语言", None),
                "-",
                ("Python", lambda: self._load_lang("python", load_example=False)),
                ("Java", lambda: self._load_lang("java", load_example=False)),
                ("C", lambda: self._load_lang("c", load_example=False)),
                ("Node.js", lambda: self._load_lang("node", load_example=False)),
                ("PowerShell", lambda: self._load_lang("powershell", load_example=False)),
                "-",
                ("载入示例", lambda: self.load_example(self.current_lang())),
            ]),
            ("运行", [
                ("运行", lambda: self.action_run("run")),
                ("编译", lambda: self.action_run("compile")),
                ("编译并运行", lambda: self.action_run("build_run")),
                ("停止", self.action_stop),
            ]),
            ("帮助", [
                ("自检当前语言", self.action_check),
                ("桥调用…", self.action_bridge),
                ("安装运行时…", self.action_install),
                ("打开日志", self.action_open_log),
                ("关于", self.action_about),
            ]),
            ("视图", [
                ("AI 助手", self.toggle_ai),
                ("设置背景图片…", self.set_background),
                ("清除背景", self.clear_background),
            ]),
        ]
        for text, items in menus:
            mb = tk.Menubutton(
                bar,
                text=text,
                bg=C_TITLE,
                fg=C_FG,
                activebackground=C_HOVER,
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                padx=8,
                pady=4,
                font=UI,
            )
            mb.configure(menu=self._menu(mb, items))
            mb.pack(side="left")

        self.title_label = tk.Label(bar, text="译站", bg=C_TITLE, fg=C_FG_DIM, font=UI)
        self.title_label.pack(side="left", padx=(18, 0))

    def _window_button(self, parent, text, command, danger=False):
        active = "#e81123" if danger else C_HOVER
        button = tk.Button(
            parent,
            text=text,
            command=command,
            bg=C_TITLE,
            fg=C_FG,
            activebackground=active,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=14,
            font=("Microsoft YaHei UI", 11),
            cursor="hand2",
        )
        button.pack(side="right", fill="y")
        return button

    def _hwnd(self):
        try:
            import ctypes

            return ctypes.windll.user32.GetParent(self.root.winfo_id()) or self.root.winfo_id()
        except Exception:
            return 0

    def _start_move(self, event=None):
        try:
            self._drag_off = (event.x_root - self.root.winfo_x(), event.y_root - self.root.winfo_y())
        except Exception:
            self._drag_off = None

    def _drag_move(self, event=None):
        offset = getattr(self, "_drag_off", None)
        if not offset or event is None:
            return
        try:
            self.root.geometry("+%d+%d" % (event.x_root - offset[0], event.y_root - offset[1]))
        except Exception:
            pass

    def _minimize(self):
        try:
            import ctypes

            hwnd = self._hwnd()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 6)
        except Exception:
            pass

    def _toggle_max(self):
        try:
            import ctypes

            hwnd = self._hwnd()
            if not hwnd:
                return
            if self._maxed:
                ctypes.windll.user32.ShowWindow(hwnd, 9)
                self._maxed = False
            else:
                ctypes.windll.user32.ShowWindow(hwnd, 3)
                self._maxed = True
        except Exception:
            pass

    def _build_body(self):
        body = tk.Frame(self.root, bg=C_BG)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(2, weight=1)
        body.rowconfigure(0, weight=1)

        self.activity = tk.Frame(body, bg=C_ACTIVITY, width=44)
        self.activity.grid(row=0, column=0, sticky="ns")
        self.activity.grid_propagate(False)
        for symbol, tip, command in [
            ("▤", "资源管理器", self.toggle_sidebar),
            ("▶", "运行", lambda: self.action_run("run")),
            ("✦", "AI 助手", self.toggle_ai),
            ("⚙", "设置", self.open_settings),
        ]:
            label = tk.Label(self.activity, text=symbol, bg=C_ACTIVITY, fg=C_FG, font=("Microsoft YaHei UI", 14), cursor="hand2", pady=10)
            label.pack(fill="x")
            label.bind("<Button-1>", lambda e, c=command: c())
            label.bind("<Enter>", lambda e, w=label: w.configure(fg="#ffffff"))
            label.bind("<Leave>", lambda e, w=label: w.configure(fg=C_FG))

        self.sidebar = tk.Frame(body, bg=C_SIDEBAR, width=200)
        self.sidebar.grid(row=0, column=1, sticky="ns")
        self.sidebar.pack_propagate(False)
        self._build_sidebar(self.sidebar)

        area = tk.Frame(body, bg=C_BG)
        area.grid(row=0, column=2, sticky="nsew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(1, weight=1)
        self._build_tabbar(area)
        self._build_editor(area)

        self.ai_panel = tk.Frame(body, bg=C_SIDEBAR, width=300)
        self.ai_panel.grid(row=0, column=3, sticky="ns")
        self.ai_panel.grid_propagate(False)
        self.ai_panel.grid_remove()
        self._build_ai_panel(self.ai_panel)
        self.ai_settings_visible = False

    def _build_ai_panel(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(2, weight=1)
        head = tk.Frame(parent, bg=C_SIDEBAR)
        head.grid(row=0, column=0, sticky="ew", pady=(8, 4), padx=(10, 6))
        tk.Label(head, text="AI 助手", bg=C_SIDEBAR, fg=C_FG, font=UI10).pack(side="left")
        tk.Button(head, text="×", command=self.toggle_ai, bg=C_SIDEBAR, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="right")
        tk.Button(head, text="⚙", command=self.toggle_ai_settings, bg=C_SIDEBAR, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=4, font=UI, cursor="hand2").pack(side="right")

        self.ai_settings = tk.Frame(parent, bg=C_SIDEBAR)
        pair = tk.Frame(self.ai_settings, bg=C_SIDEBAR)
        pair.pack(fill="x", padx=10, pady=2)
        tk.Label(pair, text="服务商", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, width=8, anchor="w").pack(side="left")
        self.ai_provider = ttk.Combobox(pair, state="readonly", width=14, style="Dark.TCombobox", font=UI, values=list(AI_PROVIDERS.keys()))
        self.ai_provider.pack(side="left", fill="x", expand=True)
        self.ai_provider.bind("<<ComboboxSelected>>", self.on_provider_change)

        pair = tk.Frame(self.ai_settings, bg=C_SIDEBAR)
        pair.pack(fill="x", padx=10, pady=2)
        tk.Label(pair, text="模型", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, width=8, anchor="w").pack(side="left")
        self.ai_model = ttk.Combobox(pair, state="normal", width=14, style="Dark.TCombobox", font=UI, values=[])
        self.ai_model.pack(side="left", fill="x", expand=True)

        pair = tk.Frame(self.ai_settings, bg=C_SIDEBAR)
        pair.pack(fill="x", padx=10, pady=2)
        tk.Label(pair, text="API Key", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, width=8, anchor="w").pack(side="left")
        self.ai_key = tk.Entry(pair, show="*", bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI)
        self.ai_key.pack(side="left", fill="x", expand=True)

        pair = tk.Frame(self.ai_settings, bg=C_SIDEBAR)
        pair.pack(fill="x", padx=10, pady=2)
        tk.Label(pair, text="Base URL", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, width=8, anchor="w").pack(side="left")
        self.ai_base = tk.Entry(pair, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI)
        self.ai_base.pack(side="left", fill="x", expand=True)

        tk.Button(self.ai_settings, text="保存 API 配置", command=self.save_ai_config, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, pady=3, font=UI, cursor="hand2").pack(fill="x", padx=10, pady=(4, 0))
        tk.Label(self.ai_settings, text="Key 只保存在本机 gui.json，不会上传", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, anchor="w").pack(fill="x", padx=10, pady=(2, 2))
        self._load_ai_config()
        self.ai_settings.grid(row=1, column=0, sticky="ew")
        self.ai_settings.grid_remove()

        self.ai_chat = tk.Text(parent, bg=C_BG, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, wrap="word", font=UI, padx=10, pady=8, state="disabled")
        self.ai_chat.grid(row=2, column=0, sticky="nsew", padx=(8, 4), pady=(4, 4))
        self.ai_chat.tag_configure("user", foreground="#9cdcfe")
        self.ai_chat.tag_configure("ai", foreground="#d4d4d4")
        self.ai_chat.tag_configure("err", foreground="#f48771")

        bottom = tk.Frame(parent, bg=C_SIDEBAR)
        bottom.grid(row=3, column=0, sticky="ew", padx=8, pady=(0, 8))
        self.ai_input = tk.Text(bottom, height=3, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI, padx=8, pady=6)
        self.ai_input.pack(fill="x")
        self.ai_input.bind("<Control-Return>", lambda e: self.send_ai())
        self.ai_status = tk.Label(bottom, text="", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, anchor="w")
        self.ai_status.pack(fill="x", pady=(2, 0))
        self.ai_send_btn = tk.Button(bottom, text="发送 (Ctrl+Enter)", command=self.send_ai, bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, pady=4, font=UI, cursor="hand2")
        self.ai_send_btn.pack(fill="x", pady=(4, 0))
        self.ai_history = []

    def _load_ai_config(self):
        config = load_gui_config().get("ai", {})
        provider = config.get("provider", "DeepSeek")
        if provider not in AI_PROVIDERS:
            provider = "DeepSeek"
        self.ai_provider.set(provider)
        models = AI_PROVIDERS[provider][1]
        self.ai_model.configure(values=models)
        self.ai_model.set(config.get("model", models[0] if models else ""))
        self.ai_key.delete(0, "end")
        self.ai_key.insert(0, config.get("api_key", ""))
        self.ai_base.delete(0, "end")
        self.ai_base.insert(0, config.get("base_url", ""))

    def on_provider_change(self, event=None):
        entry = AI_PROVIDERS.get(self.ai_provider.get(), ("", []))
        models = entry[1]
        self.ai_model.configure(values=models)
        if models:
            self.ai_model.set(models[0])
        self.ai_base.delete(0, "end")

    def save_ai_config(self):
        config = load_gui_config()
        config["ai"] = {
            "provider": self.ai_provider.get(),
            "api_key": self.ai_key.get().strip(),
            "model": self.ai_model.get().strip(),
            "base_url": self.ai_base.get().strip(),
        }
        save_gui_config(config)
        self.ai_status.configure(text="API 配置已保存")

    def toggle_ai_settings(self):
        self.ai_settings_visible = not self.ai_settings_visible
        if self.ai_settings_visible:
            self.ai_settings.grid()
        else:
            self.ai_settings.grid_remove()

    def toggle_ai(self):
        if self.ai_panel.winfo_ismapped():
            self.ai_panel.grid_remove()
        else:
            self.ai_panel.grid()
            self.ai_input.focus_set()

    def ai_append(self, text, tag):
        self.ai_chat.configure(state="normal")
        self.ai_chat.insert("end", text + "\n\n", tag)
        self.ai_chat.see("end")
        self.ai_chat.configure(state="disabled")

    def send_ai(self):
        text = self.ai_input.get("1.0", "end-1c").strip()
        if not text:
            return
        config = load_gui_config().get("ai", {})
        key = (config.get("api_key") or "").strip()
        if not key:
            self.ai_append("请先点右上角 ⚙ 填写 API Key", "err")
            self.toggle_ai_settings()
            return
        self.ai_input.delete("1.0", "end")
        self.ai_append("你：" + text, "user")
        self.ai_status.configure(text="思考中…")
        self.ai_send_btn.configure(state="disabled")
        threading.Thread(target=self._ai_worker, args=(text,), daemon=True).start()

    def _ai_worker(self, text):
        try:
            config = load_gui_config().get("ai", {})
            provider = config.get("provider", "DeepSeek")
            entry = AI_PROVIDERS.get(provider, ("", []))
            base = entry[0]
            models = entry[1]
            default_model = models[0] if models else ""
            base = config.get("base_url") or base
            model = config.get("model") or default_model
            messages = list(self.ai_history) + [{"role": "user", "content": text}]
            payload = json.dumps({"model": model, "messages": messages, "stream": False}).encode("utf-8")
            req = urllib.request.Request(
                base,
                data=payload,
                headers={"Content-Type": "application/json", "Authorization": "Bearer " + config.get("api_key", ""), "User-Agent": "yizhan/0.1"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8", "replace"))
            reply = data["choices"][0]["message"]["content"]
            self.queue.put(("ai_reply", reply, text))
        except Exception as exc:
            self.queue.put(("ai_error", "请求失败: %s" % exc, None))

    def _build_sidebar(self, parent):
        head = tk.Frame(parent, bg=C_SIDEBAR)
        head.pack(fill="x", pady=(8, 2), padx=(8, 6))
        tk.Label(head, text="资源管理器", bg=C_SIDEBAR, fg=C_FG_DIM, font=UI).pack(side="left")
        open_btn = tk.Button(head, text="打开文件夹", command=self.action_open_folder, bg=C_SIDEBAR, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=6, pady=2, font=UI, cursor="hand2")
        open_btn.pack(side="right")
        self.open_folder_btn = open_btn

        self.lang_row = tk.Frame(parent, bg=C_SIDEBAR)
        self.lang_row.pack(fill="x", padx=8, pady=(4, 2))
        self.lang_combo = ttk.Combobox(self.lang_row, state="readonly", width=10, values=[label for label, _, _ in LANG_DEFS], style="Dark.TCombobox", font=UI)
        self.lang_combo.pack(side="left")
        self.lang_combo.bind("<<ComboboxSelected>>", self._on_lang_change)
        self.version_combo = ttk.Combobox(self.lang_row, state="readonly", width=11, style="Dark.TCombobox", font=UI)
        self.version_combo.pack(side="left", padx=(4, 0))

        auto = tk.Checkbutton(
            parent,
            text="自动识别语言",
            variable=self.auto_detect_var,
            bg=C_SIDEBAR,
            fg=C_FG_DIM,
            selectcolor=C_SIDEBAR,
            activebackground=C_SIDEBAR,
            activeforeground=C_FG,
            font=UI,
            bd=0,
            highlightthickness=0,
            anchor="w",
        )
        auto.pack(fill="x", padx=8, pady=(2, 0))

        self.install_btn = tk.Button(
            parent,
            text="未安装运行时 · 点此安装",
            command=self.action_install,
            bg=C_BTN,
            fg="#f48771",
            activebackground=C_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            highlightbackground=C_BTN_BORDER,
            highlightthickness=1,
            pady=4,
            font=UI,
            cursor="hand2",
        )

        self.folder_label = tk.Label(parent, text=str(self.workdir), bg=C_SIDEBAR, fg=C_FG_DIM, font=UI, anchor="w", padx=10)
        self.folder_label.pack(fill="x", pady=(8, 2))

        list_frame = tk.Frame(parent, bg=C_SIDEBAR)
        list_frame.pack(fill="both", expand=True, padx=(0, 0), pady=(0, 6))
        scroll = ttk.Scrollbar(list_frame, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.file_list = tk.Text(
            list_frame,
            background=C_SIDEBAR,
            foreground=C_FG,
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            font=UI,
            cursor="hand2",
            wrap="none",
            padx=8,
            pady=4,
            yscrollcommand=scroll.set,
        )
        self.file_list.pack(side="left", fill="both", expand=True)
        scroll.configure(command=self.file_list.yview)
        self.file_list.bind("<Button-1>", self._on_file_click)
        self.file_list.bind("<Button-3>", self._on_file_right_click)

    def _build_tabbar(self, parent):
        bar = tk.Frame(parent, bg=C_TAB, height=36)
        bar.grid(row=0, column=0, sticky="ew")
        bar.pack_propagate(False)
        self.tab_container = tk.Frame(bar, bg=C_TAB)
        self.tab_container.pack(side="left", fill="y")

        self.btn_stop = tk.Button(bar, text="■", command=self.action_stop, bg=C_TAB, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=10, font=UI, cursor="hand2", state="disabled")
        self.btn_stop.pack(side="right", padx=(2, 10), pady=5)
        self.btn_run = tk.Button(bar, text="▶ 运行", command=lambda: self.action_run("build_run"), bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=12, pady=3, font=UI, cursor="hand2")
        self.btn_run.pack(side="right", padx=2, pady=5)
        self.btn_compile = tk.Button(bar, text="编译", command=lambda: self.action_run("compile"), bg=C_BTN, fg=C_FG, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, highlightbackground=C_BTN_BORDER, highlightthickness=1, padx=10, pady=3, font=UI, cursor="hand2")
        self.btn_compile.pack(side="right", padx=2, pady=5)

    def _build_editor(self, parent):
        frame = tk.Frame(parent, bg=C_BG)
        frame.grid(row=1, column=0, sticky="nsew")
        frame.columnconfigure(1, weight=1)
        frame.rowconfigure(0, weight=1)

        self.linenums = tk.Canvas(frame, width=52, bg=C_BG, highlightthickness=0)
        self.linenums.grid(row=0, column=0, sticky="ns")
        self.editor = tk.Text(
            frame,
            font=MONO,
            undo=True,
            wrap="none",
            bg=C_BG,
            fg="#d4d4d4",
            insertbackground="#aeafad",
            selectbackground="#264f78",
            selectforeground="#ffffff",
            inactiveselectbackground="#264f78",
            relief="flat",
            bd=0,
            padx=10,
            pady=6,
            spacing1=0,
            spacing3=0,
            tabs=("4c",),
        )
        self.editor.grid(row=0, column=1, sticky="nsew")
        self.vbar = ttk.Scrollbar(frame, orient="vertical", command=self._yscroll)
        self.vbar.grid(row=0, column=2, sticky="ns")
        self.editor.configure(yscrollcommand=self._on_yscroll)

        self.editor.bind("<KeyRelease>", lambda e: self.root.after(1, self._redraw_linenums))
        self.editor.bind("<MouseWheel>", lambda e: self.root.after(1, self._redraw_linenums))
        self.editor.bind("<ButtonRelease-1>", lambda e: self.root.after(1, self._redraw_linenums))
        self.editor.bind("<Configure>", lambda e: self.root.after(1, self._redraw_linenums))
        self.editor.bind("<<Modified>>", self._on_modified)
        self.editor.bind("<KeyRelease>", self._update_cursor, add="+")
        self.editor.bind("<ButtonRelease-1>", self._update_cursor, add="+")
        colors = SYNTAX_COLORS.get(self.theme, SYNTAX_COLORS["dark"])
        self.editor.tag_configure("kw", foreground="#569cd6")
        self.editor.tag_configure("fun", foreground="#4fc1ff")
        self.editor.tag_configure("str", foreground="#ce9178")
        self.editor.tag_configure("com", foreground="#6a9955")
        self.editor.tag_configure("num", foreground="#b5cea8")
        self.editor.tag_configure("const", foreground="#c586c0")
        self.editor.tag_configure("type", foreground="#4ec9b0")
        self.editor.tag_configure("op", foreground="#d7ba7d")
        self.editor.tag_configure("find", background="#613214")
        self.editor.tag_configure("current", background=colors["cur"])
        self.editor.bind("<Return>", self._on_return)
        self.editor.bind("<KeyPress>", self._on_key_press)
        self._build_find_bar()

    def _on_return(self, event=None):
        try:
            line = self.editor.get("insert linestart", "insert")
            indent = re.match(r"[ \t]*", line).group(0)
            self.editor.insert("insert", "\n" + indent)
            self._schedule_highlight()
            return "break"
        except Exception:
            return None

    def _on_key_press(self, event):
        char = event.char
        if char not in "([{\"'":
            return None
        try:
            sel = self.editor.tag_ranges("sel")
            if sel:
                text = self.editor.get(sel[0], sel[1])
                self.editor.delete(sel[0], sel[1])
                self.editor.insert(sel[0], char + text + {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}[char])
                return "break"
            self.editor.insert("insert", char + {"(": ")", "[": "]", "{": "}", '"': '"', "'": "'"}[char])
            self.editor.mark_set("insert", "insert-1c")
            self.editor.see("insert")
            return "break"
        except Exception:
            return None

    def _build_find_bar(self):
        self.find_bar = tk.Frame(self.editor, bg=C_TITLE, bd=1, relief="solid")
        self.find_entry = tk.Entry(self.find_bar, width=22, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI)
        self.find_entry.pack(side="left", padx=(6, 4), pady=4)
        self.find_entry.bind("<Return>", lambda e: self.find_next())
        self.find_entry.bind("<KeyRelease>", lambda e: self._highlight_find())
        tk.Button(self.find_bar, text="↑", command=lambda: self.find_next(True), bg=C_BTN, fg=C_FG, relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="left", pady=4)
        tk.Button(self.find_bar, text="↓", command=lambda: self.find_next(False), bg=C_BTN, fg=C_FG, relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="left", padx=(2, 6), pady=4)
        self.replace_entry = tk.Entry(self.find_bar, width=20, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI)
        self.replace_entry.pack(side="left", padx=(0, 4), pady=4)
        tk.Button(self.find_bar, text="替换", command=self.replace_one, bg=C_BTN, fg=C_FG, relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="left", pady=4)
        tk.Button(self.find_bar, text="全部", command=self.replace_all, bg=C_BTN, fg=C_FG, relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="left", padx=(2, 6), pady=4)
        tk.Button(self.find_bar, text="×", command=self.hide_find, bg=C_TITLE, fg=C_FG_DIM, relief="flat", bd=0, padx=6, font=UI, cursor="hand2").pack(side="left", pady=4)

    def show_find(self):
        self.find_bar.place(relx=1.0, y=8, x=-8, anchor="ne")
        self.find_entry.focus_set()
        self._highlight_find()

    def hide_find(self):
        self.find_bar.place_forget()
        self.editor.tag_remove("find", "1.0", "end")

    def _highlight_find(self, event=None):
        self.editor.tag_remove("find", "1.0", "end")
        pattern = self.find_entry.get()
        if not pattern:
            return
        pos = "1.0"
        while True:
            idx = self.editor.search(pattern, pos, stopindex="end", nocase=True)
            if not idx:
                break
            end = "%s+%dc" % (idx, len(pattern))
            self.editor.tag_add("find", idx, end)
            pos = end

    def find_next(self, backwards=False):
        pattern = self.find_entry.get()
        if not pattern:
            return
        start = self.editor.index("insert")
        if backwards:
            idx = self.editor.search(pattern, start, stopindex="1.0", backwards=True, nocase=True)
            if not idx:
                idx = self.editor.search(pattern, "end", stopindex="1.0", backwards=True, nocase=True)
        else:
            idx = self.editor.search(pattern, start, stopindex="end", nocase=True)
            if not idx:
                idx = self.editor.search(pattern, "1.0", stopindex="end", nocase=True)
        if idx:
            end = "%s+%dc" % (idx, len(pattern))
            self.editor.tag_remove("sel", "1.0", "end")
            self.editor.tag_add("sel", idx, end)
            self.editor.mark_set("insert", idx)
            self.editor.see(idx)

    def replace_one(self):
        pattern = self.find_entry.get()
        if not pattern:
            return
        ranges = self.editor.tag_ranges("sel")
        if ranges:
            self.editor.replace(ranges[0], ranges[1], self.replace_entry.get())
        self.find_next()

    def replace_all(self):
        pattern = self.find_entry.get()
        if not pattern:
            return
        replacement = self.replace_entry.get()
        count = 0
        pos = "1.0"
        while True:
            idx = self.editor.search(pattern, pos, stopindex="end", nocase=True)
            if not idx:
                break
            end = "%s+%dc" % (idx, len(pattern))
            self.editor.replace(idx, end, replacement)
            pos = "%s+%dc" % (idx, len(replacement))
            count += 1
        self.append("[查找] 替换了 %d 处\n" % count, "info")

    def _build_panel(self):
        self.panel = tk.Frame(self.root, bg=C_BG, height=190)
        self.panel.grid(row=2, column=0, sticky="ew")
        self.panel.grid_propagate(False)
        self.panel.columnconfigure(0, weight=1)
        self.panel.rowconfigure(1, weight=1)

        head = tk.Frame(self.panel, bg=C_TITLE, height=30)
        head.grid(row=0, column=0, sticky="ew")
        head.pack_propagate(False)
        self.panel_tab_output = tk.Label(head, text="输出", bg=C_TITLE, fg="#ffffff", font=UI, padx=14)
        self.panel_tab_output.pack(side="left", fill="y")
        self.panel_tab_output.bind("<Button-1>", lambda e: self.show_panel_tab("output"))
        self.panel_tab_problems = tk.Label(head, text="问题", bg=C_TITLE, fg=C_FG_DIM, font=UI, padx=14)
        self.panel_tab_problems.pack(side="left", fill="y")
        self.panel_tab_problems.bind("<Button-1>", lambda e: self.show_panel_tab("problems"))
        self.stdin_entry = tk.Entry(head, width=24, bg=C_INPUT, fg=C_FG, insertbackground=C_FG, relief="flat", bd=0, highlightthickness=0, font=UI, state="disabled")
        self.stdin_entry.pack(side="right", padx=(0, 8), pady=4)
        self.stdin_entry.bind("<Return>", lambda e: self.send_stdin())
        send = tk.Button(head, text="发送输入", command=self.send_stdin, bg=C_TITLE, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=8, font=UI, cursor="hand2")
        send.pack(side="right", pady=4)
        clear = tk.Button(head, text="清空", command=self.clear_output, bg=C_TITLE, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=10, font=UI, cursor="hand2")
        clear.pack(side="right", padx=(0, 6))
        close = tk.Button(head, text="×", command=self.toggle_panel, bg=C_TITLE, fg=C_FG_DIM, activebackground=C_HOVER, activeforeground="#ffffff", relief="flat", bd=0, padx=10, font=UI, cursor="hand2")
        close.pack(side="right")

        body = tk.Frame(self.panel, bg=C_BG)
        body.grid(row=1, column=0, sticky="nsew")
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)

        self.output = tk.Text(
            body,
            font=MONO,
            wrap="word",
            bg=C_BG,
            fg="#d4d4d4",
            insertbackground="#d4d4d4",
            relief="flat",
            bd=0,
            padx=12,
            pady=8,
            state="disabled",
        )
        self.output.grid(row=0, column=0, sticky="nsew")
        self.problems = tk.Text(
            body,
            font=MONO,
            wrap="word",
            bg=C_BG,
            fg="#d4d4d4",
            insertbackground="#d4d4d4",
            relief="flat",
            bd=0,
            padx=12,
            pady=8,
            state="disabled",
        )
        self.problems.grid(row=0, column=0, sticky="nsew")
        self.problems.grid_remove()
        obar = ttk.Scrollbar(body, orient="vertical", command=self.output.yview)
        obar.grid(row=0, column=1, sticky="ns")
        self.output.configure(yscrollcommand=obar.set)
        for panel in (self.output, self.problems):
            panel.tag_configure("cmd", foreground="#569cd6")
            panel.tag_configure("out", foreground="#d4d4d4")
            panel.tag_configure("err", foreground="#f48771")
            panel.tag_configure("ok", foreground="#89d185")
            panel.tag_configure("info", foreground="#9cdcfe")
            panel.tag_configure("fail", foreground="#f48771")

    def show_panel_tab(self, name):
        if name == "output":
            self.problems.grid_remove()
            self.output.grid()
            self.panel_tab_output.configure(fg="#ffffff")
            self.panel_tab_problems.configure(fg=C_FG_DIM)
        else:
            self.output.grid_remove()
            self.problems.grid()
            self.panel_tab_output.configure(fg=C_FG_DIM)
            self.panel_tab_problems.configure(fg="#ffffff")

    def _build_statusbar(self):
        bar = tk.Frame(self.root, bg=C_STATUS, height=26)
        bar.grid(row=3, column=0, sticky="ew")
        bar.pack_propagate(False)
        self.status_left = tk.Label(bar, text="就绪", bg=C_STATUS, fg="#ffffff", font=UI, padx=10)
        self.status_left.pack(side="left")
        self.cursor_label = tk.Label(bar, text="Ln 1, Col 1", bg=C_STATUS, fg="#ffffff", font=UI, padx=10)
        self.cursor_label.pack(side="left")
        self.progress = ttk.Progressbar(bar, style="Status.Horizontal.TProgressbar", length=170, mode="determinate")
        self.status_right = tk.Label(bar, text="", bg=C_STATUS, fg="#ffffff", font=UI, padx=10)
        self.status_right.pack(side="right")

    def _bind_keys(self):
        self.root.bind("<Control-n>", lambda e: self.action_new())
        self.root.bind("<Control-o>", lambda e: self.action_open())
        self.root.bind("<Control-s>", lambda e: self.action_save())
        self.root.bind("<Control-f>", lambda e: self.show_find())
        self.root.bind("<Control-z>", lambda e: self._undo())
        self.root.bind("<Control-y>", lambda e: self._redo())
        self.root.bind("<F5>", lambda e: self.action_run("build_run"))
        self.root.bind("<F6>", lambda e: self.action_run("run"))
        self.root.bind("<Control-grave>", lambda e: self.toggle_panel())

    def _undo(self):
        try:
            self.editor.edit_undo()
        except Exception:
            pass

    def _redo(self):
        try:
            self.editor.edit_redo()
        except Exception:
            pass

    def _select_all(self):
        self.editor.tag_add("sel", "1.0", "end-1c")
        self.editor.mark_set("insert", "1.0")
        return "break"

    def current_lang(self):
        label = self.lang_combo.get()
        for item_label, key, ext in LANG_DEFS:
            if item_label == label:
                return key
        return "python"

    def current_runtime(self):
        try:
            idx = self.version_combo.current()
        except Exception:
            return None
        if 0 <= idx < len(self.rts):
            return self.rts[idx]
        return None

    def _on_lang_change(self, event=None):
        self.auto_detect_var.set(False)
        self.refresh_versions()

    def refresh_versions(self):
        lang = self.current_lang()
        self.rts = []
        self.version_combo["values"] = ("检测中…",)
        self.version_combo.set("检测中…")
        self._update_status()
        threading.Thread(target=self._detect_worker, args=(lang,), daemon=True).start()

    def _detect_worker(self, lang):
        try:
            rts = yizhan.detect_lang(lang)
        except Exception:
            gui_log("detect error:\n" + traceback.format_exc())
            rts = []
        self.queue.put(("runtimes", lang, rts))

    def _apply_runtimes(self, lang, rts):
        if lang != self.current_lang():
            return
        self.rts = rts
        values = [rt.version for rt in rts]
        self.version_combo["values"] = values
        if not values:
            self.version_combo.set("未安装")
            try:
                self.install_btn.pack(fill="x", padx=8, pady=(2, 0), before=self.lang_row)
            except Exception:
                self.install_btn.pack(fill="x", padx=8, pady=(2, 0))
            self._update_status()
            return
        try:
            self.install_btn.pack_forget()
        except Exception:
            pass
        idx = 0
        active = yizhan.effective_active().get(lang)
        if active:
            for i, rt in enumerate(rts):
                if yizhan.norm(rt.exe) == yizhan.norm(active):
                    idx = i
        self.version_combo.current(idx)
        self._update_status()

    def _update_status(self):
        rt = self.current_runtime()
        if rt is None:
            self.status_right.configure(text="未安装运行时 · 点左侧红色按钮")
            return
        self.status_right.configure(text="%s    UTF-8    %s" % (rt.label(), "管理员" if yizhan.is_admin() else "非管理员"))

    def _update_cursor(self, event=None):
        try:
            line, col = self.editor.index("insert").split(".")
            self.cursor_label.configure(text="Ln %s, Col %s" % (line, col))
            self.editor.tag_remove("current", "1.0", "end")
            self.editor.tag_add("current", line + ".0", line + ".end")
        except Exception:
            pass

    def _load_lang(self, lang, load_example=False):
        label = LANG_BY_KEY[lang][0]
        self.lang_combo.set(label)
        if load_example:
            name, code = EXAMPLES[lang]
            self._loading = True
            self.editor.delete("1.0", "end")
            self.editor.insert("1.0", code)
            self.editor.edit_reset()
            self.editor.edit_modified(False)
            self._loading = False
            self.dirty = False
            self.path = None
            if self.tabs:
                tab = self.tabs[self.active]
                tab.name = name
                tab.path = None
                tab.lang = lang
                tab.content = code
                tab.dirty = False
        self.refresh_versions()
        self._redraw_linenums()
        self._schedule_highlight()
        self._update_cursor()
        self._update_title()

    def load_example(self, lang):
        self._load_lang(lang, load_example=True)
        tab = self.tabs[self.active]
        tab.name = EXAMPLES[lang][0]
        tab.path = None
        tab.lang = lang
        tab.content = EXAMPLES[lang][1]
        tab.dirty = False
        tab.cursor = "1.0"
        tab.scroll = 0.0
        self._update_title()
        self.append("\n[示例] 已载入 %s 示例\n" % LANG_BY_KEY[lang][0], "info")

    def sync_active_tab(self):
        if not self.tabs:
            return
        tab = self.tabs[self.active]
        tab.content = self.editor.get("1.0", "end-1c")
        tab.dirty = self.dirty
        tab.lang = self.current_lang()
        tab.cursor = self.editor.index("insert")
        tab.scroll = self.editor.yview()[0]

    def _apply_tab(self, index):
        self.active = index
        tab = self.tabs[index]
        self._loading = True
        self.editor.delete("1.0", "end")
        self.editor.insert("1.0", tab.content)
        self.editor.edit_reset()
        self.editor.edit_modified(False)
        self._loading = False
        self.path = tab.path
        self.dirty = tab.dirty
        self._load_lang(tab.lang, load_example=False)
        try:
            self.editor.mark_set("insert", tab.cursor)
            self.editor.yview_moveto(tab.scroll)
        except Exception:
            pass
        self._update_title()
        self._schedule_highlight()
        self._update_cursor()

    def load_tab(self, index):
        if index == self.active or not (0 <= index < len(self.tabs)):
            return
        self.sync_active_tab()
        self._apply_tab(index)

    def close_tab(self, index):
        if not (0 <= index < len(self.tabs)):
            return
        if index != self.active:
            self.sync_active_tab()
            self._apply_tab(index)
        if not self._confirm_discard():
            return
        self.tabs.pop(index)
        if not self.tabs:
            self.tabs.append(Tab())
        self.active = min(index, len(self.tabs) - 1)
        self._apply_tab(self.active)

    def _render_tabs(self):
        for widget in self.tab_container.winfo_children():
            widget.destroy()
        for index, tab in enumerate(self.tabs):
            active = index == self.active
            bg = C_TAB_ACTIVE if active else C_TAB
            frame = tk.Frame(self.tab_container, bg=bg)
            frame.pack(side="left", fill="y")
            label = tk.Label(frame, text=tab.name + (" ●" if tab.dirty else ""), bg=bg, fg="#ffffff" if active else C_FG_DIM, font=UI, padx=10)
            label.pack(side="left", fill="y")
            label.bind("<Button-1>", lambda e, idx=index: self.load_tab(idx))
            close = tk.Label(frame, text="×", bg=bg, fg=C_FG_DIM, font=UI, padx=6)
            close.pack(side="left", fill="y")
            close.bind("<Button-1>", lambda e, idx=index: self.close_tab(idx))
            close.bind("<Enter>", lambda e, w=close: w.configure(fg="#ffffff"))
            close.bind("<Leave>", lambda e, w=close: w.configure(fg=C_FG_DIM))

    def _update_title(self):
        tab = self.tabs[self.active] if self.tabs else None
        name = tab.name if tab else "未命名"
        star = " ●" if self.dirty else ""
        self.root.title("%s%s - %s" % (name, star, APP_TITLE))
        try:
            self.title_label.configure(text="%s%s - %s" % (name, star, APP_TITLE))
        except Exception:
            pass
        self._render_tabs()

    def _on_modified(self, event=None):
        if self._loading:
            return
        try:
            if self.editor.edit_modified():
                first = not self.dirty
                self.dirty = True
                if self.tabs:
                    self.tabs[self.active].dirty = True
                self.editor.edit_modified(False)
                if first:
                    self._update_title()
                self._schedule_highlight()
                self._schedule_background()
                self._schedule_detect()
        except Exception:
            pass

    def _schedule_highlight(self):
        if self._highlight_job:
            self.root.after_cancel(self._highlight_job)
        self._highlight_job = self.root.after(220, self._highlight)

    def _highlight(self):
        self._highlight_job = None
        try:
            code = self.editor.get("1.0", "end-1c")
            for tag in ("kw", "str", "com", "num", "fun", "const", "type", "op"):
                self.editor.tag_remove(tag, "1.0", "end")
            if not code.strip():
                return
            segment = code[:60000]
            lang = self.current_lang()
            for match in re.finditer(r"[+\-*/%=<>!&|^~]+", segment):
                self.editor.tag_add("op", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            for match in re.finditer(r"\b\d+(?:\.\d+)?\b", segment):
                self.editor.tag_add("num", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            for match in re.finditer(r"\b[A-Z][A-Za-z0-9_]*\b", segment):
                self.editor.tag_add("type", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            for match in re.finditer(r"\b(?:true|false|null|None|True|False)\b", segment):
                self.editor.tag_add("const", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            words = KEYWORDS.get(lang, [])
            if words:
                pattern = r"\b(?:" + "|".join(re.escape(word) for word in words) + r")\b"
                for match in re.finditer(pattern, segment):
                    self.editor.tag_add("kw", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            for match in re.finditer(r"\b([A-Za-z_]\w*)\s*\(", segment):
                name = match.group(1)
                if name in words or name in ("if", "for", "while", "switch", "catch", "return", "sizeof"):
                    continue
                start = match.start(1)
                self.editor.tag_add("fun", "1.0+%dc" % start, "1.0+%dc" % (start + len(name)))
            for pattern in (r'"(?:[^"\\\n]|\\.)*"', r"'(?:[^'\\\n]|\\.)*'"):
                for match in re.finditer(pattern, segment):
                    self.editor.tag_add("str", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
            comment = r"#[^\n]*" if lang in ("python", "powershell") else r"//[^\n]*"
            for match in re.finditer(comment, segment):
                self.editor.tag_add("com", "1.0+%dc" % match.start(), "1.0+%dc" % match.end())
        except Exception:
            gui_log("highlight error:\n" + traceback.format_exc())

    def _schedule_detect(self):
        if self.busy or not self.auto_detect_var.get():
            return
        if self._detect_job:
            self.root.after_cancel(self._detect_job)
        self._detect_job = self.root.after(800, self._auto_detect)

    def _auto_detect(self):
        self._detect_job = None
        if self.busy or not self.auto_detect_var.get():
            return
        if time.time() - self._last_auto < 2:
            return
        code = self.editor.get("1.0", "end-1c")
        lang, score = detect_lang_score(code)
        if not lang or score < 2 or lang == self.current_lang():
            return
        self._last_auto = time.time()
        self._load_lang(lang, load_example=False)
        self.append("[识别] 代码特征匹配 %s（%d 项），已自动切换语言\n" % (LANG_BY_KEY[lang][0], score), "info")
        self.status_left.configure(text="已识别 %s" % LANG_BY_KEY[lang][0])

    def _redraw_linenums(self):
        try:
            self.linenums.delete("all")
            index = self.editor.index("@0,0")
            while True:
                dline = self.editor.dlineinfo(index)
                if dline is None:
                    break
                y = dline[1]
                number = str(index).split(".")[0]
                self.linenums.create_text(42, y + 2, anchor="ne", text=number, font=MONO, fill="#858585")
                nxt = self.editor.index("%s + 1 line" % index)
                if nxt == index:
                    break
                index = nxt
        except Exception:
            pass

    def _yscroll(self, *args):
        self.editor.yview(*args)
        self._redraw_linenums()

    def _on_yscroll(self, first, last):
        self.vbar.set(first, last)
        self._redraw_linenums()

    def _scrollbar(self, parent, orient, command):
        return tk.Scrollbar(parent, orient=orient, command=command)

    def append(self, text, tag="out"):
        self.output.configure(state="normal")
        self.output.insert("end", text, tag)
        self.output.see("end")
        self.output.configure(state="disabled")

    def append_problem(self, text, tag="info"):
        self.problems.configure(state="normal")
        self.problems.insert("end", text + "\n", tag)
        self.problems.see("end")
        self.problems.configure(state="disabled")
        if tag in ("fail", "err"):
            self.show_panel_tab("problems")

    def clear_output(self):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.configure(state="disabled")
        self.problems.configure(state="normal")
        self.problems.delete("1.0", "end")
        self.problems.configure(state="disabled")

    def show_panel(self):
        if not self.panel_visible:
            self.panel.grid()
            self.panel_visible = True

    def toggle_panel(self):
        if self.panel_visible:
            self.panel.grid_remove()
            self.panel_visible = False
        else:
            self.panel.grid()
            self.panel_visible = True

    def toggle_sidebar(self):
        if self.sidebar_visible:
            self.sidebar.grid_remove()
            self.sidebar_visible = False
        else:
            self.sidebar.grid()
            self.sidebar_visible = True

    def _set_busy(self, busy):
        self.busy = busy
        normal = "normal" if not busy else "disabled"
        for button in (self.btn_run, self.btn_compile):
            button.configure(state=normal)
        self.btn_stop.configure(state="normal" if busy else "disabled")
        if busy:
            self.run_started = time.time()
            self.status_left.configure(text="运行中…")
        else:
            self.run_started = None
            self.phase = "idle"
            self.status_left.configure(text="就绪")

    def _tick(self):
        if self.busy and self.run_started:
            self.status_left.configure(text="运行中… %.1fs" % (time.time() - self.run_started))
        self.root.after(250, self._tick)

    def refresh_files(self):
        self.file_paths = []
        lines = []
        try:
            self.workdir.mkdir(parents=True, exist_ok=True)
        except Exception:
            gui_log("refresh_files error:\n" + traceback.format_exc())
        self._collect_files(self.workdir, 0, lines)
        self.file_list.configure(state="normal")
        self.file_list.delete("1.0", "end")
        self.file_list.insert("1.0", "\n".join(lines))
        self.file_list.configure(state="disabled")
        self.folder_label.configure(text=str(self.workdir))

    def _collect_files(self, folder, depth, lines):
        try:
            entries = sorted(folder.iterdir(), key=lambda p: (p.is_dir() is False, p.name.lower()))
        except Exception:
            return
        for entry in entries:
            if entry.name.startswith("."):
                continue
            indent = "   " * depth
            if entry.is_dir():
                mark = "▾" if entry in self.expanded else "▸"
                lines.append(indent + mark + "  " + entry.name)
                self.file_paths.append(entry)
                if entry in self.expanded:
                    self._collect_files(entry, depth + 1, lines)
            elif entry.suffix.lower() in CODE_EXTS:
                lines.append(indent + "   ◆ " + entry.name)
                self.file_paths.append(entry)

    def _on_file_click(self, event):
        index = self.file_list.index("@%d,%d" % (event.x, event.y))
        line = int(index.split(".")[0]) - 1
        if not (0 <= line < len(self.file_paths)):
            return
        path = self.file_paths[line]
        if path.is_dir():
            if path in self.expanded:
                self.expanded.discard(path)
            else:
                self.expanded.add(path)
            self.refresh_files()
            return
        if not self._confirm_discard():
            return
        self.open_path(path)

    def _on_file_right_click(self, event):
        index = self.file_list.index("@%d,%d" % (event.x, event.y))
        line = int(index.split(".")[0]) - 1
        self._context_path = self.file_paths[line] if 0 <= line < len(self.file_paths) else self.workdir
        menu = tk.Menu(self.root, tearoff=0, bg=C_TITLE, fg=C_FG, activebackground=C_ACCENT, activeforeground="#ffffff")
        if self._context_path.is_dir():
            menu.add_command(label="新建文件", command=self._new_file)
            menu.add_command(label="新建文件夹", command=self._new_folder)
        menu.add_command(label="重命名", command=self._rename_path)
        menu.add_command(label="删除", command=self._delete_path)
        menu.add_separator()
        menu.add_command(label="刷新", command=self.refresh_files)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()

    def _new_file(self):
        name = simpledialog.askstring("新建文件", "文件名（含扩展名）:", parent=self.root)
        if not name:
            return
        base = self._context_path if self._context_path and self._context_path.is_dir() else self.workdir
        path = base / name
        try:
            path.write_text("", encoding="utf-8")
            self.expanded.add(base)
            self.refresh_files()
            self.open_path(path)
        except Exception as exc:
            messagebox.showerror("新建失败", str(exc), parent=self.root)

    def _new_folder(self):
        name = simpledialog.askstring("新建文件夹", "文件夹名:", parent=self.root)
        if not name:
            return
        base = self._context_path if self._context_path and self._context_path.is_dir() else self.workdir
        try:
            (base / name).mkdir(parents=True, exist_ok=True)
            self.expanded.add(base)
            self.refresh_files()
        except Exception as exc:
            messagebox.showerror("新建失败", str(exc), parent=self.root)

    def _rename_path(self):
        if not self._context_path or self._context_path == self.workdir:
            return
        new_name = simpledialog.askstring("重命名", "新名称:", initialvalue=self._context_path.name, parent=self.root)
        if not new_name:
            return
        try:
            target = self._context_path.with_name(new_name)
            self._context_path.rename(target)
            if self._context_path in self.expanded:
                self.expanded.discard(self._context_path)
                self.expanded.add(target)
            self.refresh_files()
        except Exception as exc:
            messagebox.showerror("重命名失败", str(exc), parent=self.root)

    def _delete_path(self):
        if not self._context_path or self._context_path == self.workdir:
            return
        if not messagebox.askyesno("删除", "确定删除 %s？" % self._context_path.name, parent=self.root):
            return
        try:
            if self._context_path.is_dir():
                shutil.rmtree(self._context_path)
            else:
                self._context_path.unlink()
            self.expanded.discard(self._context_path)
            self.refresh_files()
        except Exception as exc:
            messagebox.showerror("删除失败", str(exc), parent=self.root)

    def apply_font_size(self, size=None):
        size = size or load_gui_config().get("font_size", 9)
        try:
            self.editor.configure(font=("Consolas", size))
            small = max(size - 1, 8)
            self.output.configure(font=("Consolas", small))
            self.problems.configure(font=("Consolas", small))
        except Exception:
            pass

    def _save_session(self):
        config = load_gui_config()
        config["session"] = [str(tab.path) for tab in self.tabs if tab.path]
        config["session_active"] = self.active
        save_gui_config(config)

    def _on_close(self):
        if not self._confirm_discard():
            return
        self._save_session()
        try:
            (DRAFT_DIR / "index.json").unlink(missing_ok=True)
            for item in DRAFT_DIR.glob("tab_*.txt"):
                item.unlink(missing_ok=True)
        except Exception:
            pass
        self.root.destroy()

    def _autosave(self):
        try:
            DRAFT_DIR.mkdir(parents=True, exist_ok=True)
            drafts = []
            for index, tab in enumerate(self.tabs):
                if not tab.dirty:
                    continue
                content = self.editor.get("1.0", "end-1c") if index == self.active else tab.content
                name = "tab_%d.txt" % index
                (DRAFT_DIR / name).write_text(content, encoding="utf-8")
                drafts.append({"path": str(tab.path) if tab.path else "", "name": tab.name, "lang": tab.lang, "file": name})
            (DRAFT_DIR / "index.json").write_text(json.dumps(drafts, ensure_ascii=False), encoding="utf-8")
        except Exception:
            gui_log("autosave error:\n" + traceback.format_exc())
        self.root.after(30000, self._autosave)

    def _restore_drafts(self):
        try:
            index_path = DRAFT_DIR / "index.json"
            if not index_path.is_file():
                return
            drafts = json.loads(index_path.read_text(encoding="utf-8"))
        except Exception:
            return
        if not drafts:
            return
        if not messagebox.askyesno("草稿恢复", "发现 %d 个未保存的草稿，要恢复吗？" % len(drafts), parent=self.root):
            return
        for item in drafts:
            try:
                content = (DRAFT_DIR / item["file"]).read_text(encoding="utf-8")
            except Exception:
                continue
            path = Path(item["path"]) if item.get("path") else None
            tab = Tab(item.get("name", "未命名"), path, item.get("lang", "python"))
            tab.content = content
            tab.dirty = True
            self.tabs.append(tab)
            self._apply_tab(len(self.tabs) - 1)
            self.append("[草稿] 已恢复 %s\n" % tab.name, "info")

    def _restore_session(self):
        config = load_gui_config()
        paths = config.get("session") or []
        restored = 0
        for raw in paths[:12]:
            path = Path(raw)
            if path.is_file():
                self.open_path(path)
                restored += 1
        if restored:
            index = min(int(config.get("session_active", 0)), len(self.tabs) - 1)
            self.load_tab(index)
            self.append("[会话] 已恢复 %d 个标签\n" % restored, "info")

    def action_open_folder(self):
        picked = filedialog.askdirectory(parent=self.root, initialdir=str(self.workdir), title="打开文件夹")
        if picked:
            self.workdir = Path(picked)
            self.refresh_files()
        picked = filedialog.askdirectory(parent=self.root, initialdir=str(self.workdir), title="打开文件夹")
        if picked:
            self.workdir = Path(picked)
            self.refresh_files()

    def _confirm_discard(self):
        if not self.dirty:
            return True
        answer = messagebox.askyesnocancel("未保存", "当前代码还没保存，要保存吗？", parent=self.root)
        if answer is None:
            return False
        if answer:
            return self.action_save() is not None
        return True

    def action_new(self):
        if not self._confirm_discard():
            return
        self.sync_active_tab()
        lang = self.current_lang()
        current = self.tabs[self.active]
        if current.path is None and not current.content.strip():
            self.tabs[self.active] = Tab("未命名", None, lang)
            index = self.active
        else:
            self.tabs.append(Tab("未命名", None, lang))
            index = len(self.tabs) - 1
        self._apply_tab(index)
        self.clear_output()

    def action_open(self):
        picked = filedialog.askopenfilename(
            parent=self.root,
            title="打开代码文件",
            initialdir=str(self.workdir),
            filetypes=[
                ("代码文件", "*.py *.java *.c *.cpp *.cs *.js *.ts *.go *.rs *.ps1 *.sh *.php *.md *.json *.txt"),
                ("所有文件", "*.*"),
            ],
        )
        if picked:
            self.open_path(Path(picked))

    def _read_text(self, path):
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            return raw.decode("utf-8-sig")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return raw.decode("gbk")
            except UnicodeDecodeError:
                return raw.decode("utf-8", "replace")

    def open_path(self, path):
        path = Path(path)
        for index, tab in enumerate(self.tabs):
            if tab.path and os.path.normcase(str(tab.path)) == os.path.normcase(str(path)):
                self.load_tab(index)
                return
        try:
            text = self._read_text(path)
        except Exception as exc:
            messagebox.showerror("打开失败", str(exc), parent=self.root)
            return
        lang = LANG_BY_EXT.get(path.suffix.lower(), "python")
        self.sync_active_tab()
        current = self.tabs[self.active]
        if current.path is None and not current.content.strip():
            tab = current
            index = self.active
        else:
            tab = Tab(path.name, path, lang)
            self.tabs.append(tab)
            index = len(self.tabs) - 1
        tab.path = path
        tab.name = path.name
        tab.lang = lang
        tab.content = text
        tab.dirty = False
        tab.cursor = "1.0"
        tab.scroll = 0.0
        self._apply_tab(index)
        self.append("\n[打开] %s\n" % path, "info")

    def action_save(self):
        if self.path is None:
            return self.action_save_as()
        text = self.editor.get("1.0", "end-1c")
        try:
            self._write_file(self.path, text)
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self.root)
            return None
        self.dirty = False
        tab = self.tabs[self.active]
        tab.path = self.path
        tab.name = self.path.name
        tab.dirty = False
        tab.content = text
        self._update_title()
        self.refresh_files()
        self.append("\n[保存] %s\n" % self.path, "info")
        return self.path

    def action_save_as(self):
        lang = self.current_lang()
        label, ext = LANG_BY_KEY[lang]
        name = self.path.name if self.path else EXAMPLES[lang][0]
        picked = filedialog.asksaveasfilename(
            parent=self.root,
            title="保存代码",
            initialdir=str(self.workdir),
            initialfile=name,
            defaultextension=ext,
            filetypes=[(label, "*" + ext), ("所有文件", "*.*")],
        )
        if not picked:
            return None
        path = Path(picked)
        text = self.editor.get("1.0", "end-1c")
        try:
            self._write_file(path, text)
        except Exception as exc:
            messagebox.showerror("保存失败", str(exc), parent=self.root)
            return None
        self.path = path
        self.dirty = False
        tab = self.tabs[self.active]
        tab.path = path
        tab.name = path.name
        tab.lang = lang
        tab.dirty = False
        tab.content = text
        self._update_title()
        self.refresh_files()
        return path

    def _write_file(self, path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix.lower() == ".ps1":
            with open(path, "w", encoding="utf-8-sig", newline="\n") as f:
                f.write(text)
        else:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)

    def _temp_root(self):
        candidates = []
        try:
            candidates.append(yizhan.HOME / "temp")
        except Exception:
            pass
        try:
            candidates.append(Path(sys.executable).resolve().parent / "temp")
        except Exception:
            pass
        local = os.environ.get("LOCALAPPDATA")
        if local:
            candidates.append(Path(local) / "yizhan-temp")
        for root in candidates:
            try:
                root.mkdir(parents=True, exist_ok=True)
                probe = root / (".probe-" + str(os.getpid()))
                with open(probe, "w", encoding="utf-8") as f:
                    f.write("ok")
                try:
                    probe.unlink()
                except Exception:
                    pass
                gui_log("temp root ok: %s" % root)
                return root
            except Exception as exc:
                gui_log("temp root fail: %s -> %r" % (root, exc))
        raise RuntimeError("没有可写的临时目录")

    def prepare_run_file(self, lang, code):
        temp_root = self._temp_root()
        gui_log("prepare start root=%s" % temp_root)
        run_dir = Path(tempfile.mkdtemp(prefix="run-", dir=str(temp_root)))
        gui_log("prepare mkdtemp %s" % run_dir)
        if lang == "java":
            name = (self._java_class(code) or "Main") + ".java"
        else:
            name = EXAMPLES[lang][0]
            if self.path is not None:
                suffix = LANG_BY_KEY[lang][1]
                if self.path.name.lower().endswith(suffix):
                    name = self.path.name
        target = run_dir / name
        self._write_file(target, code)
        gui_log("prepare done %s" % target)
        return target

    def _cleanup_async(self):
        try:
            roots = [yizhan.HOME / "temp"]
            try:
                roots.append(Path(sys.executable).resolve().parent / "temp")
            except Exception:
                pass
            for root in roots:
                if not root.is_dir():
                    continue
                dirs = sorted(
                    [p for p in root.iterdir() if p.is_dir() and p.name.startswith("run-")],
                    key=lambda p: p.stat().st_mtime,
                )
                for old in dirs[:-40]:
                    shutil.rmtree(old, ignore_errors=True)
        except Exception:
            gui_log("cleanup error:\n" + traceback.format_exc())

    def _java_class(self, code):
        match = re.search(r"public\s+(?:final\s+|abstract\s+)?class\s+(\w+)", code)
        if match:
            return match.group(1)
        match = re.search(r"\bclass\s+(\w+)", code)
        if match:
            return match.group(1)
        return "Main"

    def action_run(self, mode):
        if self.busy:
            return
        lang = self.current_lang()
        rt = self.current_runtime()
        if rt is None:
            self.action_install()
            return
        code = self.editor.get("1.0", "end-1c")
        guess = self._guess_lang(code)
        self._set_busy(True)
        self.clear_output()
        self.show_panel()
        self.append("=" * 78 + "\n", "info")
        self.append("语言  %s\n" % rt.label(), "info")
        self.append("热运行 使用编辑器当前内容，不保存原文件\n", "info")
        self.append("动作  %s\n" % {"compile": "编译", "run": "运行", "build_run": "编译并运行"}[mode], "info")
        if guess and guess != lang:
            self.append("[提示] 这段代码看起来是 %s，当前语言是 %s；可以点左侧「语言」下拉切换后再运行\n" % (LANG_BY_KEY[guess][0], LANG_BY_KEY[lang][0]), "fail")
        self.append("=" * 78 + "\n", "info")
        self.append("准备临时文件…\n", "info")
        gui_log("action_run mode=%s lang=%s" % (mode, lang))
        threading.Thread(target=self._worker_run, args=(mode, lang, rt, code), daemon=True).start()
        self.root.after(8000, self._watchdog)

    def _watchdog(self):
        if self.busy and self.phase == "prepare":
            self.append("[提示] 准备临时文件超过 8 秒，可能被杀毒软件扫描或磁盘占用；可以点 ■ 停止\n", "fail")
            gui_log("watchdog: prepare stuck")

    def _guess_lang(self, code):
        lang, score = detect_lang_score(code)
        return lang if score >= 2 else None

    def _verify(self, lang, rt, path, code):
        self.queue.put(("problem", "info", "[验证] 语言 %s，运行时 %s" % (LANG_BY_KEY[lang][0], rt.label())))
        guessed, score = detect_lang_score(code)
        if guessed and score >= 2:
            self.queue.put(("problem", "info", "[识别] 代码特征匹配 %s（%d 项）" % (LANG_BY_KEY[guessed][0], score)))
        try:
            if lang == "python":
                return self._verify_cmd([rt.exe, "-m", "py_compile", str(path)], "Python 语法检查")
            if lang == "node":
                return self._verify_cmd([rt.exe, "--check", str(path)], "JavaScript 语法检查")
            if lang == "typescript":
                return self._verify_cmd([rt.exe, "--noEmit", str(path)], "TypeScript 类型检查")
            if lang == "php":
                return self._verify_cmd([rt.exe, "-l", str(path)], "PHP 语法检查")
            if lang == "bash":
                return self._verify_cmd(["wsl.exe", "-e", "bash", "-n", yizhan.win_to_wsl(path)], "Bash 语法检查")
            if lang == "rust":
                return self._verify_cmd([rt.exe, "--emit=metadata", "-o", os.devnull, str(path)], "Rust 编译检查")
            self.queue.put(("problem", "ok", "[验证] 语法交给编译器检查"))
            return True
        except Exception:
            self.queue.put(("problem", "fail", "[验证异常] " + traceback.format_exc()))
            return False

    def _verify_cmd(self, argv, label):
        code_rc, stdout, stderr = yizhan.run_capture(argv, timeout=60)
        if code_rc != 0:
            self.queue.put(("problem", "fail", "[验证失败] " + label))
            self.queue.put(("problem", "err", (stderr or stdout).strip()))
            return False
        self.queue.put(("problem", "ok", "[验证通过] " + label))
        return True

    def _worker_run(self, mode, lang, rt, code):
        self.phase = "prepare"
        try:
            path = self.prepare_run_file(lang, code)
            self.queue.put(("line", "info", "临时文件  " + str(path)))
            gui_log("run file: %s" % path)
            self.phase = "run"
            if not self._verify(lang, rt, path, code):
                self.queue.put(("line", "fail", "验证没通过，已停止运行（看「问题」面板）"))
                return
            if mode == "compile":
                self._do_compile(lang, rt, path, code, run_after=False)
            elif mode == "run":
                if lang in COMPILED_LANGS:
                    self._do_compile(lang, rt, path, code, run_after=True)
                else:
                    self._do_exec(lang, rt, path)
            else:
                if lang in COMPILED_LANGS:
                    self._do_compile(lang, rt, path, code, run_after=True)
                else:
                    self.queue.put(("line", "info", "%s 是解释型语言，不需要编译，直接运行" % LANG_BY_KEY[lang][0]))
                    self._do_exec(lang, rt, path)
        except Exception:
            text = traceback.format_exc()
            gui_log("worker error:\n" + text)
            self.queue.put(("line", "fail", "内部错误:\n" + text))
        finally:
            self.phase = "done"
            self.queue.put(("done", 0, 0))

    def _do_compile(self, lang, rt, path, code, run_after):
        if lang == "java":
            ok, run_argv = self._compile_java(rt, path, code)
        elif lang in ("c", "cpp", "rust", "go"):
            ok, run_argv = self._compile_native(lang, rt, path)
        elif lang == "typescript":
            ok, run_argv = self._compile_typescript(rt, path)
        elif lang == "csharp":
            self.queue.put(("line", "fail", "C# 单文件运行需要 .NET 项目或 dotnet-script；本机 dotnet 可用，但暂不支持一键编译"))
            return
        else:
            self.queue.put(("line", "info", "%s 是解释型语言，不需要编译" % LANG_BY_KEY[lang][0]))
            ok, run_argv = True, None
        if not ok:
            self.queue.put(("line", "fail", "编译失败，没有运行"))
            return
        if run_after and run_argv:
            self._spawn(run_argv, path.parent)

    def _compile_java(self, rt, path, code):
        javac = Path(rt.exe).with_name("javac.exe")
        if not javac.is_file():
            self.queue.put(("line", "fail", "这个 JDK 没有 javac: " + str(javac)))
            return False, None
        outdir = path.parent / "classes"
        outdir.mkdir(parents=True, exist_ok=True)
        cls = path.stem
        argv = [str(javac), "-encoding", "UTF-8", "-d", str(outdir), str(path)]
        self.queue.put(("cmd", 0, yizhan.fmt_cmd(argv)))
        code_rc, stdout, stderr = yizhan.run_capture(argv, timeout=180)
        self._emit_capture(stdout, stderr)
        self.queue.put(("line", "ok" if code_rc == 0 else "fail", "[编译%s] 退出码 %s" % ("成功" if code_rc == 0 else "失败", code_rc)))
        run_argv = [
            rt.exe,
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-Dstderr.encoding=UTF-8",
            "-cp",
            str(outdir),
            cls,
        ]
        return code_rc == 0, run_argv

    def _compile_native(self, lang, rt, path):
        base = path.parent
        if lang == "rust":
            exe = base / "prog.exe"
            argv = [rt.exe, "-O", "-o", str(exe), str(path)]
            run_argv = [str(exe)]
        elif lang == "go":
            exe = base / "prog.exe"
            argv = [rt.exe, "build", "-o", str(exe), str(path)]
            run_argv = [str(exe)]
        elif rt.extra.get("mode") == "wsl":
            out = "/tmp/" + base.name + "_prog"
            src = yizhan.win_to_wsl(path)
            compiler = "g++" if lang == "cpp" else "gcc"
            argv = ["wsl.exe", "-e", "bash", "-lc", "%s -O2 -o %s '%s'" % (compiler, out, src)]
            run_argv = ["wsl.exe", "-e", out]
        else:
            exe = base / "prog.exe"
            argv = [rt.exe, "-O2", "-o", str(exe), str(path)]
            run_argv = [str(exe)]
        self.queue.put(("cmd", 0, yizhan.fmt_cmd(argv)))
        code_rc, stdout, stderr = yizhan.run_capture(argv, timeout=180)
        self._emit_capture(stdout, stderr)
        self.queue.put(("line", "ok" if code_rc == 0 else "fail", "[编译%s] 退出码 %s" % ("成功" if code_rc == 0 else "失败", code_rc)))
        return code_rc == 0, run_argv

    def _compile_typescript(self, rt, path):
        outdir = path.parent / "js"
        outdir.mkdir(parents=True, exist_ok=True)
        argv = [rt.exe, "--target", "ES2020", "--module", "commonjs", "--outDir", str(outdir), str(path)]
        self.queue.put(("cmd", 0, yizhan.fmt_cmd(argv)))
        code_rc, stdout, stderr = yizhan.run_capture(argv, timeout=120)
        self._emit_capture(stdout, stderr)
        self.queue.put(("line", "ok" if code_rc == 0 else "fail", "[编译%s] 退出码 %s" % ("成功" if code_rc == 0 else "失败", code_rc)))
        nodes = yizhan.detect_lang("node")
        if not nodes:
            self.queue.put(("line", "fail", "没有找到 node，无法运行 TypeScript 编译产物"))
            return False, None
        js = outdir / (path.stem + ".js")
        return code_rc == 0, [nodes[0].exe, str(js)]

    def _emit_capture(self, stdout, stderr):
        if stdout.strip():
            for line in stdout.rstrip().splitlines():
                self.queue.put(("line", "out", line))
        if stderr.strip():
            for line in stderr.rstrip().splitlines():
                self.queue.put(("line", "err", line))

    def _do_exec(self, lang, rt, path):
        if lang == "python":
            argv = [rt.exe, "-X", "utf8", str(path)]
        elif lang == "node":
            argv = [rt.exe, str(path)]
        elif lang == "powershell":
            argv = [rt.exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(path)]
        elif lang == "php":
            argv = [rt.exe, str(path)]
        elif lang == "bash":
            argv = ["wsl.exe", "-e", "bash", yizhan.win_to_wsl(path)]
        else:
            self.queue.put(("line", "fail", "不知道怎么运行: " + lang))
            return
        self._spawn(argv, path.parent)

    def send_stdin(self):
        text = self.stdin_entry.get()
        if self.proc is None or self.proc.stdin is None:
            self.append("[输入] 当前没有运行中的程序\n", "info")
            return
        try:
            self.proc.stdin.write((text + "\n").encode("utf-8", "replace"))
            self.proc.stdin.flush()
            self.append(text, "out")
        except Exception:
            self.append("[输入] 写入失败（程序可能已结束）\n", "fail")
            self.stdin_entry.configure(state="disabled")
        self.stdin_entry.delete(0, "end")

    def _spawn(self, argv, cwd):
        self.queue.put(("cmd", 0, yizhan.fmt_cmd(argv)))
        env = os.environ.copy()
        env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONLEGACYWINDOWSSTDIO": "0"})
        try:
            self.proc = subprocess.Popen(
                argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=str(cwd),
                env=env,
                creationflags=CREATE_FLAGS,
            )
        except Exception:
            self.queue.put(("line", "fail", "启动失败:\n" + traceback.format_exc()))
            return
        try:
            self.stdin_entry.configure(state="normal")
            self.stdin_entry.focus_set()
        except Exception:
            pass
        pumps = [
            threading.Thread(target=self._pump, args=(self.proc.stdout, "out"), daemon=True),
            threading.Thread(target=self._pump, args=(self.proc.stderr, "err"), daemon=True),
        ]
        for thread in pumps:
            thread.start()
        started = time.time()
        try:
            code_rc = self.proc.wait(timeout=300)
        except subprocess.TimeoutExpired:
            self._kill_tree()
            code_rc = -1
            self.queue.put(("line", "fail", "运行超过 300 秒，已终止进程"))
        for thread in pumps:
            thread.join(timeout=1)
        self.queue.put(("exit", code_rc, time.time() - started))

    def _pump(self, pipe, tag):
        try:
            for raw in iter(pipe.readline, b""):
                text = yizhan.smart_decode(raw).rstrip("\r\n")
                if text:
                    self.queue.put(("line", tag, text))
        except Exception:
            pass

    def _kill_tree(self):
        proc = self.proc
        if not proc or proc.poll() is not None:
            return
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=8,
                    creationflags=CREATE_FLAGS,
                )
            else:
                proc.kill()
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    def action_stop(self):
        if self.proc and self.proc.poll() is None:
            self._kill_tree()
            self.append("\n[已停止]\n", "fail")

    def action_check(self):
        rt = self.current_runtime()
        if rt is None:
            self.action_install()
            return
        self.show_panel()
        self.append("\n[自检] %s %s\n" % (rt.label(), rt.version), "info")
        threading.Thread(target=self._check_worker, args=(rt,), daemon=True).start()

    def _check_worker(self, rt):
        try:
            result = yizhan.selftest_one(rt, deep=False, timeout=12)
            for check in result["checks"]:
                tag = "ok" if check["ok"] else "fail"
                self.queue.put(("line", tag, "%s %s (%dms) %s" % ("OK  " if check["ok"] else "FAIL", check["name"], check["ms"], check.get("detail", ""))))
        except Exception:
            self.queue.put(("line", "fail", "自检出错:\n" + traceback.format_exc()))

    def action_bridge(self):
        BridgeDialog(self)

    def open_settings(self):
        SettingsDialog(self)

    def show_welcome(self):
        WelcomeDialog(self)

    def apply_display(self, mode=None):
        mode = mode or load_gui_config().get("display", "window")
        try:
            if mode == "fullscreen":
                self.root.attributes("-fullscreen", True)
            elif mode == "maximized":
                self.root.attributes("-fullscreen", False)
                self.root.state("normal")
                self.root.state("zoomed")
            else:
                self.root.attributes("-fullscreen", False)
                self.root.state("normal")
                width, height = 1600, 920
                screen_w = self.root.winfo_screenwidth()
                screen_h = self.root.winfo_screenheight()
                x = max(0, (screen_w - width) // 2)
                y = max(0, (screen_h - height) // 2)
                self.root.geometry("%dx%d+%d+%d" % (width, height, x, y))
        except Exception:
            gui_log("apply display error:\n" + traceback.format_exc())
        self.root.after(400, self._apply_background_image)

    def action_install(self):
        lang = self.current_lang()
        label = LANG_BY_KEY[lang][0]
        if lang == "csharp":
            messagebox.showinfo("C#", "本机已找到 dotnet；C# 单文件运行需要 .NET 项目或 dotnet-script，暂不支持一键安装。", parent=self.root)
            return
        if lang in ("java", "powershell", "bash"):
            messagebox.showinfo("安装 " + label, "这个语言本机已经可用，不需要安装。", parent=self.root)
            return
        if lang in INSTALL_CONFIG:
            DownloadDialog(self, lang)
            return
        messagebox.showinfo("安装 " + label, "这个语言没有自动安装项。", parent=self.root)

    def start_download(self, lang, version):
        if self.downloading:
            return
        self.downloading = True
        self.show_panel()
        self.append("\n[下载] %s %s\n" % (LANG_BY_KEY[lang][0], version), "info")
        self.progress["value"] = 0
        self.progress.pack(side="left", padx=8)
        self.status_left.configure(text="准备下载…")
        threading.Thread(target=self._download_worker, args=(lang, version), daemon=True).start()

    def _download_worker(self, lang, version):
        try:
            urls = yizhan.mirror_urls(lang, version, "auto")
            target = yizhan.RUNTIME_ROOT / lang / version
            zip_path = yizhan.HOME / "downloads" / ("%s-%s.zip" % (lang, version))
            ok = False
            errors = []
            for url in urls:
                try:
                    self.queue.put(("line", "cmd", "下载 " + url))
                    self._download_file(url, zip_path)
                    ok = True
                    break
                except Exception as exc:
                    errors.append("%s -> %s" % (url, exc))
                    self.queue.put(("line", "err", "镜像失败: " + str(exc)))
            if not ok:
                self.queue.put(("line", "fail", "所有镜像都下载失败:\n" + "\n".join(errors)))
                self.queue.put(("download_done", False, lang))
                return
            yizhan.extract_zip(zip_path, target)
            yizhan.flatten_single_dir(target)
            bin_path = target / ("python.exe" if lang == "python" else "node.exe")
            code_rc, text, ver = yizhan.probe_version(str(bin_path))
            if code_rc != 0 or not ver:
                raise RuntimeError("安装后验证失败: " + text[:200])
            self.queue.put(("line", "ok", "安装完成: %s %s" % (LANG_BY_KEY[lang][0], ver)))
            self.queue.put(("download_done", True, lang))
        except Exception:
            self.queue.put(("line", "fail", "下载/安装失败:\n" + traceback.format_exc()))
            self.queue.put(("download_done", False, lang))

    def _download_file(self, url, dest):
        req = urllib.request.Request(url, headers={"User-Agent": "yizhan/0.1"})
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        with urllib.request.urlopen(req, timeout=90) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            got = 0
            with open(tmp, "wb") as f:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    got += len(chunk)
                    pct = int(got * 100 / total) if total else 0
                    self.queue.put(("progress", pct, "%.1f / %.1f MB" % (got / 1048576, total / 1048576)))
        tmp.replace(dest)

    def action_open_log(self):
        try:
            os.startfile(str(yizhan.LOG_DIR / "gui.log"))
        except Exception:
            messagebox.showinfo("日志", str(yizhan.LOG_DIR / "gui.log"), parent=self.root)

    def set_background(self, path=None):
        if not path:
            picked = filedialog.askopenfilename(parent=self.root, title="选择背景图片", filetypes=[("图片", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("所有文件", "*.*")])
            if not picked:
                return
            path = picked
        self.bg_path = path
        self._apply_background_image()
        config = load_gui_config()
        config["background"] = path
        save_gui_config(config)
        self.append("[背景] 已设置 %s\n" % path, "info")

    def clear_background(self):
        self.bg_path = None
        config = load_gui_config()
        config.pop("background", None)
        save_gui_config(config)
        if self._bg_job:
            self.root.after_cancel(self._bg_job)
            self._bg_job = None
        try:
            for tag in self.editor.tag_names():
                if tag.startswith("bgline_"):
                    self.editor.tag_delete(tag)
        except Exception:
            pass

    def _schedule_background(self):
        if not self.bg_path:
            return
        if self._bg_job:
            self.root.after_cancel(self._bg_job)
        self._bg_job = self.root.after(600, self._apply_background_image)

    def _apply_background_image(self):
        self._bg_job = None
        if not self.bg_path:
            return
        try:
            from PIL import Image, ImageOps

            lines = int(self.editor.index("end-1c").split(".")[0])
            if lines < 1:
                return
            width = max(self.editor.winfo_width(), 400)
            height = max(self.editor.winfo_height(), 300)
            image = Image.open(self.bg_path).convert("RGB")
            image = ImageOps.fit(image, (width, height), Image.LANCZOS)
            dark = image.point(lambda v: int(v * 0.3))
            strip = dark.resize((1, lines), Image.BILINEAR)
            for index in range(lines):
                r, g, b = strip.getpixel((0, index))
                color = "#%02x%02x%02x" % (r, g, b)
                tag = "bgline_%d" % index
                self.editor.tag_configure(tag, background=color)
                self.editor.tag_add(tag, "%d.0" % (index + 1), "%d.0" % (index + 2))
        except Exception:
            gui_log("background error:\n" + traceback.format_exc())

    def action_about(self):
        messagebox.showinfo(
            "关于译站",
            "译站 %s\n\n跨语言编译运行工作台 + AI 助手\n12 种语言 · 多标签 · 查找替换 · 一键安装环境\nPython / Java / C / C++ / C# / JavaScript / TypeScript / Go / Rust / PowerShell / Bash / PHP" % yizhan.VERSION,
            parent=self.root,
        )

    def _poll(self):
        try:
            while True:
                item = self.queue.get_nowait()
                kind = item[0]
                if kind == "line":
                    self.append(item[2] + "\n", item[1])
                elif kind == "cmd":
                    self.append("\n> " + item[2] + "\n", "cmd")
                elif kind == "exit":
                    code = item[1]
                    elapsed = item[2]
                    tag = "ok" if code == 0 else "fail"
                    self.append("[退出码 %s]  %.2fs\n" % (code, elapsed), tag)
                    if code == 0:
                        self.append("[完成]\n", "ok")
                    try:
                        self.stdin_entry.configure(state="disabled")
                    except Exception:
                        pass
                elif kind == "runtimes":
                    self._apply_runtimes(item[1], item[2])
                elif kind == "problem":
                    self.append_problem(item[2], item[1])
                elif kind == "progress":
                    try:
                        self.progress["value"] = item[1]
                    except Exception:
                        pass
                    self.status_left.configure(text="下载 %d%%  %s" % (item[1], item[2]))
                elif kind == "download_done":
                    self.downloading = False
                    try:
                        self.progress.pack_forget()
                    except Exception:
                        pass
                    self.status_left.configure(text="就绪")
                    if item[1]:
                        self.append("[完成] 运行时已安装，正在刷新版本\n", "ok")
                        self.refresh_versions()
                    else:
                        self.append("[失败] 下载或安装失败\n", "fail")
                elif kind == "ai_reply":
                    reply = item[1]
                    prompt = item[2]
                    self.ai_history.append({"role": "user", "content": prompt})
                    self.ai_history.append({"role": "assistant", "content": reply})
                    self.ai_append("AI：" + reply, "ai")
                    self.ai_status.configure(text="")
                    self.ai_send_btn.configure(state="normal")
                elif kind == "ai_error":
                    self.ai_append(item[1], "err")
                    self.ai_status.configure(text="")
                    self.ai_send_btn.configure(state="normal")
                elif kind == "done":
                    self.phase = "idle"
                    self._set_busy(False)
                    self.proc = None
                    self._redraw_linenums()
        except queue.Empty:
            pass
        except Exception:
            gui_log("poll error:\n" + traceback.format_exc())
        finally:
            self.root.after(40, self._poll)


def main():
    enable_dpi()
    if not single_instance_activate():
        sys.exit(0)
    yizhan.ensure_home()
    WORKSPACE.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")
    gui_log("=== start home=%s exe=%s temp=%s cwd=%s ===" % (yizhan.HOME, sys.executable, tempfile.gettempdir(), os.getcwd()))
    ensure_admin_choice()
    root = tk.Tk()
    enable_dark_titlebar(root)
    try:
        icon = tk.PhotoImage(data=ICON_B64)
        root.iconphoto(True, icon)
        root._icon = icon
    except Exception:
        pass
    try:
        root.tk.call("tk", "scaling", 1.5)
    except Exception:
        pass
    app = App(root)
    bg_path = load_gui_config().get("background")
    if bg_path:
        root.after(800, lambda: app.set_background(bg_path))
    if load_gui_config().get("show_welcome", True):
        root.after(900, app.show_welcome)
    app.apply_display()
    root.update_idletasks()
    if os.environ.get("YIZHAN_AUTORUN") == "1":
        def autorun():
            if app.rts and app.current_runtime() is not None:
                app.action_run("run")
            else:
                root.after(500, autorun)

        root.after(1500, autorun)
    try:
        root.mainloop()
    finally:
        gui_log("=== exit ===")


if __name__ == "__main__":
    main()
