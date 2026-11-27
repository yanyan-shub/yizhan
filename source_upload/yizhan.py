import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

APP = "译站"
VERSION = "0.1.0"
PROTO = "yizhan/1"
DEFAULT_TIMEOUT = 20.0
SUPPORTED = ["python", "java", "node", "c", "powershell"]
LANGS = ["python", "java", "c", "cpp", "csharp", "node", "typescript", "go", "rust", "powershell", "bash", "php"]
LABELS = {
    "python": "Python",
    "java": "Java/JVM",
    "c": "C",
    "cpp": "C++",
    "csharp": "C#",
    "node": "JavaScript",
    "typescript": "TypeScript",
    "go": "Go",
    "rust": "Rust",
    "powershell": "PowerShell",
    "bash": "Bash",
    "php": "PHP",
    "dotnet": ".NET",
}
HOME = Path(os.environ.get("YIZHAN_HOME") or (Path.home() / ".yizhan")).expanduser()
CONFIG_PATH = HOME / "config.json"
BRIDGE_ROOT = HOME / "bridges"
RUNTIME_ROOT = HOME / "runtimes"
LOG_DIR = HOME / "logs"
SRC_BRIDGES = Path(__file__).resolve().parent / "bridges"
CREATE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
WIN = os.name == "nt"

PYTHON_VERSIONS = ["3.13.5", "3.12.10", "3.11.9", "3.10.11"]
NODE_VERSIONS = ["22.14.0", "20.19.0", "18.20.8"]


def setup_console():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    if os.environ.get("YIZHAN_UTF8") == "1" and WIN:
        try:
            os.system("chcp 65001 >nul")
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def out(text=""):
    try:
        print(text, flush=True)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "utf-8"
        sys.stdout.buffer.write((text + "\n").encode(enc, "replace"))
        sys.stdout.flush()


def smart_decode(data):
    if isinstance(data, str):
        return data
    if not data:
        return ""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        try:
            return data.decode("utf-16")
        except UnicodeDecodeError:
            pass
    if len(data) >= 4 and data.count(b"\x00") > len(data) // 4:
        try:
            return data.decode("utf-16-le")
        except UnicodeDecodeError:
            pass
    for enc in ("utf-8", "gbk", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def run_capture(argv, timeout=10, env=None, cwd=None, input_bytes=None):
    full_env = os.environ.copy()
    full_env["PYTHONUTF8"] = "1"
    full_env["PYTHONIOENCODING"] = "utf-8"
    if env:
        full_env.update(env)
    try:
        p = subprocess.run(
            argv,
            input=input_bytes,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            env=full_env,
            cwd=cwd,
            creationflags=CREATE_FLAGS,
        )
        return p.returncode, smart_decode(p.stdout), smart_decode(p.stderr)
    except FileNotFoundError:
        return 127, "", "找不到命令: " + str(argv[0])
    except PermissionError as exc:
        return 126, "", "没有执行权限: " + str(exc)
    except subprocess.TimeoutExpired:
        return 124, "", "执行超时（%.1fs）: %s" % (timeout, fmt_cmd(argv))
    except OSError as exc:
        return 125, "", str(exc)


def which_all(name):
    if not name:
        return []
    exts = [".exe", ".cmd", ".bat", ""] if WIN else ["", ".exe"]
    found = []
    seen = set()
    for d in os.environ.get("PATH", "").split(os.pathsep):
        d = d.strip().strip('"')
        if not d:
            continue
        for ext in exts:
            p = Path(d) / (name + ext)
            try:
                if not p.is_file():
                    continue
            except OSError:
                continue
            key = norm(p)
            if key in seen:
                continue
            seen.add(key)
            found.append(str(p))
    return found


def norm(p):
    return os.path.normcase(os.path.normpath(str(p)))


def abs_norm(p):
    return norm(os.path.abspath(str(p)))


def parse_version(text):
    if not text:
        return ""
    m = re.search(r"(\d+\.\d+(?:\.\d+)?(?:\.\d+)?)", text)
    return m.group(1) if m else ""


def version_key(text):
    nums = re.findall(r"\d+", text or "")
    return tuple(int(x) for x in nums[:4]) + (0,) * (4 - min(len(nums), 4))


def disp_width(text):
    w = 0
    for ch in text:
        w += 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
    return w


def pad(text, width):
    text = str(text)
    return text + " " * max(0, width - disp_width(text))


def truncate(text, width):
    text = str(text)
    if width <= 0:
        return ""
    if disp_width(text) <= width:
        return text
    result = ""
    used = 0
    for ch in text:
        cw = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if used + cw > width - 1:
            break
        result += ch
        used += cw
    return result + "…"


def fmt_cmd(argv):
    if WIN:
        return subprocess.list2cmdline([str(a) for a in argv])
    return " ".join(shlex.quote(str(a)) for a in argv)


def is_admin():
    if not WIN:
        return os.geteuid() == 0
    try:
        import ctypes

        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def load_json(path, default):
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def ensure_home():
    for d in (HOME, BRIDGE_ROOT, RUNTIME_ROOT, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def project_config_path(start=None):
    cur = Path(start or os.getcwd()).resolve()
    for _ in range(12):
        p = cur / ".yizhan.json"
        if p.is_file():
            return p
        if cur.parent == cur:
            break
        cur = cur.parent
    return None


class Runtime:
    def __init__(self, lang, version, exe, source="", extra=None):
        self.lang = lang
        self.version = version or "unknown"
        self.exe = exe
        self.source = source
        self.extra = extra or {}

    def key(self):
        return norm(self.exe)

    def to_dict(self):
        return {
            "lang": self.lang,
            "version": self.version,
            "exe": self.exe,
            "source": self.source,
            "extra": self.extra,
        }

    def label(self):
        return "%s %s" % (LABELS.get(self.lang, self.lang), self.version)


class BridgeError(Exception):
    def __init__(self, message, command=None, exit_code=None, stderr="", hint=None):
        super().__init__(message)
        self.message = message
        self.command = command
        self.exit_code = exit_code
        self.stderr = stderr
        self.hint = hint


class BridgeTimeout(BridgeError):
    pass


class BridgeCrash(BridgeError):
    pass


class BridgeProtocolError(BridgeError):
    pass


def probe_version(exe, args=("--version",), timeout=6):
    code, stdout, stderr = run_capture([exe, *args], timeout)
    text = (stdout + "\n" + stderr).strip()
    return code, text, parse_version(text)


def stdin_is_tty():
    try:
        return bool(sys.stdin and sys.stdin.isatty())
    except Exception:
        return False


def detect_python():
    cands = [sys.executable] if Path(sys.executable).name.lower().startswith("python") else []
    code, stdout, _ = run_capture(["py", "-0p"], 6)
    if code == 0:
        for line in stdout.splitlines():
            m = re.match(r"\s*-V:(\S+)\s+\*?\s*([A-Za-z]:\\.*?\.exe)\s*$", line)
            if m:
                cands.append(m.group(2))
    cands += which_all("python") + which_all("python3")
    for pat in (
        r"C:\Python*\python.exe",
        r"C:\Program Files\Python*\python.exe",
        r"C:\Users\*\AppData\Local\Programs\Python\Python*\python.exe",
        r"D:\Python*\python.exe",
        
        
        str(RUNTIME_ROOT / "python" / "*" / "python.exe"),
    ):
        cands += glob.glob(pat)
    rts = []
    seen = set()
    for exe in cands:
        try:
            if not Path(exe).is_file():
                continue
        except OSError:
            continue
        low = str(exe).lower()
        if "windowsapps" in low:
            continue
        key = abs_norm(exe)
        if key in seen:
            continue
        seen.add(key)
        code, text, ver = probe_version(exe)
        if code != 0 or not ver:
            continue
        if abs_norm(exe) == abs_norm(sys.executable):
            source = "current"
        elif norm(RUNTIME_ROOT) in norm(exe):
            source = "installed"
        elif "\\py" == low[-3:] or code == 0 and "py" in low:
            source = "py"
        else:
            source = "PATH" if any(norm(Path(d) / "python.exe") in key for d in []) else "scan"
        rts.append(Runtime("python", ver, str(exe), source))
    return rts


JAVA_GLOBS = [
    r"C:\Program Files\Java\*\bin\java.exe",
    r"C:\Program Files\Eclipse Adoptium\*\bin\java.exe",
    r"C:\Program Files\Microsoft\jdk*\bin\java.exe",
    r"C:\Program Files\Amazon Corretto\*\bin\java.exe",
    r"C:\Program Files\BellSoft\*\bin\java.exe",
    r"D:\soft\Java\*\bin\java.exe",
    r"D:\Java\*\bin\java.exe",
    
    str(RUNTIME_ROOT / "java" / "*" / "bin" / "java.exe"),
]


def detect_java():
    cands = which_all("java")
    jh = os.environ.get("JAVA_HOME")
    if jh:
        cands.append(str(Path(jh) / "bin" / "java.exe"))
    for pat in JAVA_GLOBS:
        cands += glob.glob(pat)
    rts = []
    seen = set()
    for exe in cands:
        if not Path(exe).is_file():
            continue
        key = abs_norm(exe)
        if key in seen:
            continue
        seen.add(key)
        code, text, ver = probe_version(exe, ("-version",))
        if code != 0 or not ver:
            continue
        source = "installed" if norm(RUNTIME_ROOT) in norm(exe) else ("PATH" if norm(Path(exe).parent) in [norm(Path(p).parent) for p in which_all("java")] else "scan")
        rts.append(Runtime("java", ver, str(exe), source))
    return rts


def detect_node():
    cands = which_all("node")
    for pat in (
        r"C:\Program Files\nodejs\node.exe",
        
        
        
        r"C:\Users\*\AppData\Roaming\nvm\v*\node.exe",
        r"C:\Program Files\nodejs\node.exe",
        str(RUNTIME_ROOT / "node" / "*" / "node.exe"),
    ):
        cands += glob.glob(pat)
    rts = []
    seen = set()
    for exe in cands:
        if not Path(exe).is_file():
            continue
        key = abs_norm(exe)
        if key in seen:
            continue
        seen.add(key)
        code, text, ver = probe_version(exe)
        if code != 0 or not ver:
            continue
        source = "installed" if norm(RUNTIME_ROOT) in norm(exe) else ("PATH" if any(norm(e) == norm(exe) for e in which_all("node")) else "scan")
        rts.append(Runtime("node", ver, str(exe), source))
    return rts


def detect_wsl():
    script = (
        "echo KERNEL=$(uname -r); "
        "echo GCC=$(command -v gcc); "
        "echo GCCV=$(gcc --version 2>/dev/null | head -1); "
        "echo GXX=$(command -v g++); "
        "echo GXXV=$(g++ --version 2>/dev/null | head -1)"
    )
    code, stdout, stderr = run_capture(["wsl.exe", "-e", "bash", "-lc", script], 20)
    if code != 0:
        return None
    data = {}
    for line in stdout.splitlines():
        line = line.strip()
        if "=" in line:
            key, value = line.split("=", 1)
            data[key.strip()] = value.strip()
    if not data.get("KERNEL"):
        return None
    return {
        "kernel": data.get("KERNEL", ""),
        "gcc": data.get("GCC", ""),
        "gccVersion": parse_version(data.get("GCCV", "")),
        "gxx": data.get("GXX", ""),
        "gxxVersion": parse_version(data.get("GXXV", "")),
    }


def detect_c(wsl):
    rts = []
    for name in ("gcc", "clang"):
        for exe in which_all(name):
            code, text, ver = probe_version(exe)
            if code == 0 and ver:
                rts.append(Runtime("c", ver, exe, "PATH", {"mode": "native", "cc": name, "engine": name}))
    if WIN:
        for exe in which_all("cl"):
            code, text, ver = probe_version(exe)
            if code == 0 and ver:
                rts.append(Runtime("c", ver, exe, "PATH", {"mode": "native", "cc": "cl", "engine": "cl"}))
    if wsl and wsl.get("gcc"):
        rts.append(Runtime("c", wsl.get("gccVersion") or "unknown", "wsl.exe", "wsl", {"mode": "wsl", "cc": "gcc", "engine": "wsl-gcc", "kernel": wsl.get("kernel", ""), "gcc": wsl.get("gcc")}))
    return rts


def detect_powershell():
    rts = []
    for name, lang_exe in (("pwsh", "pwsh"), ("powershell", "powershell")):
        for exe in which_all(name):
            if "windowsapps" in exe.lower():
                continue
            code, text, ver = probe_version(exe, ("-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"), 10)
            if code != 0 or not ver:
                continue
            source = "PATH" if norm(exe) in [norm(p) for p in which_all(name)] else "scan"
            rts.append(Runtime("powershell", ver, exe, source, {"edition": lang_exe}))
    return rts


def detect_cpp():
    rts = []
    for name in ("g++", "clang++"):
        for exe in which_all(name):
            code, text, ver = probe_version(exe)
            if code == 0 and ver:
                rts.append(Runtime("cpp", ver, exe, "PATH", {"mode": "native", "cc": name}))
    wsl = detect_wsl()
    if wsl and wsl.get("gxx"):
        rts.append(
            Runtime(
                "cpp",
                wsl.get("gxxVersion") or "unknown",
                "wsl.exe",
                "wsl",
                {"mode": "wsl", "cc": "g++", "engine": "wsl-g++", "kernel": wsl.get("kernel", ""), "gxx": wsl.get("gxx")},
            )
        )
    return rts


def detect_csharp():
    rts = []
    for exe in which_all("dotnet"):
        code, text, ver = probe_version(exe, ("--version",), 15)
        if code == 0 and ver:
            rts.append(Runtime("csharp", ver, exe, "PATH", {"mode": "dotnet"}))
    return rts


def detect_go():
    rts = []
    for exe in which_all("go"):
        code, text, ver = probe_version(exe, ("version",))
        if code == 0 and ver:
            rts.append(Runtime("go", ver, exe, "PATH", {"mode": "native"}))
    for exe in glob.glob(str(RUNTIME_ROOT / "go" / "*" / "bin" / "go.exe")):
        code, text, ver = probe_version(exe, ("version",))
        if code == 0 and ver:
            rts.append(Runtime("go", ver, exe, "installed", {"mode": "native"}))
    return rts


def detect_rust():
    rts = []
    for exe in which_all("rustc"):
        code, text, ver = probe_version(exe)
        if code == 0 and ver:
            rts.append(Runtime("rust", ver, exe, "PATH", {"mode": "native"}))
    for exe in glob.glob(str(Path.home() / ".cargo" / "bin" / "rustc.exe")):
        code, text, ver = probe_version(exe)
        if code == 0 and ver:
            rts.append(Runtime("rust", ver, exe, "cargo", {"mode": "native"}))
    return rts


def probe_cmd(exe, args=("--version",), timeout=15):
    argv = [os.environ.get("COMSPEC", "cmd.exe"), "/c", str(exe)] + list(args)
    code, stdout, stderr = run_capture(argv, timeout)
    text = (stdout + "\n" + stderr).strip()
    return code, text, parse_version(text)


def detect_typescript():
    rts = []
    candidates = []
    for name in ("tsc", "tsc.cmd", "tsc.exe"):
        candidates.extend(which_all(name))
    for exe in glob.glob(str(RUNTIME_ROOT / "typescript" / "*" / "tsc.cmd")):
        candidates.append(exe)
    seen = set()
    for exe in candidates:
        key = norm(exe)
        if key in seen:
            continue
        seen.add(key)
        if exe.lower().endswith(".cmd") or exe.lower().endswith(".bat"):
            code, text, ver = probe_cmd(exe)
        else:
            code, text, ver = probe_version(exe)
        if code == 0 and ver:
            rts.append(Runtime("typescript", ver, exe, "PATH", {"mode": "tsc"}))
    return rts


def detect_php():
    rts = []
    for exe in which_all("php"):
        code, text, ver = probe_version(exe)
        if code == 0 and ver:
            rts.append(Runtime("php", ver, exe, "PATH", {"mode": "native"}))
    for exe in glob.glob(str(RUNTIME_ROOT / "php" / "*" / "php.exe")):
        code, text, ver = probe_version(exe)
        if code == 0 and ver:
            rts.append(Runtime("php", ver, exe, "installed", {"mode": "native"}))
    return rts


def detect_bash():
    code, stdout, stderr = run_capture(["wsl.exe", "-e", "bash", "-lc", "bash --version | head -1"], 15)
    if code != 0:
        return []
    text = (stdout + "\n" + stderr).strip()
    ver = parse_version(text)
    if not ver:
        return []
    return [Runtime("bash", ver, "wsl.exe", "wsl", {"mode": "wsl"})]


def detect_simple(lang, names):
    rts = []
    for name in names:
        for exe in which_all(name):
            if "windowsapps" in exe.lower():
                continue
            code, text, ver = probe_version(exe)
            if code == 0 and ver:
                rts.append(Runtime(lang, ver, exe, "PATH"))
    return rts


_DETECT_CACHE = {}


def detect_lang(lang):
    if lang in _DETECT_CACHE:
        return _DETECT_CACHE[lang]
    if lang == "python":
        rts = detect_python()
    elif lang == "java":
        rts = detect_java()
    elif lang == "node":
        rts = detect_node()
    elif lang == "c":
        rts = detect_c(detect_wsl())
    elif lang == "cpp":
        rts = detect_cpp()
    elif lang == "csharp":
        rts = detect_csharp()
    elif lang == "typescript":
        rts = detect_typescript()
    elif lang == "php":
        rts = detect_php()
    elif lang == "powershell":
        rts = detect_powershell()
    elif lang == "bash":
        rts = detect_bash()
    elif lang == "dotnet":
        rts = detect_simple("dotnet", ["dotnet"])
    elif lang == "go":
        rts = detect_go()
    elif lang == "rust":
        rts = detect_rust()
    else:
        rts = []
    _DETECT_CACHE[lang] = rts
    return rts


def detect_all():
    return {lang: detect_lang(lang) for lang in LANGS}


def runtime_at(lang, exe):
    if not Path(exe).is_file():
        return None
    args = ("-version",) if lang == "java" else ("--version",)
    code, text, ver = probe_version(exe, args)
    if code != 0:
        return None
    return Runtime(lang, ver or "unknown", str(exe), "config")


def load_config():
    cfg = load_json(CONFIG_PATH, {})
    if not isinstance(cfg, dict):
        cfg = {}
    cfg.setdefault("version", 1)
    cfg.setdefault("active", {})
    cfg.setdefault("timeout", DEFAULT_TIMEOUT)
    return cfg


def save_config(cfg):
    ensure_home()
    save_json(CONFIG_PATH, cfg)


def effective_active():
    active = {}
    cfg = load_config()
    for lang, exe in (cfg.get("active") or {}).items():
        if lang in SUPPORTED:
            active[lang] = exe
    proj = project_config_path()
    if proj:
        data = load_json(proj, {})
        for lang, exe in (data.get("active") or {}).items():
            if lang in SUPPORTED:
                active[lang] = exe
    return active


def choose_runtime(lang, runtimes=None):
    if lang not in LANGS:
        return None
    rts = runtimes if runtimes is not None else detect_lang(lang)
    if not rts:
        return None
    wanted = effective_active().get(lang)
    if wanted:
        for rt in rts:
            if rt.key() == norm(wanted):
                return rt
        rt = runtime_at(lang, wanted)
        if rt:
            return rt
    return rts[0]


def bridge_dir(lang):
    return BRIDGE_ROOT / lang


def ensure_bridge(lang, force=False):
    src = SRC_BRIDGES / lang
    dst = bridge_dir(lang)
    if not src.is_dir():
        raise BridgeError("缺少桥接模板: " + str(src))
    dst.mkdir(parents=True, exist_ok=True)
    for item in src.iterdir():
        if not item.is_file():
            continue
        target = dst / item.name
        needs = force or not target.is_file() or target.stat().st_mtime < item.stat().st_mtime
        if not needs:
            continue
        if item.suffix.lower() == ".ps1":
            text = item.read_text(encoding="utf-8-sig")
            with open(target, "w", encoding="utf-8-sig", newline="\n") as f:
                f.write(text)
            shutil.copystat(item, target)
        else:
            shutil.copy2(item, target)
    return dst


def win_to_wsl(path):
    p = Path(path).resolve()
    drive = p.drive.rstrip(":").lower()
    rest = str(p)[len(p.drive):].replace("\\", "/")
    return "/mnt/" + drive + rest


def build_c_bridge(rt, force=False):
    d = ensure_bridge("c")
    src = d / "bridge.c"
    if rt.extra.get("mode") == "wsl":
        cmd = ["wsl.exe", "-e", "bash", "-lc", "gcc -O2 -o /tmp/yizhan-bridge-c '" + win_to_wsl(src) + "'"]
    else:
        exe = d / "bridge.exe"
        if exe.is_file() and not force and exe.stat().st_mtime >= src.stat().st_mtime:
            return True, fmt_cmd([str(exe)]), ""
        cc = rt.exe
        cmd = [cc, "-O2", "-o", str(exe), str(src)]
    code, stdout, stderr = run_capture(cmd, 120)
    return code == 0, fmt_cmd(cmd), (stdout + "\n" + stderr).strip()


def build_launch(rt):
    lang = rt.lang
    ensure_bridge(lang)
    d = bridge_dir(lang)
    env = os.environ.copy()
    env.update({"PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "PYTHONLEGACYWINDOWSSTDIO": "0"})
    if lang == "python":
        argv = [rt.exe, "-X", "utf8", str(d / "bridge.py")]
        return argv, env, str(d)
    if lang == "java":
        ver = version_key(rt.version)
        args = [
            "-Dfile.encoding=UTF-8",
            "-Dstdout.encoding=UTF-8",
            "-Dstderr.encoding=UTF-8",
            "-Dsun.stdout.encoding=UTF-8",
            "-Dsun.stderr.encoding=UTF-8",
        ]
        if ver >= (11, 0, 0, 0):
            return [rt.exe, *args, "Bridge.java"], env, str(d)
        classes = d / "classes"
        classes.mkdir(exist_ok=True)
        javac = str(Path(rt.exe).with_name("javac.exe"))
        code, stdout, stderr = run_capture([javac, "-encoding", "UTF-8", "-d", str(classes), str(d / "Bridge.java")], 120)
        if code != 0:
            raise BridgeError(
                "Java 8 需要先编译桥，但编译失败",
                command=fmt_cmd([javac, "-encoding", "UTF-8", "-d", str(classes), str(d / "Bridge.java")]),
                exit_code=code,
                stderr=(stdout + "\n" + stderr).strip(),
                hint="改用 JDK 11+ 可直接运行源码，无需编译",
            )
        return [rt.exe, *args, "-cp", str(classes), "Bridge"], env, str(d)
    if lang == "node":
        return [rt.exe, str(d / "bridge.js")], env, str(d)
    if lang == "c":
        if rt.extra.get("mode") == "wsl":
            return ["wsl.exe", "-e", "/tmp/yizhan-bridge-c"], env, str(d)
        exe = d / "bridge.exe"
        if not exe.is_file():
            raise BridgeError(
                "C 桥还没有编译",
                command=fmt_cmd([rt.exe, "-O2", "-o", str(exe), str(d / "bridge.c")]),
                hint="先运行: yizhan bridge c --build",
            )
        return [str(exe)], env, str(d)
    if lang == "powershell":
        if rt.extra.get("edition") == "pwsh":
            return [rt.exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(d / "bridge.ps1")], env, str(d)
        return [rt.exe, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(d / "bridge.ps1")], env, str(d)
    raise BridgeError("不支持的桥接语言: " + lang)


class Bridge:
    def __init__(self, rt, timeout=None, command=None):
        self.rt = rt
        self.timeout = timeout or load_config().get("timeout") or DEFAULT_TIMEOUT
        if command:
            self.argv, self.env, self.cwd = command, os.environ.copy(), None
        else:
            self.argv, self.env, self.cwd = build_launch(rt)
        self.cmd_text = fmt_cmd(self.argv)
        self.proc = None
        self.stderr_lines = []
        self.noise = []
        self.next_id = 0
        self._stderr_thread = None
        self._lock = threading.Lock()

    def start(self):
        try:
            self.proc = subprocess.Popen(
                self.argv,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=self.env,
                cwd=self.cwd,
                creationflags=CREATE_FLAGS,
            )
        except FileNotFoundError as exc:
            raise BridgeError(
                "启动失败：找不到可执行文件",
                command=self.cmd_text,
                stderr=str(exc),
                hint="检查运行时路径是否存在，或先用 yizhan list 看可用版本",
            ) from exc
        except OSError as exc:
            raise BridgeError("启动失败", command=self.cmd_text, stderr=str(exc)) from exc
        self._stderr_thread = threading.Thread(target=self._drain_stderr, daemon=True)
        self._stderr_thread.start()
        return self

    def _drain_stderr(self):
        try:
            for line in self.proc.stderr:
                text = smart_decode(line).rstrip()
                if text:
                    self.stderr_lines.append(text)
                    if len(self.stderr_lines) > 300:
                        self.stderr_lines.pop(0)
        except Exception:
            pass

    def stderr_tail(self, n=25):
        return "\n".join(self.stderr_lines[-n:])

    def request(self, op, method=None, params=None, timeout=None):
        if not self.proc or self.proc.poll() is not None:
            raise BridgeCrash(
                "桥进程已经退出",
                command=self.cmd_text,
                exit_code=self.proc.poll() if self.proc else None,
                stderr=self.stderr_tail(),
                hint="先跑 yizhan selftest 看这个运行时能不能起来",
            )
        with self._lock:
            rid = self.next_id
            self.next_id += 1
            req = {"proto": PROTO, "id": rid, "op": op}
            if method is not None:
                req["method"] = method
            if params is not None:
                req["params"] = params
            try:
                payload = (json.dumps(req, ensure_ascii=False) + "\n").encode("utf-8")
                self.proc.stdin.write(payload)
                self.proc.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise BridgeCrash(
                    "写入请求失败，桥进程可能已经崩溃",
                    command=self.cmd_text,
                    exit_code=self.proc.poll(),
                    stderr=self.stderr_tail(),
                    hint="用 yizhan call <lang> --cmd 覆盖启动命令后重试",
                ) from exc
            return self._read_response(rid, timeout or self.timeout)

    def _readline(self, deadline, timeout):
        box = {}

        def reader():
            try:
                box["line"] = self.proc.stdout.readline()
            except Exception as exc:
                box["error"] = exc

        t = threading.Thread(target=reader, daemon=True)
        t.start()
        t.join(max(0.01, deadline - time.monotonic()))
        if t.is_alive():
            self.kill()
            raise BridgeTimeout(
                "桥在 %.1fs 内没有响应，已终止进程" % timeout,
                command=self.cmd_text,
                exit_code=None,
                stderr=self.stderr_tail(),
                hint="调大 --timeout，或用 yizhan call <lang> --method hello 先确认桥能起来",
            )
        if "error" in box:
            raise BridgeCrash("读取响应失败", command=self.cmd_text, exit_code=self.proc.poll(), stderr=str(box["error"]))
        return box.get("line") or b""

    def _read_response(self, rid, timeout):
        deadline = time.monotonic() + timeout
        attempts = 0
        while True:
            line = self._readline(deadline, timeout)
            if not line:
                try:
                    code = self.proc.wait(timeout=2)
                except Exception:
                    code = self.proc.poll()
                raise BridgeCrash(
                    "桥进程没有返回就走了（退出码 %s）" % code,
                    command=self.cmd_text,
                    exit_code=code,
                    stderr=self.stderr_tail(),
                    hint="看上面的 stderr；修好后 yizhan selftest 重新验证",
                )
            text = smart_decode(line).strip()
            try:
                resp = json.loads(text)
                break
            except json.JSONDecodeError:
                self.noise.append(text)
                if len(self.noise) > 20:
                    self.noise.pop(0)
                attempts += 1
                if attempts >= 6:
                    raise BridgeProtocolError(
                        "桥连续输出非 JSON 内容: " + truncate(text, 120),
                        command=self.cmd_text,
                        stderr=self.stderr_tail(),
                        hint="stdout 被日志污染了；协议要求一行一个 JSON",
                    )
        if not isinstance(resp, dict):
            raise BridgeProtocolError("响应不是 JSON 对象: " + truncate(text, 120), command=self.cmd_text)
        if resp.get("proto") != PROTO:
            raise BridgeProtocolError(
                "协议版本不符: 期望 %s，实际 %r" % (PROTO, resp.get("proto")),
                command=self.cmd_text,
                hint="桥模板和本程序版本不一致，运行 yizhan bridge <lang> 重新生成",
            )
        if resp.get("id") != rid:
            raise BridgeProtocolError(
                "响应 id 不匹配: 期望 %r，实际 %r" % (rid, resp.get("id")),
                command=self.cmd_text,
            )
        return resp

    def kill(self):
        proc = self.proc
        if not proc:
            return
        if proc.poll() is None:
            try:
                if WIN:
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
        try:
            proc.wait(timeout=3)
        except Exception:
            pass

    def close(self):
        if not self.proc:
            return
        if self.proc.poll() is None:
            try:
                self.request("bye", timeout=2)
            except Exception:
                pass
            try:
                self.proc.stdin.close()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=2)
            except Exception:
                self.kill()
        if self._stderr_thread:
            self._stderr_thread.join(timeout=1)

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        self.close()
        return False


def render_error(exc, save=True):
    out("")
    out("[失败] " + exc.message)
    if exc.command:
        out("  原始命令: " + exc.command)
    if exc.exit_code is not None:
        out("  退出码: %s" % exc.exit_code)
    if exc.stderr:
        out("  stderr 尾部:")
        for line in exc.stderr.strip().splitlines()[-20:]:
            out("    " + line)
    if exc.hint:
        out("  提示: " + exc.hint)
    if save:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            save_json(
                LOG_DIR / "last-error.json",
                {
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "message": exc.message,
                    "command": exc.command,
                    "exitCode": exc.exit_code,
                    "stderr": exc.stderr,
                    "hint": exc.hint,
                },
            )
            out("  已记录: " + str(LOG_DIR / "last-error.json"))
        except Exception:
            pass


def print_table(rows):
    widths = [12, 18, 10]
    out(pad("语言", widths[0]) + pad("版本", widths[1]) + pad("来源", widths[2]) + "可执行文件")
    out("-" * 78)
    for lang, ver, source, exe, mark in rows:
        out(pad(LABELS.get(lang, lang), widths[0]) + pad(ver, widths[1]) + pad(source, widths[2]) + truncate(exe, 34) + ("  " + mark if mark else ""))


def cmd_list(args):
    ensure_home()
    active = effective_active()
    if getattr(args, "json", False):
        payload = {"active": active, "runtimes": {}}
        for lang in LANGS:
            payload["runtimes"][lang] = [rt.to_dict() for rt in detect_lang(lang)]
        out(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    out("%s v%s   运行时清单" % (APP, VERSION))
    out("已记住的版本用 * 标记；没有 * 时按 PATH 顺序自动选" if not active else "已记住的版本用 * 标记（yizhan use <语言> <版本> 可改）")
    out("")
    rows = []
    for lang in LANGS:
        rts = detect_lang(lang)
        if not rts:
            continue
        for rt in rts:
            mark = "*" if norm(rt.exe) == norm(active.get(lang, "")) else ""
            if not mark and lang not in active and rt is rts[0]:
                mark = "默认"
            rows.append((lang, rt.version, rt.source, rt.exe, mark))
    if not rows:
        out("一个运行时都没找到。先装一个：yizhan install python")
        return 1
    print_table(rows)
    out("")
    missing = [lang for lang in SUPPORTED if not detect_lang(lang)]
    if missing:
        out("缺少桥接运行时: " + ", ".join(LABELS.get(m, m) for m in missing))
        out("  安装: yizhan install <语言>   查看版本: yizhan versions <语言>")
    out("配置: " + str(CONFIG_PATH))
    proj = project_config_path()
    if proj:
        out("项目配置: " + str(proj))
    return 0


def cmd_versions(args):
    lang = args.lang
    if lang not in LANGS:
        out("[失败] 不认识的语言: %s（可选: %s）" % (lang, ", ".join(LANGS)))
        return 2
    rts = detect_lang(lang)
    if not rts:
        out("本机没有找到 " + lang)
        if lang in SUPPORTED:
            out("可以安装: yizhan install " + lang)
        return 1
    out("%s 本机可用版本：" % LABELS.get(lang, lang))
    for i, rt in enumerate(rts, 1):
        out("  %d) %s    %s    %s" % (i, pad(rt.version, 12), pad(rt.source, 8), rt.exe))
    out("")
    out("记住某个版本: yizhan use %s <版本或编号>" % lang)
    return 0


def cmd_use(args):
    ensure_home()
    lang = args.lang
    if lang not in SUPPORTED:
        out("[失败] 只能记住桥接语言: %s（可选: %s）" % (lang, ", ".join(SUPPORTED)))
        return 2
    rts = detect_lang(lang)
    if not rts:
        out("[失败] 本机没有 " + lang + " 运行时")
        out("  先安装: yizhan install " + lang)
        return 4
    target = None
    if args.version:
        spec = args.version.strip()
        for rt in rts:
            if rt.version == spec or rt.version.startswith(spec + "."):
                target = rt
                break
        if target is None:
            for rt in rts:
                if norm(spec) in norm(rt.exe):
                    target = rt
                    break
        if target is None and spec.isdigit():
            idx = int(spec) - 1
            if 0 <= idx < len(rts):
                target = rts[idx]
        if target is None:
            out("[失败] 没有匹配的版本: " + spec)
            out("  可用版本:")
            for i, rt in enumerate(rts, 1):
                out("    %d) %s  %s" % (i, rt.version, rt.exe))
            return 1
    else:
        out("选择 %s 的版本：" % LABELS.get(lang, lang))
        for i, rt in enumerate(rts, 1):
            out("  %d) %s    %s" % (i, pad(rt.version, 12), rt.exe))
        if not stdin_is_tty():
            out("[失败] 非交互环境请直接给版本: yizhan use %s <版本>" % lang)
            return 2
        raw = input("输入编号（回车取消）: ").strip()
        if not raw:
            return 1
        if not raw.isdigit() or not (1 <= int(raw) <= len(rts)):
            out("[失败] 编号不对: " + raw)
            return 1
        target = rts[int(raw) - 1]
    if args.project:
        proj = project_config_path() or (Path.cwd() / ".yizhan.json")
        data = load_json(proj, {})
        data.setdefault("active", {})[lang] = target.exe
        save_json(proj, data)
        out("已写入项目配置: %s" % proj)
    else:
        cfg = load_config()
        cfg.setdefault("active", {})[lang] = target.exe
        save_config(cfg)
        out("已记住: %s -> %s (%s)" % (LABELS.get(lang, lang), target.version, target.exe))
    out("下次 yizhan call %s 会使用这个版本" % lang)
    return 0


def mirror_urls(lang, version, mirror):
    if mirror and mirror.startswith("http"):
        return [mirror]
    py = "python-%s-embed-amd64.zip" % version
    node = "node-v%s-win-x64.zip" % version
    go = "go%s.windows-amd64.zip" % version
    php_arch = "vs17" if version.startswith("8.4") else "vs16"
    php = "php-%s-nts-Win32-%s-x64-latest.zip" % (version, php_arch)
    tables = {
        "python": [
            ("npmmirror", "https://registry.npmmirror.com/-/binary/python/%s/%s" % (version, py)),
            ("huawei", "https://mirrors.huaweicloud.com/python/%s/%s" % (version, py)),
            ("official", "https://www.python.org/ftp/python/%s/%s" % (version, py)),
        ],
        "node": [
            ("npmmirror", "https://registry.npmmirror.com/-/binary/node/v%s/%s" % (version, node)),
            ("huawei", "https://mirrors.huaweicloud.com/nodejs/v%s/%s" % (version, node)),
            ("official", "https://nodejs.org/dist/v%s/%s" % (version, node)),
        ],
        "go": [
            ("aliyun", "https://mirrors.aliyun.com/golang/%s" % go),
            ("official", "https://go.dev/dl/%s" % go),
        ],
        "php": [
            ("official", "https://windows.php.net/downloads/releases/latest/%s" % php),
        ],
        "rust": [
            ("aliyun", "https://mirrors.aliyun.com/rustup/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe"),
            ("tuna", "https://mirrors.tuna.tsinghua.edu.cn/rustup/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe"),
            ("ustc", "https://mirrors.ustc.edu.cn/rust-static/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe"),
            ("official", "https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe"),
        ],
    }
    entries = tables.get(lang, [])
    if mirror and mirror not in ("auto", ""):
        picked = [e for e in entries if e[0] == mirror]
        if picked:
            return [e[1] for e in picked]
    return [e[1] for e in entries]


def download_file(url, dest, timeout=90):
    req = urllib.request.Request(url, headers={"User-Agent": "yizhan/%s" % VERSION})
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        total = int(resp.headers.get("Content-Length") or 0)
        got = 0
        started = time.time()
        last_shown = -1
        with open(tmp, "wb") as f:
            while True:
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                got += len(chunk)
                pct = (got * 100 // total) if total else 0
                if sys.stdout.isatty():
                    speed = got / max(time.time() - started, 0.001) / 1024 / 1024
                    sys.stdout.write("\r    下载 %3d%%  %6.1f MB  %5.2f MB/s" % (pct, got / 1024 / 1024, speed))
                    sys.stdout.flush()
                elif pct // 20 != last_shown // 20:
                    last_shown = pct
                    out("    下载 %d%%" % pct)
    if sys.stdout.isatty():
        sys.stdout.write("\n")
        sys.stdout.flush()
    os.replace(tmp, dest)
    return dest


def extract_zip(zip_path, target):
    target = Path(target)
    target.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(target)
    entries = list(target.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        for p in list(inner.iterdir()):
            shutil.move(str(p), str(target / p.name))
        inner.rmdir()


def flatten_single_dir(root):
    root = Path(root)
    entries = list(root.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        for p in list(inner.iterdir()):
            shutil.move(str(p), str(root / p.name))
        inner.rmdir()


def install_plan(lang, version, target):
    return [
        ("语言", LABELS.get(lang, lang)),
        ("版本", version),
        ("安装目录", str(target)),
        ("安装方式", "便携解压（不改系统 PATH，不需要管理员）"),
        ("镜像", "国内镜像优先，失败自动换下一个"),
    ]


def cmd_install(args):
    ensure_home()
    lang = args.lang
    if lang not in ("python", "node"):
        hints = {
            "java": "装 JDK 11+ 后 yizhan list 会自动发现；单文件源码运行不需要编译",
            "c": "装 gcc/clang，或用本机 WSL 的 gcc（yizhan list 会显示 wsl 来源）",
            "cpp": "WSL 里 sudo apt install g++；或装 MinGW-w64 后 yizhan list 自动发现",
            "csharp": "装 .NET SDK；C# 单文件运行需要项目或 dotnet-script",
            "typescript": "npm install -g typescript（需要 node）",
            "go": "装 Go 后重启，yizhan list 会自动发现",
            "rust": "装 Rust（rustup）后重启",
            "powershell": "Windows 自带 PowerShell 5.1",
            "bash": "启用 WSL（本机通常已装）",
            "php": "装 PHP 后重启",
        }
        if lang in hints:
            out("[提示] %s 的自动下载还没有收录。" % LABELS.get(lang, lang))
            out("  " + hints[lang])
            return 2
        out("[失败] 不支持的安装目标: " + lang)
        out("  支持: python, node")
        return 2
    versions = PYTHON_VERSIONS if lang == "python" else NODE_VERSIONS
    version = args.version or versions[0]
    if version and not re.fullmatch(r"\d+\.\d+(\.\d+)?", version):
        out("[失败] 版本号格式不对: " + version)
        return 2
    if version.count(".") == 1:
        matches = [v for v in versions if v.startswith(version + ".")]
        if not matches:
            out("[失败] 镜像表里没有这个版本: " + version)
            out("  可选: " + ", ".join(versions))
            return 2
        version = matches[0]
    target = Path(args.target) if args.target else (RUNTIME_ROOT / lang / version)
    bin_name = "python.exe" if lang == "python" else "node.exe"
    bin_path = target / bin_name
    if args.system and not is_admin():
        out("[失败] --system 安装到系统目录需要管理员权限，当前不是管理员")
        out("  做法一：右键开始菜单的终端 → 以管理员身份运行，然后重跑这条命令")
        out("  做法二：去掉 --system，使用便携安装（推荐，不需要管理员）")
        return 3
    if bin_path.is_file() and not args.force:
        out("[提示] 已经装过: %s %s" % (LABELS.get(lang, lang), version))
        out("  路径: " + str(bin_path))
        cfg = load_config()
        cfg.setdefault("active", {})[lang] = str(bin_path)
        save_config(cfg)
        out("  已设为默认")
        return 0
    urls = mirror_urls(lang, version, args.mirror)
    if not urls:
        out("[失败] 没有可用的镜像")
        return 1
    out("%s v%s   安装 %s" % (APP, VERSION, LABELS.get(lang, lang)))
    for key, value in install_plan(lang, version, target):
        out("  %-8s %s" % (key, value))
    out("  镜像顺序:")
    for u in urls:
        out("    - " + u)
    if not args.yes and stdin_is_tty():
        answer = input("继续? [Y/n] ").strip().lower()
        if answer not in ("", "y", "yes"):
            out("已取消")
            return 1
    target.mkdir(parents=True, exist_ok=True)
    zip_path = HOME / "downloads" / ("%s-%s.zip" % (lang, version))
    ok = False
    errors = []
    for url in urls:
        out("")
        out("  尝试镜像: " + url)
        try:
            download_file(url, zip_path)
            ok = True
            break
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError) as exc:
            errors.append((url, str(exc)))
            out("  [失败] " + str(exc))
    if not ok:
        out("")
        out("[失败] 所有镜像都下载失败")
        for url, err in errors:
            out("  " + url)
            out("    " + err)
        out("  提示: 检查网络/代理；或用 --mirror 指定可用镜像；或手动下载 zip 后 --target 解压")
        return 1
    out("  下载完成: %.1f MB" % (zip_path.stat().st_size / 1024 / 1024))
    try:
        extract_zip(zip_path, target)
        flatten_single_dir(target)
    except Exception as exc:
        out("[失败] 解压失败: " + str(exc))
        out("  压缩包: " + str(zip_path))
        return 1
    if not bin_path.is_file():
        out("[失败] 解压后没有找到 " + bin_name)
        out("  目录: " + str(target))
        out("  请检查压缩包结构，或手动把 " + bin_name + " 放到该目录")
        return 1
    code, text, ver = probe_version(str(bin_path))
    if code != 0 or not ver:
        out("[失败] 安装后验证失败：%s --version 没跑通" % bin_name)
        out("  原始命令: " + fmt_cmd([str(bin_path), "--version"]))
        out("  退出码: %s" % code)
        out("  输出: " + truncate(text, 300))
        return 1
    save_json(
        target / ".yizhan-install.json",
        {
            "lang": lang,
            "version": version,
            "sourceUrl": url,
            "installedAt": time.strftime("%Y-%m-%d %H:%M:%S"),
            "verifyCommand": fmt_cmd([str(bin_path), "--version"]),
            "verifyOutput": truncate(text, 500),
        },
    )
    _DETECT_CACHE.pop(lang, None)
    cfg = load_config()
    cfg.setdefault("active", {})[lang] = str(bin_path)
    save_config(cfg)
    out("")
    out("[完成] %s %s 已安装并验证" % (LABELS.get(lang, lang), ver))
    out("  可执行文件: " + str(bin_path))
    out("  已设为默认版本（yizhan use %s 可切换）" % lang)
    out("  便携安装不需要改 PATH；译站用绝对路径调用，新终端里也能直接用 yizhan")
    if not args.keep_zip:
        try:
            zip_path.unlink()
        except OSError:
            pass
    return 0


def selftest_one(rt, deep=False, timeout=8):
    checks = []
    b = None
    started = time.perf_counter()
    try:
        b = Bridge(rt, timeout=timeout)
        if rt.lang == "c":
            ok, cmd, err = build_c_bridge(rt)
            if not ok:
                return {
                    "lang": rt.lang,
                    "exe": rt.exe,
                    "version": rt.version,
                    "ok": False,
                    "checks": [{"name": "编译 C 桥", "ok": False, "ms": 0, "detail": err, "command": cmd}],
                }
        b.start()
        checks.append({"name": "启动进程", "ok": True, "ms": int((time.perf_counter() - started) * 1000), "detail": ""})

        t0 = time.perf_counter()
        resp = b.request("hello")
        ms = int((time.perf_counter() - t0) * 1000)
        result = resp.get("result") or {}
        ok = bool(resp.get("ok")) and result.get("hello") == "world"
        checks.append({"name": "hello world", "ok": ok, "ms": ms, "detail": json.dumps(result, ensure_ascii=False)[:220]})

        t0 = time.perf_counter()
        text = "你好，世界"
        resp = b.request("call", "echo", {"text": text})
        ms = int((time.perf_counter() - t0) * 1000)
        back = (resp.get("result") or {}).get("text")
        ok = bool(resp.get("ok")) and back == text
        checks.append({"name": "中文往返", "ok": ok, "ms": ms, "detail": "回传: %r" % back})

        t0 = time.perf_counter()
        resp = b.request("call", "add", {"a": 19, "b": 23})
        ms = int((time.perf_counter() - t0) * 1000)
        total = (resp.get("result") or {}).get("sum")
        ok = bool(resp.get("ok")) and total == 42
        checks.append({"name": "参数计算 19+23", "ok": ok, "ms": ms, "detail": "sum=%r" % total})

        t0 = time.perf_counter()
        resp = b.request("call", "fail", {})
        ms = int((time.perf_counter() - t0) * 1000)
        message = ((resp.get("error") or {}).get("message") or "")
        ok = (not resp.get("ok")) and "故意" in message
        checks.append({"name": "错误通道", "ok": ok, "ms": ms, "detail": "message=%r" % message})

        if deep:
            t0 = time.perf_counter()
            crashed = False
            try:
                b.request("call", "crash", {}, timeout=3)
            except BridgeCrash as exc:
                crashed = exc.exit_code == 3
            ms = int((time.perf_counter() - t0) * 1000)
            checks.append({"name": "崩溃兜底 (exit 3)", "ok": crashed, "ms": ms, "detail": "捕获到进程崩溃" if crashed else "没有捕获到崩溃"})
    except BridgeError as exc:
        checks.append(
            {
                "name": "桥连接",
                "ok": False,
                "ms": int((time.perf_counter() - started) * 1000),
                "detail": exc.message,
                "command": exc.command,
                "stderr": exc.stderr,
                "hint": exc.hint,
            }
        )
    finally:
        if b:
            try:
                b.close()
            except Exception:
                pass
    return {
        "lang": rt.lang,
        "exe": rt.exe,
        "version": rt.version,
        "source": rt.source,
        "ok": all(c["ok"] for c in checks),
        "checks": checks,
    }


def selftest_timeout(rt, timeout=8):
    b = None
    try:
        b = Bridge(rt, timeout=timeout)
        b.start()
        t0 = time.perf_counter()
        try:
            b.request("call", "sleep", {"seconds": 30}, timeout=0.6)
            return {"name": "超时兜底", "ok": False, "ms": int((time.perf_counter() - t0) * 1000), "detail": "超时没有触发"}
        except BridgeTimeout:
            ms = int((time.perf_counter() - t0) * 1000)
            return {"name": "超时兜底 (0.6s)", "ok": True, "ms": ms, "detail": "已终止卡住的桥"}
    except BridgeError as exc:
        return {"name": "超时兜底", "ok": False, "ms": 0, "detail": exc.message}
    finally:
        if b:
            try:
                b.close()
            except Exception:
                pass


def pick_langs(spec):
    if not spec:
        return [lang for lang in SUPPORTED if detect_lang(lang)]
    result = []
    for chunk in spec.replace(" ", ",").split(","):
        if chunk and chunk not in result:
            result.append(chunk)
    return result


def cmd_selftest(args):
    ensure_home()
    deep = args.deep
    langs = pick_langs(args.lang)
    out("%s v%s   自检（协议 %s）" % (APP, VERSION, PROTO))
    out("超时 %.1fs   deep=%s" % (args.timeout, "on" if deep else "off"))
    out("")
    if not langs:
        out("没有可测的运行时。先装一个: yizhan install python")
        return 4
    results = []
    for idx, lang in enumerate(langs, 1):
        rt = choose_runtime(lang)
        if not rt:
            out("[%d/%d] %s  跳过：没找到运行时" % (idx, len(langs), LABELS.get(lang, lang)))
            out("      安装: yizhan install %s" % lang)
            results.append({"lang": lang, "ok": None, "checks": []})
            continue
        out("[%d/%d] %s   %s" % (idx, len(langs), pad(rt.version, 12), rt.exe))
        item = selftest_one(rt, deep=deep, timeout=args.timeout)
        if deep and item.get("ok") and not item.get("timeoutChecked"):
            extra = selftest_timeout(rt, timeout=args.timeout)
            item["checks"].append(extra)
            item["timeoutChecked"] = True
            item["ok"] = all(c["ok"] for c in item["checks"])
        for check in item["checks"]:
            mark = "OK  " if check["ok"] else "FAIL"
            out("      %s %s %s (%dms)" % (mark, pad(check["name"], 22), truncate(check.get("detail", ""), 46), check["ms"]))
            if not check["ok"]:
                if check.get("command"):
                    out("            原始命令: " + check["command"])
                if check.get("stderr"):
                    for line in str(check["stderr"]).splitlines()[-6:]:
                        out("            " + line)
                if check.get("hint"):
                    out("            提示: " + check["hint"])
        results.append(item)
        out("")
    passed = sum(1 for r in results if r.get("ok") is True)
    failed = sum(1 for r in results if r.get("ok") is False)
    skipped = sum(1 for r in results if r.get("ok") is None)
    out("结论: 通过 %d，失败 %d，跳过 %d" % (passed, failed, skipped))
    report = {
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "version": VERSION,
        "protocol": PROTO,
        "deep": deep,
        "results": results,
    }
    report_path = HOME / "selftest.json"
    save_json(report_path, report)
    out("报告: " + str(report_path))
    if failed:
        out("")
        out("[失败] 有桥没通过。上面每项都写了原始命令和 stderr，照着改就行")
        return 5
    return 0


def parse_params(text):
    if text is None:
        return {}
    if text.startswith("@"):
        with open(text[1:], "r", encoding="utf-8-sig") as f:
            return json.load(f)
    return json.loads(text)


def cmd_call(args):
    ensure_home()
    lang = args.lang
    if lang not in SUPPORTED:
        out("[失败] 不支持的桥接语言: %s（可选: %s）" % (lang, ", ".join(SUPPORTED)))
        return 2
    rt = choose_runtime(lang)
    if not rt:
        out("[失败] 本机没有 " + LABELS.get(lang, lang) + " 运行时")
        out("  安装: yizhan install " + lang)
        out("  查看: yizhan list")
        return 4
    try:
        params = parse_params(args.params)
    except (json.JSONDecodeError, OSError) as exc:
        out("[失败] --params 不是合法 JSON: " + str(exc))
        out("  例子: --params '{\"a\":1,\"b\":2}'   或 --params @params.json")
        out("  提示: PowerShell 里 JSON 的双引号容易被吞，写进 params.json 再 @ 进来最稳")
        return 2
    timeout = args.timeout or rt_timeout()
    command = None
    if args.cmd:
        try:
            if args.cmd.strip().startswith("["):
                command = json.loads(args.cmd)
            else:
                command = [t.strip('"').strip("'") for t in shlex.split(args.cmd, posix=False) if t]
        except Exception as exc:
            out("[失败] --cmd 解析失败: " + str(exc))
            out('  例子: --cmd \'["C:\\\\path\\\\bridge.exe","--flag"]\'')
            return 2
        out("[提示] 使用自定义启动命令: " + fmt_cmd(command))
    b = None
    started = time.perf_counter()
    try:
        b = Bridge(rt, timeout=timeout, command=command).start()
        op = args.op or ("call" if args.method else "hello")
        if op == "hello":
            resp = b.request("hello", timeout=timeout)
        elif op == "bye":
            resp = b.request("bye", timeout=timeout)
        else:
            if args.method is None:
                out("[失败] op=call 需要同时给 --method")
                return 2
            resp = b.request("call", args.method, params, timeout=timeout)
        ms = int((time.perf_counter() - started) * 1000)
    except BridgeError as exc:
        render_error(exc)
        return 5
    finally:
        if b:
            try:
                b.close()
            except Exception:
                pass
    if args.json:
        out(json.dumps({"runtime": rt.to_dict(), "elapsedMs": ms, "response": resp}, ensure_ascii=False, indent=2))
        return 0 if resp.get("ok") else 1
    if resp.get("ok"):
        out("[ok] %s %s  %dms" % (LABELS.get(lang, lang), rt.version, ms))
        out(json.dumps(resp.get("result"), ensure_ascii=False, indent=2))
        return 0
    error = resp.get("error") or {}
    out("[桥内错误] %s: %s" % (error.get("kind", "Error"), error.get("message", "")))
    if b:
        out("  原始命令: " + b.cmd_text)
    return 1


def rt_timeout():
    return float(load_config().get("timeout") or DEFAULT_TIMEOUT)


def cmd_exec(args):
    cmd = [a for a in args.cmd if a != "--"]
    if not cmd:
        out("[失败] 用法: yizhan exec -- <命令> [参数...]")
        out("  例子: yizhan exec -- cmd /c echo 你好")
        return 2
    started = time.perf_counter()
    code, stdout, stderr = run_capture(cmd, timeout=args.timeout)
    ms = int((time.perf_counter() - started) * 1000)
    result = {
        "command": fmt_cmd(cmd),
        "exit": code,
        "elapsedMs": ms,
        "stdout": stdout,
        "stderr": stderr,
    }
    if args.json:
        out(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        out("[退出码] %s   耗时 %dms" % (code, ms))
        out("原始命令: " + result["command"])
        if stdout.strip():
            out("")
            out(stdout.rstrip())
        if stderr.strip():
            out("")
            out("[stderr]")
            out(stderr.rstrip())
    if code != 0:
        try:
            save_json(
                LOG_DIR / "last-error.json",
                {
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "message": "exec 命令退出码非 0",
                    "command": result["command"],
                    "exitCode": code,
                    "stderr": stderr,
                    "hint": "检查命令参数；改好后原样重跑或加 --json 看结构化结果",
                },
            )
        except Exception:
            pass
    return 0 if code == 0 else 5


def read_reg_path(scope):
    if not WIN:
        return ""
    try:
        import winreg

        root = winreg.HKEY_CURRENT_USER if scope == "user" else winreg.HKEY_LOCAL_MACHINE
        with winreg.OpenKey(root, "Environment") as key:
            value, _ = winreg.QueryValueEx(key, "Path")
            return os.path.expandvars(value)
    except Exception:
        return ""


def path_entries(value):
    return [p.strip().strip('"') for p in str(value or "").split(os.pathsep) if p.strip()]


def cmd_env(args):
    ensure_home()
    out("%s 环境检查" % APP)
    out("  解释器    %s (%s)" % (sys.executable, sys.version.split()[0]))
    out("  控制台    %s" % (sys.stdout.encoding or "?"))
    out("  代码页    %s" % (os.popen("chcp").read().strip() if WIN else "n/a"))
    out("  管理员    %s" % ("是" if is_admin() else "否"))
    out("  配置      %s" % CONFIG_PATH)
    proj = project_config_path()
    out("  项目配置  %s" % (proj or "无"))
    out("")
    active = effective_active()
    if not active:
        out("还没有记住任何版本。先 yizhan list 看本机有什么，再 yizhan use <语言> <版本>")
    current = {norm(p) for p in path_entries(os.environ.get("PATH", ""))}
    user_path = read_reg_path("user")
    system_path = read_reg_path("system")
    user_entries = {norm(p) for p in path_entries(user_path)}
    system_entries = {norm(p) for p in path_entries(system_path)}
    for lang, exe in active.items():
        folder = str(Path(exe).parent)
        out("  %s -> %s" % (pad(LABELS.get(lang, lang), 10), exe))
        if norm(folder) in current:
            out("      当前终端 PATH 已包含这个目录")
        else:
            out("      当前终端 PATH 未包含这个目录（不影响译站，译站用绝对路径）")
            if norm(folder) in user_entries or norm(folder) in system_entries:
                out("      注册表 PATH 已有，但当前终端还没生效：关掉这个终端重新打开即可")
            else:
                out("      如果希望终端里直接敲命令，把下面这行加进用户 PATH 后重开终端：")
                out("      " + folder)
    out("")
    wsl = detect_wsl()
    if wsl:
        out("  WSL       %s" % ("内核 " + wsl["kernel"]))
        if wsl.get("gcc"):
            out("            gcc %s  %s" % (wsl.get("gccVersion") or "?", wsl["gcc"]))
    else:
        out("  WSL       未检测到（不影响；C 桥也可以装 Windows 版 gcc）")
    out("")
    out("提示: 装完运行时如果命令找不到，先重开终端；仍不行再检查上面的 PATH 条目")
    return 0


def cmd_protocol(args):
    text = """协议 %s

传输: 一行一个 JSON（UTF-8，LF 结尾），stdout 只放协议行，调试信息写 stderr。
请求: {"proto":"yizhan/1","id":0,"op":"hello"}
      {"proto":"yizhan/1","id":1,"op":"call","method":"add","params":{"a":1,"b":2}}
      {"proto":"yizhan/1","id":2,"op":"bye"}
响应: {"proto":"yizhan/1","id":0,"ok":true,"result":{...}}
      {"proto":"yizhan/1","id":1,"ok":false,"error":{"kind":"ValueError","message":"..."}}

约定:
  1. id 必须原样回传，调用方靠它配对。
  2. result 必须是 JSON 对象；没有返回值就给空对象。
  3. 中文一律 UTF-8，不允许按系统代码页（GBK）写字节。
  4. 桥进程一次启动可以处理多行请求，退出用 op=bye。
  5. 超时、崩溃、非 JSON 输出都由译站兜住，并打印原始命令。
""" % PROTO
    out(text.rstrip())
    return 0


def cmd_bridge(args):
    ensure_home()
    lang = args.lang
    if lang not in SUPPORTED:
        out("[失败] 未知语言: %s（可选: %s）" % (lang, ", ".join(SUPPORTED)))
        return 2
    d = ensure_bridge(lang, force=True)
    out("桥模板已生成: " + str(d))
    if lang == "c":
        rt = choose_runtime("c")
        if not rt:
            out("[提示] 没找到 gcc/clang/WSL gcc，无法自动编译")
            out("  手动: gcc -O2 -o bridge.exe bridge.c")
            return 4
        ok, cmd, err = build_c_bridge(rt, force=True)
        out(("编译成功: " if ok else "编译失败: ") + cmd)
        if not ok:
            for line in err.splitlines()[-10:]:
                out("  " + line)
            return 5
    for path in sorted(d.iterdir()):
        out("  " + path.name)
    return 0


def cmd_shell(args):
    ensure_home()
    lang = args.lang
    if lang not in SUPPORTED:
        out("[失败] 未知语言: " + lang)
        return 2
    rt = choose_runtime(lang)
    if not rt:
        out("[失败] 没找到 " + lang + " 运行时")
        return 4
    out("交互桥: %s %s" % (LABELS.get(lang, lang), rt.version))
    out("输入 method 和 JSON 参数，比如: add {\"a\":1,\"b\":2}；hello；exit")
    b = None
    try:
        b = Bridge(rt, timeout=args.timeout).start()
        while True:
            try:
                line = input("> ").strip()
            except EOFError:
                break
            if not line:
                continue
            if line in ("exit", "quit", "bye"):
                break
            if line.startswith("{"):
                try:
                    req = json.loads(line)
                except json.JSONDecodeError as exc:
                    out("JSON 不对: " + str(exc))
                    continue
                op = req.get("op", "call")
                method = req.get("method")
                params = req.get("params") or {}
            else:
                parts = line.split(None, 1)
                op = "call"
                method = parts[0]
                params = {}
                if len(parts) > 1:
                    try:
                        params = json.loads(parts[1])
                    except json.JSONDecodeError as exc:
                        out("JSON 不对: " + str(exc))
                        continue
            if op == "hello":
                resp = b.request("hello")
            else:
                resp = b.request("call", method, params)
            out(json.dumps(resp, ensure_ascii=False, indent=2))
    except BridgeError as exc:
        render_error(exc)
        return 5
    finally:
        if b:
            try:
                b.close()
            except Exception:
                pass
    return 0


def cmd_last(args):
    path = LOG_DIR / "last-error.json"
    data = load_json(path, None)
    if not data:
        out("没有失败记录")
        return 0
    out("上次失败: " + str(data.get("time", "")))
    out("  原因: " + str(data.get("message", "")))
    if data.get("command"):
        out("  命令: " + str(data["command"]))
    if data.get("exitCode") is not None:
        out("  退出码: %s" % data["exitCode"])
    if data.get("stderr"):
        out("  stderr 尾部:")
        for line in str(data["stderr"]).splitlines()[-15:]:
            out("    " + line)
    if data.get("hint"):
        out("  提示: " + data["hint"])
    if args.edit:
        try:
            if WIN:
                subprocess.Popen(["notepad.exe", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except Exception as exc:
            out("打开失败: " + str(exc))
    out("")
    out("能改能重来: yizhan call <lang> --cmd \"<自定义命令>\"  或直接重跑原命令")
    return 0


def cmd_doctor(args):
    out("%s v%s  体检" % (APP, VERSION))
    out("")
    cmd_env(args)
    out("")
    cmd_list(argparse.Namespace())
    out("")
    langs = [lang for lang in SUPPORTED if detect_lang(lang)]
    out("快速握手: " + (", ".join(langs) if langs else "无可用桥接运行时"))
    for lang in langs:
        rt = choose_runtime(lang)
        if not rt:
            continue
        try:
            with Bridge(rt, timeout=5) as b:
                started = time.perf_counter()
                resp = b.request("hello", timeout=5)
                ms = int((time.perf_counter() - started) * 1000)
                result = resp.get("result") or {}
                if resp.get("ok") and result.get("hello") == "world":
                    out("  OK   %s %s  %dms" % (pad(LABELS.get(lang, lang), 12), rt.version, ms))
                else:
                    out("  FAIL %s %s" % (pad(LABELS.get(lang, lang), 12), rt.version))
        except BridgeError as exc:
            out("  FAIL %s %s：%s" % (pad(LABELS.get(lang, lang), 12), rt.version, exc.message))
            if exc.command:
                out("       原始命令: " + exc.command)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="yizhan",
        description="译站：把 C / Java / Python / Node / PowerShell / 任意命令接起来，不做编译，只让两个进程交换 JSON。",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""常用:
  yizhan list                       看本机有哪些运行时和版本
  yizhan use python 3.11            记住用哪个版本
  yizhan selftest                   逐个跑 hello world 验证
  yizhan call java --method echo --params '{"text":"你好"}'
  yizhan exec -- cmd /c chcp        调任意命令
  yizhan install python             检测缺失并走国内镜像装便携版
""",
    )
    parser.add_argument("--version", action="version", version="%s %s" % (APP, VERSION))
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("list", aliases=["ls", "查看"], help="列出运行时与版本")
    p.add_argument("--json", action="store_true", help="输出 JSON")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("versions", aliases=["版本"], help="看某个语言的所有版本")
    p.add_argument("lang")
    p.set_defaults(func=cmd_versions)

    p = sub.add_parser("use", aliases=["选择"], help="选择并记住版本")
    p.add_argument("lang")
    p.add_argument("version", nargs="?")
    p.add_argument("--project", action="store_true", help="写当前项目的 .yizhan.json")
    p.set_defaults(func=cmd_use)

    p = sub.add_parser("install", aliases=["安装"], help="安装运行时（国内镜像）")
    p.add_argument("lang")
    p.add_argument("--version", default="")
    p.add_argument("--mirror", default="auto", help="auto / npmmirror / huawei / official / URL")
    p.add_argument("--system", action="store_true", help="装到系统目录（需要管理员）")
    p.add_argument("--target", default="", help="自定义安装目录")
    p.add_argument("--yes", "-y", action="store_true")
    p.add_argument("--force", action="store_true")
    p.add_argument("--keep-zip", action="store_true")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("selftest", aliases=["自检"], help="跑 hello world 全链路自检")
    p.add_argument("--lang", default="", help="只测这些语言，逗号分隔")
    p.add_argument("--deep", action="store_true", help="加测超时与崩溃兜底")
    p.add_argument("--timeout", type=float, default=8.0)
    p.set_defaults(func=cmd_selftest)

    p = sub.add_parser("call", aliases=["调用"], help="调用一次桥")
    p.add_argument("lang")
    p.add_argument("--method", default=None)
    p.add_argument("--params", default=None)
    p.add_argument("--timeout", type=float, default=0.0)
    p.add_argument("--op", default=None, choices=["hello", "call", "bye"])
    p.add_argument("--cmd", default="", help="覆盖启动命令（JSON 数组或命令行字符串）")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_call)

    p = sub.add_parser("exec", aliases=["执行"], help="调任意命令")
    p.add_argument("cmd", nargs=argparse.REMAINDER)
    p.add_argument("--timeout", type=float, default=30.0)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_exec)

    p = sub.add_parser("env", aliases=["环境"], help="检查 PATH / 编码 / 管理员")
    p.set_defaults(func=cmd_env)

    p = sub.add_parser("protocol", aliases=["协议"], help="打印协议")
    p.set_defaults(func=cmd_protocol)

    p = sub.add_parser("bridge", aliases=["桥"], help="生成桥模板（C 会顺便编译）")
    p.add_argument("lang")
    p.add_argument("--build", action="store_true")
    p.set_defaults(func=cmd_bridge)

    p = sub.add_parser("shell", help="交互式桥 REPL")
    p.add_argument("lang")
    p.add_argument("--timeout", type=float, default=20.0)
    p.set_defaults(func=cmd_shell)

    p = sub.add_parser("last", aliases=["上次"], help="看上次失败的命令")
    p.add_argument("--edit", action="store_true")
    p.set_defaults(func=cmd_last)

    p = sub.add_parser("doctor", help="体检：环境 + 运行时 + 握手")
    p.set_defaults(func=cmd_doctor)
    return parser


def main(argv=None):
    setup_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "command", None):
        parser.print_help()
        out("")
        out("先跑: yizhan list   或   yizhan selftest")
        return 0
    try:
        return args.func(args) or 0
    except KeyboardInterrupt:
        out("")
        out("已中断")
        return 130
    except BrokenPipeError:
        try:
            sys.stdout.close()
        except Exception:
            pass
        return 0
    except BridgeError as exc:
        render_error(exc)
        return 5
    except Exception as exc:
        out("")
        out("[失败] 未预期的错误: %s: %s" % (type(exc).__name__, exc))
        try:
            save_json(
                LOG_DIR / "last-error.json",
                {
                    "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                    "message": "%s: %s" % (type(exc).__name__, exc),
                    "command": None,
                    "exitCode": None,
                    "stderr": "",
                    "hint": "把这段报错贴上；必要时加 YIZHAN_HOME 换个干净目录复现",
                },
            )
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
