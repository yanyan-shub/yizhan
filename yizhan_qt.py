import datetime
import json
import os
import queue
import shutil
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt, QEvent, QProcess, QProcessEnvironment, QRegularExpression, QTimer, Signal
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QImage,
    QKeySequence,
    QPalette,
    QPixmap,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QMenu,
    QInputDialog,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QToolBar,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
    QDialog,
    QSpinBox,
    QDialogButtonBox,
    QFormLayout,
    QCheckBox,
    QColorDialog,
)

import yizhan
import yizhan_gui as base
import yizhan_translate as translator

APP_TITLE = "译站 Yizhan"
CONFIG_PATH = Path.home() / ".yizhan" / "qt.json"
DARK = {
    "bg": "#1e1e1e",
    "sidebar": "#181818",
    "panel": "#232323",
    "fg": "#cccccc",
    "dim": "#858585",
    "accent": "#007acc",
    "border": "#3c3c3c",
    "sel": "#264f78",
}
KEYWORDS = base.KEYWORDS
LANG_EXTS = {
    ".py": "python", ".java": "java", ".c": "c", ".cpp": "cpp", ".cc": "cpp",
    ".h": "cpp", ".hpp": "cpp", ".cs": "csharp", ".js": "node", ".mjs": "node",
    ".ts": "typescript", ".go": "go", ".rs": "rust", ".ps1": "powershell",
    ".sh": "bash", ".php": "php",
}
RUN_CMDS = {
    "python": ("python", "py"),
    "node": ("node", "js"),
    "java": ("java", "java"),
    "c": ("gcc", "c"),
    "cpp": ("g++", "cpp"),
    "go": ("go", "go"),
    "rust": ("rustc", "rs"),
    "bash": ("bash", "sh"),
    "powershell": ("powershell", "ps1"),
    "php": ("php", "php"),
    "csharp": ("dotnet", "cs"),
    "typescript": ("tsc", "ts"),
}


def load_qt_config():
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_qt_config(config):
    CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_PATH.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def lang_of(path):
    return LANG_EXTS.get(Path(path).suffix.lower(), "python")


class Highlighter(QSyntaxHighlighter):
    def __init__(self, document):
        super().__init__(document)
        self.lang = "python"
        self.rules = []
        self.rebuild()

    def set_lang(self, lang):
        self.lang = lang
        self.rebuild()

    def rebuild(self):
        self.rules = []
        words = KEYWORDS.get(self.lang, [])
        if words:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor("#569cd6"))
            pattern = r"\b(?:" + "|".join(re.escape(word) for word in words) + r")\b"
            self.rules.append((re.compile(pattern), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#ce9178"))
        self.rules.append((re.compile(r'"(?:[^"\\\n]|\\.)*"'), fmt))
        self.rules.append((re.compile(r"'(?:[^'\\\n]|\\.)*'"), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#6a9955"))
        if self.lang in ("python", "powershell"):
            self.rules.append((re.compile(r"#[^\n]*"), fmt))
        else:
            self.rules.append((re.compile(r"//[^\n]*"), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#b5cea8"))
        self.rules.append((re.compile(r"\b\d+(?:\.\d+)?\b"), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#4fc1ff"))
        self.rules.append((re.compile(r"\b[A-Za-z_]\w*(?=\s*\()"), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#4ec9b0"))
        self.rules.append((re.compile(r"\b[A-Z][A-Za-z0-9_]*\b"), fmt))
        fmt = QTextCharFormat()
        fmt.setForeground(QColor("#c586c0"))
        self.rules.append((re.compile(r"\b(?:true|false|null|None|True|False)\b"), fmt))

    def highlightBlock(self, text):
        for pattern, fmt in self.rules:
            for match in pattern.finditer(text):
                self.setFormat(match.start(), match.end() - match.start(), fmt)


class LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self):
        return QSize(self.editor.line_number_width(), 0)

    def paintEvent(self, event):
        self.editor.line_number_paint(event)


class Editor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setFont(QFont("Consolas", 10))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.line_numbers = LineNumberArea(self)
        self.blockCountChanged.connect(self.update_line_number_width)
        self.updateRequest.connect(self.update_line_numbers)
        self.cursorPositionChanged.connect(self.highlight_current_line)
        self.update_line_number_width()
        self.highlight_current_line()
        self.highlighter = Highlighter(self.document())
        self.current_path = None
        self.background_path = ""
        self.background_opacity = 0.2
        self.dirty = False
        self.textChanged.connect(self.mark_dirty)
        self.apply_style(DARK)

    def mark_dirty(self):
        self.dirty = True

    def apply_style(self, theme):
        self.setStyleSheet(
            "QPlainTextEdit { background: %s; color: #d4d4d4; border: none; "
            "selection-background-color: #264f78; selection-color: #ffffff; }"
            % theme["bg"]
        )
        self.line_numbers.update()

    def set_language(self, lang):
        self.highlighter.set_lang(lang)

    def apply_background(self, path, opacity=0.35):
        self.background_path = path
        self.background_opacity = opacity
        if not path:
            self.setStyleSheet(
                "QPlainTextEdit { background: #1e1e1e; color: #d4d4d4; border: none; "
                "selection-background-color: #264f78; selection-color: #ffffff; }"
            )
            return
        try:
            from PIL import Image

            image = Image.open(path).convert("RGB")
            width = max(self.viewport().width(), 400)
            height = max(self.viewport().height(), 300)
            image = image.resize((width, height))
            dark = image.point(lambda value: int(value * (1 - opacity)))
            cache = Path.home() / ".yizhan" / "bg_cache.png"
            cache.parent.mkdir(parents=True, exist_ok=True)
            dark.save(cache, "PNG")
            url = cache.as_posix()
            self.setStyleSheet(
                "QPlainTextEdit { background-color: #1e1e1e; background-image: url('%s'); "
                "background-repeat: no-repeat; background-position: top left; color: #d4d4d4; border: none; "
                "selection-background-color: #264f78; selection-color: #ffffff; }" % url
            )
        except Exception:
            pass

    def line_number_width(self):
        digits = len(str(max(1, self.blockCount())))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def update_line_number_width(self):
        self.setViewportMargins(self.line_number_width(), 0, 0, 0)

    def update_line_numbers(self, rect, dy):
        if dy:
            self.line_numbers.scroll(0, dy)
        else:
            self.line_numbers.update(0, rect.y(), self.line_numbers.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self.update_line_number_width()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self.line_numbers.setGeometry(QRect(cr.left(), cr.top(), self.line_number_width(), cr.height()))
        if self.background_path:
            self.apply_background(self.background_path, self.background_opacity)

    def line_number_paint(self, event):
        diff = self.document().firstBlock().blockNumber()
        blocks = self.blockCount()
        painter = __import__("PySide6.QtGui", fromlist=["QPainter"]).QPainter(self.line_numbers)
        painter.fillRect(event.rect(), QColor("#181818"))
        painter.setPen(QColor("#6f6f6f"))
        block = self.firstVisibleBlock()
        number = block.blockNumber() + 1
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, int(top), self.line_numbers.width() - 6, self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(number))
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            number += 1
        painter.end()

    def highlight_current_line(self):
        from PySide6.QtWidgets import QTextEdit

        extra = QTextEdit.ExtraSelection()
        extra.format.setBackground(QColor("#2a2d2e"))
        extra.format.setProperty(QTextCharFormat.Property.FullWidthSelection, True)
        cursor = self.textCursor()
        cursor.clearSelection()
        extra.cursor = cursor
        self.setExtraSelections([extra])

    def keyPressEvent(self, event):
        text = event.text()
        if event.key() == Qt.Key.Key_Tab:
            self.insertPlainText("    ")
            return
        if event.key() == Qt.Key.Key_Return:
            cursor = self.textCursor()
            line = cursor.block().text()
            indent = line[: len(line) - len(line.lstrip())]
            super().keyPressEvent(event)
            self.insertPlainText(indent)
            return
        if text == "{" and not self.textCursor().hasSelection():
            line_rest = self.textCursor().block().text()[self.textCursor().positionInBlock():]
            if not line_rest.strip():
                cursor = self.textCursor()
                line = cursor.block().text()
                indent = line[: len(line) - len(line.lstrip())]
                self.insertPlainText("{\n" + indent + "    \n" + indent + "}")
                cursor.movePosition(QTextCursor.MoveOperation.Up)
                cursor.movePosition(QTextCursor.MoveOperation.EndOfLine)
                self.setTextCursor(cursor)
                return
        if text and text in "([{":
            close = {"(": ")", "[": "]", "{": "}"}[text]
            cursor = self.textCursor()
            if cursor.hasSelection():
                selected = cursor.selectedText()
                cursor.insertText(text + selected + close)
                self.setTextCursor(cursor)
                return
            self.insertPlainText(text + close)
            cursor.movePosition(QTextCursor.MoveOperation.Left)
            self.setTextCursor(cursor)
            return
        super().keyPressEvent(event)


class SettingsDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("设置")
        self.resize(460, 320)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QSpinBox, QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; } "
            "QCheckBox { color: #cccccc; }"
        )
        form = QFormLayout(self)
        self.font_size = QSpinBox()
        self.font_size.setRange(8, 20)
        self.font_size.setValue(main.config.get("font_size", 10))
        form.addRow("编辑器字号", self.font_size)
        self.opacity = QSpinBox()
        self.opacity.setRange(5, 60)
        self.opacity.setValue(int(main.config.get("background_opacity", 0.35) * 100))
        form.addRow("背景图不透明度 %", self.opacity)
        self.show_line_numbers = QCheckBox("显示行号")
        self.show_line_numbers.setChecked(True)
        form.addRow(self.show_line_numbers)
        self.light_check = QCheckBox("浅色主题")
        self.light_check.setChecked(bool(main.config.get("light")))
        form.addRow(self.light_check)
        self.mode_combo = QComboBox()
        self.mode_combo.addItems(["编程模式", "翻译模式", "创作模式"])
        current_mode = main.config.get("mode", "code")
        self.mode_combo.setCurrentText({"code": "编程模式", "translate": "翻译模式", "create": "创作模式"}.get(current_mode, "编程模式"))
        form.addRow("模式", self.mode_combo)
        self.path_check = QCheckBox("将译站运行时加入用户 PATH（默认关，可撤销）")
        self.path_check.setChecked(bool(main.config.get("user_path")))
        form.addRow(self.path_check)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def accept(self):
        try:
            self.main.config["font_size"] = self.font_size.value()
            self.main.config["background_opacity"] = self.opacity.value() / 100.0
            save_qt_config(self.main.config)
            self.main.apply_settings()
            self.main.apply_light_theme(self.light_check.isChecked())
            want_path = self.path_check.isChecked()
            if want_path != bool(self.main.config.get("user_path")):
                if want_path:
                    if not self.main.add_user_path():
                        self.path_check.setChecked(False)
                else:
                    self.main.restore_user_path()
            mode_map = {"编程模式": "code", "翻译模式": "translate", "创作模式": "create"}
            self.main.config["mode"] = mode_map.get(self.mode_combo.currentText(), "code")
            save_qt_config(self.main.config)
            self.main.apply_mode()
        except Exception:
            import traceback
            error_log = Path.home() / ".yizhan" / "qt_error.log"
            error_log.parent.mkdir(parents=True, exist_ok=True)
            error_log.open("a", encoding="utf-8").write(traceback.format_exc())
        super().accept()



def _find_vswhere():
    candidates = [
        r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe",
        r"C:\Program Files\Microsoft Visual Studio\Installer\vswhere.exe",
    ]
    for item in candidates:
        if Path(item).is_file():
            return item
    return None


def check_prerequisites(lang):
    items = []
    if lang == "rust":
        items.append(
            ("MSVC Build Tools（rust 链接器）", bool(shutil.which("cl") or _find_vswhere()),
             "https://visualstudio.microsoft.com/visual-cpp-build-tools/")
        )
        items.append(("GNU 工具链（gcc）", bool(shutil.which("gcc")), "https://www.mingw-w64.org/"))
    elif lang in ("c", "cpp"):
        items.append(
            ("WSL（Windows 上的 Linux 环境）", bool(shutil.which("wsl")),
             "https://learn.microsoft.com/windows/wsl/install")
        )
        items.append(("MinGW / gcc", bool(shutil.which("gcc")), "https://www.mingw-w64.org/"))
    elif lang == "java":
        items.append(("JDK（需要 javac，不只是 JRE）", bool(shutil.which("javac")), "https://adoptium.net/"))
    elif lang == "node":
        items.append(
            ("Python（node-gyp 编译原生模块时需要）",
             bool(shutil.which("python") or shutil.which("python3")), "https://www.python.org/")
        )
    return items


DETECT_PROBES = {
    "java": ("javac", ["-version"]),
    "go": ("go", ["version"]),
    "rust": ("rustc", ["--version"]),
    "php": ("php", ["-v"]),
    "powershell": ("pwsh", ["-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]),
}


def _probe_text(exe, args):
    try:
        import subprocess

        result = subprocess.run([exe] + args, capture_output=True, timeout=1.5)
        text = (result.stdout + result.stderr).decode("utf-8", "replace").strip()
        return text.splitlines()[0] if text else ""
    except Exception:
        return ""


def detect_language(lang):
    if lang in ("c", "cpp"):
        parts = []
        if shutil.which("wsl"):
            parts.append("WSL")
        if shutil.which("gcc"):
            parts.append("MinGW/gcc")
        if _find_vswhere():
            parts.append("MSVC")
        if parts:
            return True, " / ".join(parts) + " 已就绪"
        return False, "需要 WSL、MinGW 或 MSVC"
    if lang == "bash":
        if shutil.which("wsl"):
            return True, "WSL 已安装"
        return False, "需要 WSL"
    if lang == "powershell":
        exe = shutil.which("pwsh") or shutil.which("powershell")
        if exe:
            return True, _probe_text(exe, ["-NoProfile", "-Command", "$PSVersionTable.PSVersion.ToString()"]) or exe
        return False, "未检测到 PowerShell"
    probe = DETECT_PROBES.get(lang)
    if probe:
        exe = shutil.which(probe[0])
        if exe:
            return True, _probe_text(exe, probe[1]) or exe
        return False, "未检测到 " + probe[0]
    return False, "未知语言"


def to_wsl_path(win_path):
    try:
        text = str(win_path).replace("\\", "/")
        if len(text) >= 2 and text[1] == ":":
            return "/mnt/" + text[0].lower() + text[2:]
        return text
    except Exception:
        return str(win_path)


class InstallDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("安装语言环境")
        self.resize(780, 720)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 10px; } "
            "QTextEdit { background: #111111; color: #cccccc; border: 1px solid #3c3c3c; } "
            "QTabWidget::pane { border: 1px solid #3c3c3c; } "
            "QTabBar::tab { background: #1e1e1e; color: #858585; padding: 4px 14px; } "
            "QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #007acc; }"
        )
        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.proc = None
        self.pending_target = None
        self.build_install_tab()
        self.build_detect_tab()
        self.refresh_installed()

    def build_install_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        form = QFormLayout()
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["python", "node"])
        form.addRow("语言", self.lang_combo)
        self.version_combo = QComboBox()
        self.version_combo.setEditable(True)
        form.addRow("版本", self.version_combo)
        self.mirror_combo = QComboBox()
        form.addRow("下载源", self.mirror_combo)
        self.target_edit = QLineEdit()
        self.target_edit.setPlaceholderText("留空 = ~/.yizhan/runtimes/<语言>/<版本>")
        pick_btn = QPushButton("浏览…")
        pick_btn.clicked.connect(self.choose_target)
        target_row = QHBoxLayout()
        target_row.addWidget(self.target_edit, 1)
        target_row.addWidget(pick_btn)
        form.addRow("安装目录", target_row)
        layout.addLayout(form)
        self.prereq = QLabel("")
        self.prereq.setWordWrap(True)
        self.prereq.setStyleSheet("color: #cccccc; font-size: 12px;")
        layout.addWidget(self.prereq)
        self.start_btn = QPushButton("开始安装")
        self.start_btn.clicked.connect(self.start)
        layout.addWidget(self.start_btn)

        from PySide6.QtWidgets import QTableWidget

        installed_label = QLabel("已通过译站安装的语言环境")
        installed_label.setStyleSheet("color: #ffffff; font-weight: bold;")
        layout.addWidget(installed_label)
        self.installed_table = QTableWidget(0, 3)
        self.installed_table.setHorizontalHeaderLabels(["语言", "版本", "路径"])
        self.installed_table.horizontalHeader().setStretchLastSection(True)
        self.installed_table.setMaximumHeight(120)
        layout.addWidget(self.installed_table)
        btn_row = QHBoxLayout()
        self.update_btn = QPushButton("更新选中")
        self.update_btn.clicked.connect(self.update_installed)
        self.remove_btn = QPushButton("删除选中（彻底）")
        self.remove_btn.clicked.connect(self.remove_installed)
        refresh_btn = QPushButton("刷新列表")
        refresh_btn.clicked.connect(self.refresh_installed)
        btn_row.addWidget(self.update_btn)
        btn_row.addWidget(self.remove_btn)
        btn_row.addWidget(refresh_btn)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)
        self.log = QTextEdit()
        self.log.setReadOnly(True)
        layout.addWidget(self.log, 1)
        self.status = QLabel("")
        layout.addWidget(self.status)
        self.tabs.addTab(page, "可自动安装")
        self.lang_combo.currentTextChanged.connect(self.update_versions)
        self.update_versions()

    def build_detect_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        note = QLabel("下列语言译站不自动安装，检测到系统已装即可运行。装完点「重新检测」。")
        note.setStyleSheet("color: #858585;")
        note.setWordWrap(True)
        layout.addWidget(note)
        self.detect_rows = {}
        for lang in ("java", "go", "rust", "c", "cpp", "php", "powershell", "bash"):
            row = QHBoxLayout()
            name = QLabel(lang)
            name.setFixedWidth(90)
            name.setStyleSheet("color: #ffffff;")
            state = QLabel("…")
            state.setWordWrap(True)
            state.setStyleSheet("color: #cccccc;")
            fix = QPushButton("下载页")
            fix.setFixedWidth(70)
            fix.clicked.connect(lambda checked=False, l=lang: self.open_download(l))
            again = QPushButton("重新检测")
            again.setFixedWidth(80)
            again.clicked.connect(lambda checked=False, l=lang: self.refresh_one(l))
            row.addWidget(name)
            row.addWidget(state, 1)
            row.addWidget(fix)
            row.addWidget(again)
            layout.addLayout(row)
            self.detect_rows[lang] = state
        self.detect_status = QLabel("")
        layout.addWidget(self.detect_status)
        layout.addStretch(1)
        self.tabs.addTab(page, "仅检测")
        self.refresh_detect()

    def open_download(self, lang):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl

        urls = {
            "java": "https://adoptium.net/",
            "go": "https://go.dev/dl/",
            "rust": "https://rustup.rs/",
            "c": "https://www.msys2.org/",
            "cpp": "https://www.msys2.org/",
            "php": "https://windows.php.net/download/",
            "powershell": "https://github.com/PowerShell/PowerShell/releases",
            "bash": "https://learn.microsoft.com/windows/wsl/install",
        }
        if lang in urls:
            QDesktopServices.openUrl(QUrl(urls[lang]))

    def refresh_one(self, lang):
        label = self.detect_rows.get(lang)
        if label is None:
            return
        label.setText("… 检测中")
        label.setStyleSheet("color: #858585;")
        try:
            QApplication.processEvents()
            time.sleep(0.12)
        except Exception:
            pass
        try:
            found, detail = detect_language(lang)
        except Exception:
            found, detail = False, "检测异常"
        if found:
            label.setText("✓ " + detail)
            label.setStyleSheet("color: #89d185;")
        else:
            label.setText("✗ " + detail)
            label.setStyleSheet("color: #f48771;")
        self.detect_status.setText(
            "已重新检测 %s：%s" % (lang, datetime.datetime.now().strftime("%H:%M:%S"))
        )
    def refresh_detect(self):
        for lang, label in self.detect_rows.items():
            label.setText("… 检测中")
            label.setStyleSheet("color: #858585;")
            try:
                QApplication.processEvents()
                time.sleep(0.06)
            except Exception:
                pass
            try:
                found, detail = detect_language(lang)
            except Exception:
                found, detail = False, "检测异常"
            if found:
                label.setText("✓ " + detail)
                label.setStyleSheet("color: #89d185;")
            else:
                label.setText("✗ " + detail)
                label.setStyleSheet("color: #f48771;")
            try:
                QApplication.processEvents()
            except Exception:
                pass
        self.detect_status.setText(
            "已重新检测 " + datetime.datetime.now().strftime("%H:%M:%S")
            + "    Java 若未检测到，请装 JDK（不是 JRE）：https://adoptium.net/"
        )


    def update_versions(self):
        presets = {
            "python": ["3.13.5", "3.12.10", "3.11.9", "3.10.11"],
            "node": ["22.14.0", "20.19.0", "18.20.8"],
        }
        mirrors = {
            "python": ["auto（自动）", "official", "npmmirror"],
            "node": ["auto（自动）", "npmmirror", "huawei", "official"],
        }
        lang = self.lang_combo.currentText()
        self.mirror_combo.clear()
        self.mirror_combo.addItems(mirrors.get(lang, ["auto（自动）", "official"]))
        self.version_combo.clear()
        versions = presets.get(lang, [])
        if versions:
            self.version_combo.addItems(versions)
        self.version_combo.setCurrentText(versions[0] if versions else "")
        self.update_prereq()

    def update_prereq(self):
        try:
            items = check_prerequisites(self.lang_combo.currentText())
        except Exception:
            items = []
        if not items:
            self.prereq.setText("")
            return
        lines = ["前置条件检查："]
        for label, ok, url in items:
            lines.append(("✓ " if ok else "✗ ") + label + ("" if ok else "  → " + url))
        self.prereq.setText("\n".join(lines))

    def choose_target(self):
        picked = QFileDialog.getExistingDirectory(self, "选择安装目录", str(Path.home()))
        if picked:
            self.target_edit.setText(picked)

    def refresh_installed(self):
        from PySide6.QtWidgets import QTableWidgetItem

        self.installed_table.setRowCount(0)
        root = Path.home() / ".yizhan" / "runtimes"
        if not root.is_dir():
            return
        try:
            for lang_dir in sorted(root.iterdir()):
                if not lang_dir.is_dir():
                    continue
                for ver_dir in sorted(lang_dir.iterdir()):
                    if not ver_dir.is_dir():
                        continue
                    row = self.installed_table.rowCount()
                    self.installed_table.insertRow(row)
                    self.installed_table.setItem(row, 0, QTableWidgetItem(lang_dir.name))
                    self.installed_table.setItem(row, 1, QTableWidgetItem(ver_dir.name))
                    self.installed_table.setItem(row, 2, QTableWidgetItem(str(ver_dir)))
        except Exception:
            pass

    def decode(self, data):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return data.decode("gbk")
            except UnicodeDecodeError:
                return data.decode("utf-8", "replace")

    def start(self):
        lang = self.lang_combo.currentText()
        version = self.version_combo.currentText().strip()
        mirror = self.mirror_combo.currentText()
        if mirror.startswith("auto"):
            mirror = "auto"
        target = self.target_edit.text().strip()
        args = [str(Path(__file__).resolve().parent / "yizhan.py"), "install", lang]
        if version:
            args += ["--version", version]
        if mirror != "auto":
            args += ["--mirror", mirror]
        if target:
            args += ["--target", target]
        self.pending_target = (lang, version, target)
        self.run_command(args)

    def update_installed(self):
        row = self.installed_table.currentRow()
        if row < 0:
            self.status.setText("先在列表里选中一个环境")
            return
        lang = self.installed_table.item(row, 0).text()
        self.run_command([str(Path(__file__).resolve().parent / "yizhan.py"), "install", lang, "--force"])

    def remove_installed(self):
        row = self.installed_table.currentRow()
        if row < 0:
            self.status.setText("先在列表里选中一个环境")
            return
        lang = self.installed_table.item(row, 0).text()
        version = self.installed_table.item(row, 1).text()
        path = Path(self.installed_table.item(row, 2).text())
        answer = QMessageBox.question(
            self, "彻底删除", "删除 %s %s 的所有文件并清理配置，确定吗？" % (lang, version)
        )
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            shutil.rmtree(path, ignore_errors=True)
            try:
                mapping = self.main.config.get("runtimes", {}).get(lang, {})
                for key in list(mapping.keys()):
                    if str(key).startswith(version) or str(path).endswith(str(key)):
                        mapping.pop(key, None)
                save_qt_config(self.main.config)
            except Exception:
                pass
            config = yizhan.load_config()
            active = config.get("active", {})
            if active.get(lang) and str(path) in str(active[lang]):
                active.pop(lang, None)
                config["active"] = active
                yizhan.save_config(config)
            parent = path.parent
            if parent.is_dir() and not any(parent.iterdir()):
                parent.rmdir()
            self.status.setText("已删除 %s %s" % (lang, version))
        except Exception as exc:
            self.status.setText("删除失败：%s" % exc)
        self.refresh_installed()

    def run_command(self, args):
        self.log.append("> " + " ".join(args))
        self.status.setText("安装中…")
        self.proc = QProcess(self)
        self.proc.readyReadStandardOutput.connect(
            lambda: self.log.append(self.decode(bytes(self.proc.readAllStandardOutput())))
        )
        self.proc.readyReadStandardError.connect(
            lambda: self.log.append(self.decode(bytes(self.proc.readAllStandardError())))
        )
        self.proc.finished.connect(self.on_finished)
        self.proc.start(sys.executable, args)

    def on_finished(self, code, status):
        self.status.setText("完成，退出码 %d" % code)
        self.refresh_installed()
        if code == 0:
            pending = getattr(self, "pending_target", None)
            if pending and pending[2]:
                lang, version, target = pending
                try:
                    config = self.main.config
                    mapping = config.setdefault("runtimes", {})
                    mapping.setdefault(lang, {})[version] = target
                    save_qt_config(config)
                except Exception:
                    pass
            self.verify_last()

    def verify_last(self):
        lang = self.lang_combo.currentText()
        version = self.version_combo.currentText().strip()
        exe_name = {"python": "python.exe", "node": "node.exe"}.get(lang, "")
        if not exe_name:
            return
        base = Path.home() / ".yizhan" / "runtimes" / lang
        target = None
        if base.is_dir():
            dirs = sorted([d for d in base.iterdir() if d.is_dir()], reverse=True)
            for d in dirs:
                if version and d.name.startswith(version):
                    target = d / exe_name
                    break
            if target is None and dirs:
                target = dirs[0] / exe_name
        if not target or not target.is_file():
            return
        proc = QProcess(self)
        proc.finished.connect(lambda c, s: self.verify_done(exe_name, target, c, proc))
        proc.start(str(target), ["--version"])

    def verify_done(self, exe_name, target, code, proc):
        try:
            out = bytes(proc.readAllStandardOutput() + proc.readAllStandardError()).decode("utf-8", "replace").strip()
        except Exception:
            out = ""
        if code == 0 and out:
            self.log.append("✓ %s 已就绪：%s" % (target, out[:120]))
            self.status.setText("装完验证通过：%s" % out[:80])
        else:
            self.log.append("✗ 安装异常（退出码 %d）：%s" % (code, out[:200]))
            self.status.setText("安装异常，查看日志")

class TranslateDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("翻译")
        self.resize(1000, 700)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; } "
            "QTableWidget { background: #1e1e1e; color: #cccccc; gridline-color: #3c3c3c; border: 1px solid #3c3c3c; }"
        )
        self.glossary = translator.Glossary()
        self.cache = translator.Cache()
        self.cache.load()
        self.segments = []
        self.queue = queue.Queue()
        self.busy = False
        self.history = []
        layout = QVBoxLayout(self)
        top = QHBoxLayout()
        self.open_btn = QPushButton("打开文件…")
        self.open_btn.clicked.connect(self.choose_file)
        top.addWidget(self.open_btn)
        self.file_label = QLabel("支持 txt / md / srt / docx / pdf")
        top.addWidget(self.file_label, 1)
        top.addWidget(QLabel("目标"))
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(translator.TARGET_LANGS)
        top.addWidget(self.lang_combo)
        top.addWidget(QLabel("口吻"))
        self.tone_combo = QComboBox()
        self.tone_combo.addItems(translator.TONES)
        top.addWidget(self.tone_combo)
        self.start_btn = QPushButton("开始翻译")
        self.start_btn.clicked.connect(self.start)
        top.addWidget(self.start_btn)
        self.export_btn = QPushButton("导出…")
        self.export_btn.clicked.connect(self.export)
        top.addWidget(self.export_btn)
        layout.addLayout(top)
        self.table = __import__("PySide6.QtWidgets", fromlist=["QTableWidget"]).QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["原文", "译文"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.progress = __import__("PySide6.QtWidgets", fromlist=["QProgressBar"]).QProgressBar()
        bottom.addWidget(self.progress, 1)
        self.status = QLabel("")
        bottom.addWidget(self.status)
        layout.addLayout(bottom)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(100)

    def choose_file(self):
        picked, _ = QFileDialog.getOpenFileName(
            self, "打开文件", str(Path.home()), "文档 (*.txt *.md *.srt *.docx *.pdf);;全部 (*.*)"
        )
        if not picked:
            return
        try:
            self.segments = translator.parse_document(picked)
        except Exception as exc:
            QMessageBox.warning(self, "读取失败", str(exc))
            return
        self.file_label.setText("%s（%d 段）" % (Path(picked).name, len(self.segments)))
        self.table.setRowCount(0)
        for index, segment in enumerate(self.segments):
            self.table.insertRow(index)
            self.table.setItem(index, 0, __import__("PySide6.QtWidgets", fromlist=["QTableWidgetItem"]).QTableWidgetItem(segment["text"][:200]))
            self.table.setItem(index, 1, __import__("PySide6.QtWidgets", fromlist=["QTableWidgetItem"]).QTableWidgetItem(""))
        chars, tokens, cost = translator.estimate_cost(self.segments)
        self.status.setText("约 %d 字 / %d tokens / ¥%.4f" % (chars, tokens, cost))
        self.progress.setMaximum(len(self.segments))
        self.progress.setValue(0)

    def start(self):
        if self.busy or not self.segments:
            return
        config = base.load_gui_config().get("ai", {})
        if not (config.get("api_key") or "").strip():
            QMessageBox.warning(self, "未配置 API Key", "先到设置 → AI 助手 填 API Key")
            return
        self.glossary = translator.Glossary()
        self.busy = True
        self.start_btn.setEnabled(False)
        self.history.append([dict(segment) for segment in self.segments])
        if len(self.history) > 5:
            self.history.pop(0)
        self.progress.setMaximum(len(self.segments))
        self.progress.setValue(0)
        import threading

        threading.Thread(target=self._worker, args=(config,), daemon=True).start()

    def _worker(self, config):
        tone = self.tone_combo.currentText()
        target_lang = self.lang_combo.currentText()
        for index, segment in enumerate(self.segments):
            try:
                source_lang = translator.detect_language(segment["text"])
                reply, info = translator.translate_text(config, segment["text"], tone, target_lang, self.glossary, "", self.cache, source_lang)
                segment["translation"] = reply
                self.queue.put(("done", index, info))
            except Exception as exc:
                self.queue.put(("error", index, str(exc)))
        self.queue.put(("finish", 0, None))

    def poll(self):
        from PySide6.QtWidgets import QTableWidgetItem

        try:
            while True:
                kind, index, info = self.queue.get_nowait()
                if kind == "done":
                    item = QTableWidgetItem((self.segments[index].get("translation") or "")[:200])
                    self.table.setItem(index, 1, item)
                    self.progress.setValue(index + 1)
                    self.status.setText("%d / %d" % (index + 1, len(self.segments)))
                elif kind == "error":
                    self.status.setText("第 %d 段失败：%s" % (index + 1, info))
                elif kind == "finish":
                    self.busy = False
                    self.start_btn.setEnabled(True)
                    stats = translator.load_stats()
                    self.status.setText("完成 · tokens %d · 缓存命中 %d" % (stats.get("tokens", 0), stats.get("cache_hits", 0)))
        except queue.Empty:
            pass

    def export(self):
        if not self.segments:
            return
        picked, _ = QFileDialog.getSaveFileName(
            self, "导出", str(Path.home() / "translation.txt"),
            "纯文本 (*.txt);;Markdown (*.md);;字幕 (*.srt);;Word (*.docx)",
        )
        if not picked:
            return
        suffix = Path(picked).suffix.lower().lstrip(".")
        fmt = suffix if suffix in translator.SUPPORTED_EXPORTS else "txt"
        try:
            translator.export_segments(self.segments, picked, fmt)
            self.status.setText("已导出：" + Path(picked).name)
        except Exception as exc:
            QMessageBox.warning(self, "导出失败", str(exc))


class TerminalView(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.text = QTextEdit()
        self.text.setReadOnly(True)
        self.text.setStyleSheet(
            "QTextEdit { background: #111111; color: #cccccc; border: none; "
            "font-family: Consolas; font-size: 12px; }"
        )
        self.input = QLineEdit()
        self.input.setPlaceholderText("输入命令后回车（cmd.exe）")
        self.input.setStyleSheet(
            "QLineEdit { background: #1e1e1e; color: #cccccc; border: 1px solid #3c3c3c; "
            "padding: 4px; font-family: Consolas; }"
        )
        self.input.returnPressed.connect(self.send)
        self.input.installEventFilter(self)
        self._skip_safety = False
        layout.addWidget(self.text, 1)
        layout.addWidget(self.input)
        self.proc = None
        self.start()

    def decode(self, data):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return data.decode("gbk")
            except UnicodeDecodeError:
                return data.decode("utf-8", "replace")

    def start(self):
        self.proc = QProcess(self)
        self.proc.setProgram("cmd.exe")
        extra = ""
        try:
            extra = ";".join(self.main.runtime_paths())
        except Exception:
            extra = ""
        if extra:
            self.proc.setArguments(["/Q", "/K", "set PATH=" + extra + ";%PATH%"])
        else:
            self.proc.setArguments(["/Q"])
        try:
            self.proc.setProcessEnvironment(self.main.build_process_env())
        except Exception:
            pass
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyRead.connect(self.on_output)
        self.proc.finished.connect(self.on_finished)
        self.proc.start()
        self.text.clear()
        self.text.append("cmd.exe 已启动，输入命令后回车\n")

    def on_output(self):
        try:
            data = bytes(self.proc.readAll())
            self.text.append(self.decode(data).rstrip("\n"))
        except Exception:
            pass

    def on_finished(self, code, status):
        try:
            self.text.append("\n[cmd 已退出，退出码 %d]" % code)
        except Exception:
            pass

    def stop(self):
        try:
            if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
                self.proc.kill()
                self.proc.waitForFinished(1000)
        except Exception:
            pass

    def closeEvent(self, event):
        self.stop()
        event.accept()

    def send(self):
        if not self.proc or self.proc.state() != QProcess.ProcessState.Running:
            if self.proc and self.proc.state() == QProcess.ProcessState.NotRunning:
                self.text.append("\n[重启 cmd]\n")
                self.start()
            return
        command = self.input.text()
        self.input.clear()
        self.text.append("> " + command)
        self.proc.write((command + "\r\n").encode("gbk"))


ERROR_HINTS = [
    (r"undefined reference to [`'\"]?(\w+)", "链接阶段错误：某个函数/变量只有声明没有实现。检查是否漏了 -lm 等库、函数名拼写、include 是否对。"),
    (r"ld returned 1 exit status", "链接失败。真凶通常是上面某行的 undefined reference，不是这一行。"),
    (r"Segmentation fault", "非法内存访问（空指针/数组越界）。C/C++ 最常见，可用 gdb 或加打印定位。"),
    (r"java\.lang\.NullPointerException", "空指针：某个对象还是 null 就调用了它的方法。看堆栈里第一处你自己的代码。"),
    (r"UnsupportedClassVersionError", "编译和运行的 JDK 版本不一致（编译用新、运行用旧）。统一版本或降级编译目标。"),
    (r"ModuleNotFoundError.*?['\"](\w+)['\"]", "缺少模块。常见原因：pip 装到了别的 Python 环境，用 python -m pip 确认当前环境。"),
    (r"不是内部或外部命令", "命令找不到：PATH 没配或没装。检查安装时是否勾选了 Add to PATH。"),
    (r"SyntaxError", "语法错误：Python 靠缩进判断语句，报错箭头指向的位置常常是下一行，请往上看一行。"),
    (r"UnicodeDecodeError.*?gbk", "编码错误：文件不是 GBK 编码。用 UTF-8 保存，或显式指定 encoding='utf-8'。"),
    (r"FileNotFoundError", "文件找不到：检查路径（含中文/空格可能出问题）和文件名大小写。"),
    (r"Permission denied", "权限不足：文件被占用，或需要管理员权限。"),
    (r"IndentationError", "缩进错误：Tab 和空格混用，或缩进层级不对。"),
    (r"RecursionError", "递归太深：递归缺少正确的终止条件。"),
    (r"IndexError", "索引越界：访问了列表/字符串中不存在的下标。"),
    (r"KeyError", "字典里没有这个键。"),
    (r"TypeError", "类型不匹配：比如把字符串当数字用。"),
    (r"NameError", "名字没定义：变量/函数名拼错，或在使用前还没赋值。"),
    (r"AssertionError", "断言失败：assert 后面的条件不成立。检查测试数据或前置逻辑。"),
    (r"AttributeError", "属性不存在：对象没有这个属性/方法，检查拼写和类型。"),
    (r"ImportError", "导入失败：模块存在但符号找不到，检查 from x import y 的名字。"),
    (r"LookupError", "查找失败：索引或键不合法。"),
    (r"MemoryError", "内存不足：数据量太大，或死循环里不断申请内存。"),
    (r"OverflowError", "数值溢出：整数/浮点超出范围。"),
    (r"RuntimeError", "运行时错误：通常是逻辑问题，看 traceback 最后一行。"),
    (r"StopIteration", "迭代结束：手动 next() 迭代器时已经到头了。"),
    (r"UnicodeEncodeError", "编码错误：字符串里有目标编码无法表示的字符，可试 utf-8。"),
    (r"ValueError", "值不合法：类型对但内容不对，比如 int(\"abc\")。"),
    (r"ZeroDivisionError", "除以零：检查分母，可能在循环里变成了 0。"),
    (r"FileExistsError", "文件已存在：打开时用了 x 模式。"),
    (r"NotADirectoryError", "不是目录：路径指向文件却当成文件夹用。"),
    (r"IsADirectoryError", "是目录：路径指向文件夹却当成文件读。"),
    (r"TimeoutError", "超时：网络或外部依赖没有及时响应。"),
    (r"ConnectionError", "连接失败：网络断开或服务没启动。"),
    (r"BrokenPipeError", "管道断开：管道的另一端已关闭。"),
    (r"OSError", "操作系统错误：文件/权限/路径相关，看后面的 errno。"),
    (r"expected .;. before", "C/C++ 语法错误：这一行前面缺分号或括号不配对。"),
    (r"implicit declaration of function", "函数未声明：调用前没 include 头文件，或函数名拼错。"),
    (r"redefinition of", "重复定义：同一个函数/变量定义了两次，检查是否重复 include 或重复写。"),
    (r"multiple definition of", "多重定义：符号在多个源文件里都有定义，用 static 或只留一处。"),
    (r"no such file or directory", "文件或头文件找不到：检查 include 路径、文件名大小写。"),
    (r"too few arguments to function", "函数参数不够：调用时少了参数。"),
    (r"unused variable", "变量未使用（警告）：可以删掉或加 (void) 消除。"),
    (r"cannot find -l", "链接库找不到：-l 后面的库没装或路径不对。"),
    (r"make: \*\*\*", "Make 失败：看上面第一条 error，那是真因。"),
    (r"cannot find symbol", "Java 找不到符号：类/方法/变量名字拼错，或没 import。"),
    (r"package .* does not exist", "Java 包不存在：没 import 或依赖没加进 classpath。"),
    (r"incompatible types", "Java 类型不兼容：赋值两边的类型对不上。"),
    (r"missing return statement", "Java 缺少 return：有分支没返回。"),
    (r"variable .* might not have been initialized", "Java 变量可能未初始化：所有分支都要先赋值。"),
    (r"Exception in thread", "Java 线程异常：往下看第一处你自己的代码行。"),
    (r"Cannot find module", "Node 模块找不到：npm install 没装，或路径写错。"),
    (r"Unexpected token", "JS 语法错误：括号/引号/分号不配对，看箭头指向的前一行。"),
    (r"Cannot read propert", "JS 空值：对象是 undefined/null 就取属性。"),
    (r"ENOENT", "文件/路径不存在：检查相对路径是否从项目根算。"),
    (r"EACCES", "权限不足：文件被占用或无权限。"),
    (r"undefined:", "Go 未定义：变量/函数名拼错，或没 import。"),
    (r"cannot use .* as", "Go 类型不匹配：赋值/传参的类型对不上。"),
    (r"missing return", "Go 缺少 return：函数声明了返回值但没返回。"),
    (r"mismatched types", "Rust 类型不匹配：期望和实际的类型不同。"),
    (r"borrow", "Rust 借用错误：所有权/借用冲突，检查可变借用是否重叠。"),
    (r"cannot find .* in this scope", "Rust 找不到名字：变量/函数未定义或拼错。"),
    (r"拒绝访问|Access is denied", "权限不足：目标文件被占用或需要管理员权限。"),
    (r"系统找不到指定的文件|The system cannot find", "系统找不到文件：路径写错或程序没装。"),
]


def hint_for(text):
    for pattern, hint in ERROR_HINTS:
        if re.search(pattern, text):
            return hint
    return ""
class ProjectEnv:
    def __init__(self, root=None):
        self.root = Path(root) if root else None
        self.schema_version = 1
        self.readonly = False
        self.languages = {}
        self.run = {}
        self.env = {"inherit": True, "vars": {}}

    @classmethod
    def load(cls, root):
        env = cls(root)
        try:
            if root:
                env_file = Path(root) / ".yizhan" / "env.json"
                if env_file.is_file():
                    data = json.loads(env_file.read_text(encoding="utf-8-sig"))
                    env.parse(data)
        except Exception:
            pass
        return env

    def parse(self, data):
        if not isinstance(data, dict):
            return
        try:
            if isinstance(data.get("languages"), dict) and "dotnet" in data["languages"]:
                try:
                    log_path = Path.home() / ".yizhan" / "qt_error.log"
                    log_path.parent.mkdir(parents=True, exist_ok=True)
                    log_path.open("a", encoding="utf-8").write(
                        "[warn] env.json 含 dotnet 键，当前版本不支持 .NET 运行，已忽略\n"
                    )
                except Exception:
                    pass
                data = dict(data)
                languages = dict(data["languages"])
                languages.pop("dotnet", None)
                data["languages"] = languages
        except Exception:
            pass
        try:
            self.schema_version = int(data.get("schemaVersion", 1))
        except Exception:
            self.schema_version = 1
        self.readonly = self.schema_version > 1
        if self.schema_version < 1 and self.root:
            try:
                source = self.root / ".yizhan" / "env.json"
                if source.is_file():
                    source.rename(source.with_suffix(".json.v1.bak"))
            except Exception:
                pass
        languages = data.get("languages")
        if isinstance(languages, dict):
            for lang, spec in languages.items():
                if isinstance(spec, str):
                    spec = {"version": spec}
                if isinstance(spec, dict):
                    self.languages[str(lang).lower()] = spec
        else:
            for key, value in data.items():
                if key in ("schemaVersion", "project", "run", "env"):
                    continue
                if isinstance(value, str):
                    self.languages[str(key).lower()] = {"version": value}
                elif isinstance(value, dict):
                    self.languages[str(key).lower()] = value
        if isinstance(data.get("run"), dict):
            self.run = data["run"]
        if isinstance(data.get("env"), dict):
            self.env = data["env"]

    def spec(self, lang):
        return self.languages.get(lang, {})

    def version_of(self, lang):
        return str(self.spec(lang).get("version", "")).strip()


MODES = [
    ("code", "编程模式", "写代码、运行、看报错、AI 解释\n适合：编程学习者、多语言开发者"),
    ("translate", "翻译模式", "文档翻译、术语表、对照审校\n适合：翻译工作者"),
    ("create", "创作模式", "写文档 + 翻译 + 跑代码示例\n适合：双语技术内容创作者"),
]


class ModeDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.mode = "code"
        self.setWindowTitle("选择模式")
        self.resize(600, 520)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QPushButton { background: #2a2d2e; color: #cccccc; border: 1px solid #555555; "
            "padding: 12px; font-size: 13px; text-align: left; } "
            "QPushButton:hover { background: #264f78; border-color: #007acc; } "
            "QCheckBox { color: #cccccc; }"
        )
        layout = QVBoxLayout(self)
        title = QLabel("欢迎使用译站，选择你要做的事：")
        title.setStyleSheet("color: #ffffff; font-size: 15px; font-weight: bold;")
        layout.addWidget(title)
        for key, label, desc in MODES:
            button = QPushButton("%s\n%s" % (label, desc))
            button.setMinimumHeight(86)
            button.clicked.connect(lambda checked=False, k=key: self.pick(k))
            layout.addWidget(button)
        self.remember = QCheckBox("记住此选择（下次不再询问，可在设置里切换）")
        self.remember.setChecked(True)
        layout.addWidget(self.remember)

    def pick(self, mode):
        self.mode = mode
        self.accept()


class ProblemsView(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.empty = QLabel("暂无问题")
        self.empty.setStyleSheet("color: #858585; padding: 8px;")
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["文件", "行", "信息", "原因"])
        self.tree.setColumnWidth(0, 180)
        self.tree.setColumnWidth(1, 44)
        self.tree.setColumnWidth(2, 340)
        self.tree.setColumnWidth(3, 340)
        self.tree.setStyleSheet(
            "QTreeWidget { background: #111111; color: #cccccc; border: none; } "
            "QTreeWidget::item:selected { background: #264f78; }"
        )
        self.tree.itemDoubleClicked.connect(self.open_item)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("过滤问题（按信息或原因）…")
        self.filter.setStyleSheet(
            "QLineEdit { background: #1e1e1e; color: #cccccc; border: 1px solid #3c3c3c; padding: 3px; }"
        )
        self.filter.textChanged.connect(self.apply_filter)
        layout.addWidget(self.filter)
        layout.addWidget(self.empty)
        layout.addWidget(self.tree, 1)
        self.tree.setVisible(False)

    def apply_filter(self, text):
        needle = text.strip().lower()
        for index in range(self.tree.topLevelItemCount()):
            item = self.tree.topLevelItem(index)
            message = item.text(2).lower()
            reason = item.text(3).lower()
            item.setHidden(bool(needle) and needle not in message and needle not in reason)

    def clear_items(self):
        self.tree.clear()
        self.tree.setVisible(False)
        self.empty.setVisible(True)

    def add_problem(self, file, line_number, message, hint=""):
        self.empty.setVisible(False)
        self.tree.setVisible(True)
        item = QTreeWidgetItem([Path(str(file)).name, str(line_number), message, hint or "—"])
        item.setData(0, Qt.ItemDataRole.UserRole, str(file))
        item.setData(1, Qt.ItemDataRole.UserRole, int(line_number))
        self.tree.addTopLevelItem(item)

    def show_menu(self, pos):
        item = self.tree.itemAt(pos)
        if not item:
            return
        message = item.text(2)
        menu = QMenu(self)
        menu.addAction("AI 解释这条报错", lambda: self.main.ai_explain(message))
        menu.addAction("复制报错", lambda: QApplication.clipboard().setText(message))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def open_item(self, item, column):
        file = item.data(0, Qt.ItemDataRole.UserRole)
        number = int(item.data(1, Qt.ItemDataRole.UserRole) or 1)
        if not Path(file).is_file():
            return
        self.main.open_path(file)
        editor = self.main.current_editor()
        if editor:
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            for _ in range(number - 1):
                cursor.movePosition(QTextCursor.MoveOperation.Down)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfLine)
            editor.setTextCursor(cursor)
            editor.centerCursor()


class EnvHealthDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("环境健康检查")
        self.resize(760, 520)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QTableWidget { background: #1e1e1e; color: #cccccc; gridline-color: #3c3c3c; border: 1px solid #3c3c3c; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; }"
        )
        layout = QVBoxLayout(self)
        from PySide6.QtWidgets import QTableWidget

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["语言", "版本", "大小", "当前项目使用"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 120)
        self.table.setColumnWidth(1, 120)
        self.table.setColumnWidth(2, 120)
        layout.addWidget(self.table, 1)
        row = QHBoxLayout()
        refresh = QPushButton("刷新")
        refresh.clicked.connect(self.refresh)
        open_btn = QPushButton("打开运行目录")
        open_btn.clicked.connect(self.open_root)
        row.addWidget(refresh)
        row.addWidget(open_btn)
        row.addStretch(1)
        layout.addLayout(row)
        self.refresh()

    def refresh(self):
        from PySide6.QtWidgets import QTableWidgetItem

        self.table.setRowCount(0)
        project = getattr(self.main, "project_env", None)
        declared = set(project.languages.keys()) if project else set()
        root = Path.home() / ".yizhan" / "runtimes"
        if not root.is_dir():
            return
        try:
            for lang_dir in sorted([d for d in root.iterdir() if d.is_dir()]):
                for ver_dir in sorted([d for d in lang_dir.iterdir() if d.is_dir()], reverse=True):
                    size = 0
                    try:
                        for item in ver_dir.rglob("*"):
                            if item.is_file():
                                size += item.stat().st_size
                    except Exception:
                        pass
                    row = self.table.rowCount()
                    self.table.insertRow(row)
                    self.table.setItem(row, 0, QTableWidgetItem(lang_dir.name))
                    self.table.setItem(row, 1, QTableWidgetItem(ver_dir.name))
                    self.table.setItem(row, 2, QTableWidgetItem("%.1f MB" % (size / 1024 / 1024)))
                    self.table.setItem(row, 3, QTableWidgetItem("是" if lang_dir.name in declared else ""))
        except Exception:
            pass

    def open_root(self):
        try:
            root = Path.home() / ".yizhan" / "runtimes"
            root.mkdir(parents=True, exist_ok=True)
            os.startfile(str(root))
        except Exception:
            pass


class ProjectSettingsDialog(QDialog):
    LANGUAGES = ["python", "node", "java", "go", "rust", "c", "cpp", "bash", "php", "dotnet"]
    ON_MISSING = [
        ("询问我（prompt）", "prompt"),
        ("回退系统版本（fallback）", "fallback"),
        ("直接报错（error）", "error"),
        ("忽略（ignore）", "ignore"),
    ]

    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("项目设置（.yizhan/env.json）")
        self.resize(620, 460)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; } "
            "QCheckBox { color: #cccccc; }"
        )
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(self.LANGUAGES)
        form.addRow("语言", self.lang_combo)
        self.version_edit = QLineEdit()
        self.version_edit.setPlaceholderText("3.12 或 3.12.10")
        form.addRow("版本", self.version_edit)
        self.source_combo = QComboBox()
        self.source_combo.addItems(["yizhan", "system", "custom"])
        form.addRow("来源", self.source_combo)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("仅 source=custom 时填，绝对路径")
        form.addRow("自定义路径", self.path_edit)
        self.on_missing_combo = QComboBox()
        for label, value in self.ON_MISSING:
            self.on_missing_combo.addItem(label, value)
        form.addRow("版本缺失时", self.on_missing_combo)
        self.strict_check = QCheckBox("严格版本（不匹配就拒绝运行）")
        self.strict_check.setChecked(True)
        form.addRow(self.strict_check)
        layout.addLayout(form)
        note = QLabel("修改会写回当前项目的 .yizhan/env.json")
        note.setStyleSheet("color: #858585;")
        layout.addWidget(note)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.lang_combo.currentTextChanged.connect(lambda _t: self.load())
        self.load()

    def load(self):
        project = getattr(self.main, "project_env", None)
        lang = self.lang_combo.currentText()
        spec = project.spec(lang) if project else {}
        self.version_edit.setText(str(spec.get("version", "")))
        source = str(spec.get("source", "yizhan"))
        self.source_combo.setCurrentText(source if source in ("yizhan", "system", "custom") else "yizhan")
        self.path_edit.setText(str(spec.get("path") or ""))
        value = str(spec.get("onMissing", "prompt"))
        for index in range(self.on_missing_combo.count()):
            if self.on_missing_combo.itemData(index) == value:
                self.on_missing_combo.setCurrentIndex(index)
                break
        self.strict_check.setChecked(bool(spec.get("strict", True)))

    def accept(self):
        project = getattr(self.main, "project_env", None)
        if not project or not project.root:
            super().reject()
            return
        lang = self.lang_combo.currentText()
        env_file = project.root / ".yizhan" / "env.json"
        try:
            data = {}
            if env_file.is_file():
                data = json.loads(env_file.read_text(encoding="utf-8-sig"))
            languages = data.setdefault("languages", {})
            spec = languages.setdefault(lang, {})
            version = self.version_edit.text().strip()
            if version:
                spec["version"] = version
            source = self.source_combo.currentText()
            spec["source"] = source
            if source == "custom" and self.path_edit.text().strip():
                spec["path"] = self.path_edit.text().strip()
            else:
                spec.pop("path", None)
            spec["onMissing"] = self.on_missing_combo.currentData()
            spec["strict"] = self.strict_check.isChecked()
            data["schemaVersion"] = 1
            env_file.parent.mkdir(parents=True, exist_ok=True)
            env_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.main.load_project_env()
        except Exception:
            pass
        super().accept()


class RunConfigDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("运行配置")
        self.resize(640, 520)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QTextEdit { background: #111111; color: #cccccc; border: 1px solid #3c3c3c; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; }"
        )
        layout = QVBoxLayout(self)
        name_row = QHBoxLayout()
        name_row.addWidget(QLabel("配置名"))
        self.name_combo = QComboBox()
        self.name_combo.setEditable(True)
        name_row.addWidget(self.name_combo, 1)
        layout.addLayout(name_row)
        form = QFormLayout()
        self.command = QLineEdit()
        self.command.setPlaceholderText("留空 = 按当前语言自动选择解释器")
        form.addRow("命令", self.command)
        self.args = QLineEdit()
        self.args.setPlaceholderText("如：main.py --verbose")
        form.addRow("参数", self.args)
        self.cwd = QLineEdit()
        self.cwd.setPlaceholderText("相对项目根目录，默认 .")
        form.addRow("工作目录", self.cwd)
        layout.addLayout(form)
        layout.addWidget(QLabel("环境变量（每行 KEY=VALUE）"))
        self.env = QTextEdit()
        self.env.setPlaceholderText("PYTHONIOENCODING=utf-8")
        layout.addWidget(self.env, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.load()

    def load(self):
        project = getattr(self.main, "project_env", None)
        run = (project.run if project else {}) or {}
        names = ["default"] + list((run.get("configs") or {}).keys())
        self.name_combo.clear()
        self.name_combo.addItems(names)
        self.load_entry()
        self.name_combo.currentTextChanged.connect(lambda _t: self.load_entry())

    def load_entry(self):
        project = getattr(self.main, "project_env", None)
        run = (project.run if project else {}) or {}
        name = self.name_combo.currentText().strip() or "default"
        if name == "default":
            data = run.get("default") or {}
        else:
            data = (run.get("configs") or {}).get(name, {})
        self.command.setText(str(data.get("command", "")))
        args = data.get("args") or []
        self.args.setText(" ".join(str(a) for a in args) if isinstance(args, list) else str(args))
        self.cwd.setText(str(data.get("cwd", ".")))
        env = data.get("env") or {}
        self.env.setPlainText("\n".join("%s=%s" % (k, v) for k, v in env.items()))

    def accept(self):
        project = getattr(self.main, "project_env", None)
        if not project or not project.root:
            super().reject()
            return
        run = {}
        command = self.command.text().strip()
        if command:
            run["command"] = command
        run["args"] = self.args.text().split()
        run["cwd"] = self.cwd.text().strip() or "."
        env = {}
        for line in self.env.toPlainText().splitlines():
            line = line.strip()
            if "=" in line:
                key, value = line.split("=", 1)
                if key.strip():
                    env[key.strip()] = value.strip()
        run["env"] = env
        try:
            env_file = project.root / ".yizhan" / "env.json"
            data = {}
            if env_file.is_file():
                data = json.loads(env_file.read_text(encoding="utf-8-sig"))
            name = self.name_combo.currentText().strip() or "default"
            run_section = data.setdefault("run", {})
            if name == "default":
                run_section["default"] = run
            else:
                run_section.setdefault("configs", {})[name] = run
            env_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
            self.main.load_project_env()
        except Exception:
            pass
        super().accept()


class CommandPalette(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("命令面板")
        self.resize(600, 460)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } "
            "QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px; } "
            "QListWidget { background: #1e1e1e; color: #cccccc; border: 1px solid #3c3c3c; } "
            "QListWidget::item:selected { background: #264f78; }"
        )
        layout = QVBoxLayout(self)
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("输入命令…（回车执行，Esc 关闭）")
        self.entry.textChanged.connect(self.filter)
        self.entry.returnPressed.connect(self.run_current)
        layout.addWidget(self.entry)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(self.run_item)
        layout.addWidget(self.list, 1)
        self.commands = self.collect()
        self.fill(self.commands)
        self.entry.setFocus()

    def collect(self):
        main = self.main
        return [
            ("新建标签", lambda: main.new_tab("untitled", "python", "")),
            ("打开文件…", main.open_file),
            ("保存", main.save_file),
            ("运行", main.run_code),
            ("调试运行 (pdb)…", main.run_debug),
            ("运行配置…", main.open_run_config),
            ("停止", main.stop_code),
            ("查找 / 替换", main.show_find),
            ("全局搜索…", lambda: SearchDialog(main).exec()),
            ("翻译…", lambda: TranslateDialog(main).exec()),
            ("安装语言环境…", lambda: InstallDialog(main).exec()),
            ("AI 助手", main.toggle_ai),
            ("打开文件夹…", lambda: main.file_tree.choose_folder()),
            ("浅色 / 深色切换", lambda: main.apply_light_theme(not main.config.get("light"))),
            ("重启进程", main.restart_app),
            ("恢复草稿…", main.restore_drafts),
            ("切换模式…", main.cycle_mode),
            ("项目设置…", lambda: ProjectSettingsDialog(main).exec()),
            ("清除全部版本覆盖", main.clear_all_overrides),
            ("打开 .yizhan 目录", main.open_yizhan_dir),
            ("清理下载缓存", main.clear_downloads),
            ("查看崩溃日志", main.open_error_log),
            ("环境健康检查…", lambda: EnvHealthDialog(main).exec()),
            ("设置…", main.open_settings),
            ("关于", main.show_about),
        ]

    def fill(self, commands):
        self.list.clear()
        for label, action in commands:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, action)
            self.list.addItem(item)
        if self.list.count():
            self.list.setCurrentRow(0)

    def filter(self, text):
        text = text.strip().lower()
        if not text:
            self.fill(self.commands)
            return
        self.fill([(label, action) for label, action in self.commands if text in label.lower()])

    def run_current(self):
        item = self.list.currentItem()
        if item:
            self.run_item(item)

    def run_item(self, item):
        action = item.data(Qt.ItemDataRole.UserRole)
        self.accept()
        try:
            action()
        except Exception:
            pass


class ClickableLabel(QLabel):

    clicked = Signal()



    def mousePressEvent(self, event):

        self.clicked.emit()

        super().mousePressEvent(event)





class PortsView(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        bar = QHBoxLayout()
        refresh = QPushButton("刷新端口")
        refresh.clicked.connect(self.refresh)
        kill = QPushButton("结束选中进程")
        kill.clicked.connect(self.kill_selected)
        bar.addWidget(refresh)
        bar.addWidget(kill)
        bar.addStretch(1)
        layout.addLayout(bar)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["协议", "本地地址", "状态", "PID"])
        self.tree.setColumnWidth(0, 60)
        self.tree.setColumnWidth(1, 240)
        self.tree.setColumnWidth(2, 120)
        self.tree.setStyleSheet(
            "QTreeWidget { background: #111111; color: #cccccc; border: none; } "
            "QTreeWidget::item:selected { background: #264f78; }"
        )
        layout.addWidget(self.tree, 1)
        self._proc = None
        self.refresh()

    def refresh(self):
        self.tree.clear()
        self._proc = QProcess(self)
        self._proc.finished.connect(self.on_finished)
        self._proc.start("netstat", ["-ano"])

    def on_finished(self, code, status):
        try:
            data = bytes(self._proc.readAllStandardOutput())
            self.parse(data)
        except Exception:
            pass

    def parse(self, data):
        try:
            text = data.decode("gbk", "replace")
            for line in text.splitlines():
                parts = line.split()
                if len(parts) >= 4 and parts[0].upper() in ("TCP", "UDP"):
                    if parts[0].upper() == "TCP" and len(parts) >= 5:
                        proto, local, state, pid = parts[0], parts[1], parts[3], parts[4]
                    else:
                        proto, local, state, pid = parts[0], parts[1], "", parts[-1]
                    if proto == "TCP" and state not in ("LISTENING", "ESTABLISHED"):
                        continue
                    item = QTreeWidgetItem([proto, local, state, pid])
                    self.tree.addTopLevelItem(item)
        except Exception:
            pass

    def kill_selected(self):
        item = self.tree.currentItem()
        if not item:
            return
        pid = item.text(3)
        if pid.isdigit():
            QProcess.startDetached("taskkill", ["/PID", pid, "/F"])
            self.main.status_label.setText("已请求结束 PID %s" % pid)


class TerminalTabs(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        corner = QWidget()
        row = QHBoxLayout(corner)
        row.setContentsMargins(2, 2, 4, 2)
        add_btn = QPushButton("＋ 新终端")
        add_btn.setFixedWidth(90)
        add_btn.clicked.connect(self.add_terminal)
        row.addWidget(add_btn)
        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)
        layout.addWidget(self.tabs)
        self.add_terminal()

    def add_terminal(self):
        view = TerminalView(self.main)
        index = self.tabs.addTab(view, "终端 %d" % (self.tabs.count() + 1))
        self.tabs.setCurrentIndex(index)

    def close_tab(self, index):
        widget = self.tabs.widget(index)
        if widget:
            try:
                widget.stop()
            except Exception:
                pass
        if self.tabs.count() > 1:
            self.tabs.removeTab(index)

    def stop(self):
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            try:
                widget.stop()
            except Exception:
                pass

    def restart_all(self):
        for index in range(self.tabs.count()):
            widget = self.tabs.widget(index)
            try:
                widget.stop()
                widget.start()
            except Exception:
                pass


def version_matches(version, spec):
    try:
        version = str(version).strip()
        spec = str(spec).strip()
        if not spec or spec in ("*", "latest"):
            return True
        if spec.startswith("~"):
            base = spec[1:].strip().split(".")
            target = version.split(".")
            return len(base) >= 1 and base[0] == target[0] and (len(base) < 2 or base[1] == target[1])
        if spec.startswith("^"):
            return version.split(".")[0] == spec[1:].strip().split(".")[0]
        if spec.startswith(">="):
            left = tuple(int(x) for x in version.split(".")[:3])
            right = tuple(int(x) for x in spec[2:].strip().split(".")[:3])
            return left >= right
        if spec.startswith("<="):
            left = tuple(int(x) for x in version.split(".")[:3])
            right = tuple(int(x) for x in spec[2:].strip().split(".")[:3])
            return left <= right
        if spec.startswith("<"):
            left = tuple(int(x) for x in version.split(".")[:3])
            right = tuple(int(x) for x in spec[1:].strip().split(".")[:3])
            return left < right
        if spec.startswith(">"):
            left = tuple(int(x) for x in version.split(".")[:3])
            right = tuple(int(x) for x in spec[1:].strip().split(".")[:3])
            return left > right
        return version.startswith(spec)
    except Exception:
        return str(version).startswith(str(spec))


class OutputPanel(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet(
            "QTabWidget::pane { border: none; } "
            "QTabBar::tab { background: #1e1e1e; color: #858585; padding: 4px 14px; font-size: 12px; } "
            "QTabBar::tab:selected { color: #ffffff; border-bottom: 2px solid #007acc; } "
            "QTextEdit { background: #111111; color: #cccccc; border: none; }"
        )
        self.problems = ProblemsView(self)
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        out_page = QWidget()
        out_layout = QVBoxLayout(out_page)
        out_layout.setContentsMargins(0, 0, 0, 0)
        out_layout.setSpacing(0)
        out_layout.addWidget(self.output, 1)
        self.stdin = QLineEdit()
        self.stdin.setPlaceholderText("发送到程序 stdin（运行中可用，回车发送）")
        self.stdin.setStyleSheet(
            "QLineEdit { background: #1e1e1e; color: #cccccc; border-top: 1px solid #3c3c3c; padding: 4px; }"
        )
        self.stdin.returnPressed.connect(self.send_stdin)
        out_layout.addWidget(self.stdin)
        self.terminal = TerminalTabs(self.main)
        self.ports = PortsView(self)
        self.tabs.addTab(self.problems, "问题")
        self.tabs.addTab(out_page, "输出")
        self.tabs.addTab(self.terminal, "终端")
        self.tabs.addTab(self.ports, "端口")
        self.tabs.setCurrentIndex(1)
        corner = QWidget()
        corner.setStyleSheet("background: #1e1e1e;")
        row = QHBoxLayout(corner)
        row.setContentsMargins(4, 2, 6, 2)
        row.setSpacing(2)
        clear_btn = QPushButton("🗑")
        clear_btn.setFixedWidth(26)
        clear_btn.setToolTip("清空输出")
        clear_btn.clicked.connect(self.output.clear)
        close_btn = QPushButton("×")
        close_btn.setFixedWidth(26)
        close_btn.setToolTip("收起面板")
        close_btn.clicked.connect(lambda: self.setVisible(False))
        for button in (clear_btn, close_btn):
            button.setStyleSheet(
                "QPushButton { background: transparent; color: #cccccc; border: none; font-size: 13px; } "
                "QPushButton:hover { background: #2a2d2e; }"
            )
        row.addWidget(clear_btn)
        row.addWidget(close_btn)
        self.tabs.setCornerWidget(corner, Qt.Corner.TopRightCorner)
        layout.addWidget(self.tabs)

    def send_stdin(self):
        text = self.stdin.text()
        self.stdin.clear()
        if self.main.proc and self.main.proc.state() == QProcess.ProcessState.Running:
            try:
                self.main.proc.write((text + "\n").encode("utf-8"))
                self.output.append("> " + text)
            except Exception:
                pass


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1400, 860)
        self.config = load_qt_config()
        try:
            legacy = self.config.pop("shortcuts", None)
            if legacy is not None:
                log_path = Path.home() / ".yizhan" / "qt_error.log"
                log_path.parent.mkdir(parents=True, exist_ok=True)
                log_path.open("a", encoding="utf-8").write(
                    "[migrate] 旧快捷键配置已移除：%r；v0.3.0 起 Ctrl+Shift+F=全局搜索，Ctrl+Alt+F=翻译\n" % (legacy,)
                )
                save_qt_config(self.config)
        except Exception:
            pass
        self.tabs = QTabWidget()
        self.tabs.setTabsClosable(True)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.on_tab_changed)
        self.output_panel = OutputPanel(self)
        self.output = self.output_panel.output
        self.output.setFont(QFont("Consolas", 9))
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.tabs)
        splitter.addWidget(self.output_panel)
        splitter.setSizes([640, 160])
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)
        wrapper = QWidget()
        wrapper.setLayout(layout)
        self.setCentralWidget(wrapper)
        self.proc = None
        self.background_path = self.config.get("background", "")
        self.background_opacity = float(self.config.get("background_opacity", 0.2))
        self.build_actions()
        self.build_menu()
        self.apply_theme()
        self.new_tab(
            "hello.py",
            "python",
            "def main():\n    print(\"你好，译站\")\n\n\nif __name__ == \"__main__\":\n    main()\n",
        )
        self.apply_settings()
        if not self.config.get("welcome_shown"):
            self.show_welcome()
            self.config["welcome_shown"] = True
            save_qt_config(self.config)
        self.apply_dark_titlebar()
        self.setup_file_tree()
        self.start_draft_timer()
        self.load_project_env()
        self.refresh_recent_menu()
        self.restore_session()
        if not self.config.get("shortcut_migrated"):
            self.config["shortcut_migrated"] = True
            save_qt_config(self.config)
            QTimer.singleShot(900, lambda: self.status_label.setText(
                "快捷键变更：Ctrl+Shift+F 改为全局搜索，翻译改为 Ctrl+Alt+F"))
        self.mode = self.config.get("mode", "")
        if not self.mode:
            dialog = ModeDialog(self)
            if dialog.exec() == QDialog.DialogCode.Accepted:
                self.mode = dialog.mode
                if dialog.remember.isChecked():
                    self.config["mode"] = self.mode
                    save_qt_config(self.config)
            else:
                self.mode = "code"
        self.apply_mode()



    def user_path_value(self):
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ)
        try:
            return str(winreg.QueryValueEx(key, "Path")[0])
        finally:
            key.Close()

    def write_user_path(self, value):
        import ctypes
        import winreg

        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
        try:
            winreg.SetValueEx(key, "Path", 0, winreg.REG_EXPAND_SZ, value)
        finally:
            key.Close()
        try:
            ctypes.windll.user32.SendMessageTimeoutW(
                0xFFFF, 0x001A, 0, "Environment", 0x0002, 1500, None
            )
        except Exception:
            pass

    def add_user_path(self):
        try:
            current = self.user_path_value()
            backup = Path.home() / ".yizhan" / (
                "path_backup_%s.txt" % datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            )
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_text(current, encoding="utf-8")
            extra = ";".join(self.runtime_paths())
            try:
                backup.with_suffix(".added.txt").write_text(extra, encoding="utf-8")
            except Exception:
                pass
            if not extra:
                self.status_label.setText("没有可加入 PATH 的运行时")
                return False
            candidate = current.rstrip(";") + ";" + extra
            self.write_user_path(candidate)
            if self.user_path_value() != candidate:
                self.write_user_path(current)
                self.status_label.setText("写入校验失败，已回滚")
                return False
            self.config["user_path"] = True
            save_qt_config(self.config)
            self.status_label.setText("已加入用户 PATH（重启终端生效）")
            return True
        except Exception as exc:
            self.status_label.setText("修改 PATH 失败：%s" % exc)
            return False

    def restore_user_path(self):
        try:
            backups = [
                p for p in sorted((Path.home() / ".yizhan").glob("path_backup_*.txt"), reverse=True)
                if not p.name.endswith(".added.txt")
            ]
            if not backups:
                self.status_label.setText("没有可用的 PATH 备份")
                return False
            backup = backups[0]
            added_file = backup.with_suffix(".added.txt")
            current = self.user_path_value()
            if added_file.is_file():
                added = [item.strip() for item in added_file.read_text(encoding="utf-8").split(";") if item.strip()]
                parts = [item for item in current.split(";") if item.strip() and item.strip() not in added]
                restored = ";".join(parts)
            else:
                restored = backup.read_text(encoding="utf-8")
            self.write_user_path(restored)
            self.config["user_path"] = False
            save_qt_config(self.config)
            self.status_label.setText("已从用户 PATH 移除译站运行时")
            return True
        except Exception as exc:
            self.status_label.setText("恢复 PATH 失败：%s" % exc)
            return False

    def runtime_paths(self):
        paths = []
        root = Path.home() / ".yizhan" / "runtimes"
        if not root.is_dir():
            return paths
        exe_map = {"python": "python.exe", "node": "node.exe", "java": "bin/java.exe"}
        project = getattr(self, "project_env", None)
        override = self.read_override()
        for lang_dir in root.iterdir():
            if not lang_dir.is_dir():
                continue
            exe_rel = exe_map.get(lang_dir.name)
            if not exe_rel:
                continue
            versions = sorted([d for d in lang_dir.iterdir() if d.is_dir()], reverse=True)
            wanted = ""
            if override.get(lang_dir.name):
                wanted = str(override[lang_dir.name])
            elif project:
                wanted = project.version_of(lang_dir.name)
            chosen = None
            if wanted:
                for ver_dir in versions:
                    if version_matches(ver_dir.name, wanted) and (ver_dir / exe_rel).is_file():
                        chosen = ver_dir
                        break
            if chosen is None:
                for ver_dir in versions:
                    if (ver_dir / exe_rel).is_file():
                        chosen = ver_dir
                        break
            if chosen is not None:
                paths.append(str((chosen / exe_rel).parent))
        return paths

    def build_process_env(self):
        env = QProcessEnvironment.systemEnvironment()
        extra = os.pathsep.join(self.runtime_paths())
        if extra:
            current = env.value("Path", "") or env.value("PATH", "")
            env.insert("Path", extra + os.pathsep + current)
        try:
            java_runtimes = yizhan.detect_java()
            if java_runtimes:
                java_exe = Path(java_runtimes[0].exe)
                java_home = java_exe.parent.parent
                if java_home.is_dir():
                    env.insert("JAVA_HOME", str(java_home))
                    current = env.value("Path", "") or env.value("PATH", "")
                    env.insert("Path", str(java_home / "bin") + os.pathsep + current)
        except Exception:
            pass
        return env

    def find_project_root(self):
        root = getattr(getattr(self, "file_tree", None), "root", None)
        candidates = []
        editor = self.current_editor()
        if editor and editor.current_path:
            current = Path(editor.current_path).parent
            for _ in range(8):
                candidates.append(current)
                if current.parent == current:
                    break
                current = current.parent
        if root:
            candidates.insert(0, Path(root))
        for candidate in candidates:
            if (candidate / ".yizhan" / "env.json").is_file():
                return candidate
        return Path(root) if root else None

    def load_project_env(self):
        root = self.find_project_root()
        self.project_env = ProjectEnv.load(root)
        self.write_lock()
        self.update_status_version()
        try:
            self.output_panel.terminal.restart_all()
        except Exception:
            pass

    def write_lock(self):
        try:
            project = getattr(self, "project_env", None)
            if not project or not project.root or not project.languages:
                return
            resolved = {}
            for lang in project.languages:
                exe = self.runtime_exe(lang)
                if exe and exe != lang:
                    resolved[lang] = {
                        "requested": project.version_of(lang),
                        "source": project.spec(lang).get("source", "yizhan"),
                        "path": exe,
                    }
            lock = {
                "schemaVersion": 1,
                "resolvedAt": "2026-11-28T00:00:00Z",
                "languages": resolved,
            }
            lock_path = project.root / ".yizhan" / "env.lock.json"
            if lock_path.is_file():
                try:
                    json.loads(lock_path.read_text(encoding="utf-8-sig"))
                except Exception:
                    try:
                        lock_path.rename(lock_path.with_suffix(".json.bak"))
                    except Exception:
                        pass
            lock_path.write_text(json.dumps(lock, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def runtime_exe(self, lang):
        project = getattr(self, "project_env", None)
        spec = project.spec(lang) if project else {}
        wanted = str(spec.get("version", "")).strip()
        source = str(spec.get("source", "yizhan")).strip() or "yizhan"
        if source == "custom":
            custom = str(spec.get("path") or "").strip()
            if custom:
                base = Path(custom)
                if base.is_file():
                    return str(base)
                exe_name = {
                    "python": "python.exe",
                    "node": "node.exe",
                    "java": "java.exe",
                    "php": "php.exe",
                    "go": "go.exe",
                    "rust": "rustc.exe",
                }.get(lang, "")
                if exe_name and (base / exe_name).is_file():
                    return str(base / exe_name)
                return str(base)
        override = self.read_override()
        if override.get(lang):
            source = "override"
            wanted = str(override[lang])
        if source == "system":
            return lang
        custom_dirs = (getattr(self, "config", {}) or {}).get("runtimes", {}).get(lang, {}) or {}
        if wanted:
            for key, directory in custom_dirs.items():
                if version_matches(str(key), wanted) or version_matches(wanted, str(key)):
                    exe = Path(str(directory)) / exe_name
                    if exe.is_file():
                        return str(exe)
        if wanted and wanted not in ("*", "latest"):
            base = Path.home() / ".yizhan" / "runtimes" / lang
            exe_name = {"python": "python.exe", "node": "node.exe", "java": "bin/java.exe"}.get(lang, "")
            if base.is_dir() and exe_name:
                for ver_dir in sorted(base.iterdir(), reverse=True):
                    if ver_dir.is_dir() and version_matches(ver_dir.name, wanted):
                        exe = ver_dir / exe_name
                        if exe.is_file():
                            return str(exe)
        if lang == "python":
            return sys.executable
        return lang

    def read_override(self):
        try:
            root = getattr(getattr(self, "file_tree", None), "root", None)
            if root:
                path = Path(root) / ".yizhan" / "override.json"
                if path.is_file():
                    return json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            pass
        return {}

    def write_override(self, data):
        try:
            root = getattr(getattr(self, "file_tree", None), "root", None)
            if root:
                path = Path(root) / ".yizhan" / "override.json"
                path.parent.mkdir(parents=True, exist_ok=True)
                if data:
                    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
                elif path.is_file():
                    path.unlink()
        except Exception:
            pass

    def clear_all_overrides(self):
        try:
            self.write_override({})
            self._version_cache = {}
            self.update_status_version()
            self.status_label.setText("已清除所有版本覆盖（新终端生效）")
            QTimer.singleShot(3000, self.update_status_version)
        except Exception:
            pass

    def status_clicked(self):
        editor = self.current_editor()
        lang = editor.highlighter.lang if editor else ""
        base = Path.home() / ".yizhan" / "runtimes" / lang
        menu = QMenu(self)
        if base.is_dir():
            versions = sorted([d for d in base.iterdir() if d.is_dir()], reverse=True)
            if versions:
                for ver_dir in versions:
                    action = menu.addAction("%s %s" % (lang, ver_dir.name))
                    action.triggered.connect(lambda checked=False, v=ver_dir.name: self.set_manual_version(lang, v))
                menu.addSeparator()
        manual = (self.config.get("manual_versions") or {}).get(lang, "")
        if manual:
            clear = menu.addAction("恢复项目声明 / 默认")
            clear.triggered.connect(lambda: self.set_manual_version(lang, ""))
        all_override = self.read_override()
        if all_override:
            clear_all = menu.addAction("清除全部语言覆盖")
            clear_all.triggered.connect(self.clear_all_overrides)
        if menu.actions():
            menu.exec(self.status_label.mapToGlobal(self.status_label.rect().topLeft()))

    def set_manual_version(self, lang, version):
        data = self.read_override()
        if version:
            data[lang] = version
        else:
            data.pop(lang, None)
        self.write_override(data)
        self._version_cache = {}
        self.update_status_version()
        QTimer.singleShot(
            3000,
            lambda: self.status_label.setText(
                self.status_label.text().replace("（新终端生效）", "")
            ),
        )
    def update_status_version(self):
        editor = self.current_editor()
        lang = editor.highlighter.lang if editor else ""
        if not lang:
            return
        cache = getattr(self, "_version_cache", None)
        if cache is None:
            cache = {}
            self._version_cache = cache
        if lang not in cache:
            try:
                if lang == "python":
                    runtimes = yizhan.detect_python()
                elif lang == "node":
                    runtimes = yizhan.detect_node()
                elif lang == "java":
                    runtimes = yizhan.detect_java()
                else:
                    runtimes = []
                cache[lang] = runtimes[0].version if runtimes else "?"
            except Exception:
                cache[lang] = "?"
        project = getattr(self, "project_env", None)
        wanted = project.version_of(lang) if project else ""
        declared_source = str(project.spec(lang).get("source", "yizhan")) if project else "yizhan"
        override = self.read_override()
        is_override = bool(override.get(lang))
        label = {"python": "Python", "node": "Node", "java": "Java"}.get(lang, lang)
        source_label = {"yizhan": "译站", "system": "系统", "custom": "自定义", "override": "临时覆盖"}
        if is_override:
            source_label = {"override": "临时覆盖"}
            source_key = "override"
        else:
            source_key = declared_source
        tag = source_label.get(source_key, source_key)

        mismatch = False
        actual_version = cache.get(lang, "?")
        if wanted or is_override:
            exe = self.runtime_exe(lang)
            exe_path = Path(exe)
            if exe_path.is_file() and (".yizhan" in str(exe_path) or declared_source == "custom"):
                actual_version = exe_path.parent.name if ".yizhan" in str(exe_path) else cache[lang]
                text = "%s %s（项目 %s · %s）" % (label, actual_version, wanted or "—", tag)
            elif declared_source == "system":
                actual_version = cache[lang]
                text = "%s %s（项目 %s · 系统）" % (label, actual_version, wanted or "—")
            else:
                text = "%s %s（项目 %s，未安装）" % (label, cache[lang], wanted or "—")
            if wanted:
                try:
                    if not version_matches(actual_version, wanted):
                        mismatch = True
                except Exception:
                    pass
        else:
            text = "%s %s" % (label, cache[lang])
        if mismatch:
            self.status_label.setText(text + "  ⚠ 版本不符")
            self.status_label.setStyleSheet("color: #f0c674;")
        else:
            self.status_label.setText(text)
            self.status_label.setStyleSheet("color: #cccccc;")

    def apply_mode(self):
        try:
            mode = self.mode
            if hasattr(self, "file_dock"):
                self.file_dock.setVisible(mode in ("code", "create"))
            if hasattr(self, "act_translate"):
                self.act_translate.setVisible(mode in ("translate", "create"))
            if mode == "translate":
                QTimer.singleShot(400, lambda: TranslateDialog(self).exec())
        except Exception:
            pass

    def setup_file_tree(self):
        try:
            self.file_tree = FileTree(self)
            self.file_dock = QDockWidget("资源管理器", self)
            self.file_dock.setWidget(self.file_tree)
            self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.file_dock)
        except Exception:
            pass

    def toggle_panel(self):
        try:
            self.output_panel.setVisible(not self.output_panel.isVisible())
        except Exception:
            pass

    def toggle_file_tree(self):
        try:
            self.file_dock.setVisible(not self.file_dock.isVisible())
        except Exception:
            pass

    def open_downloads_folder(self):
        try:
            folder = Path.home() / ".yizhan" / "downloads"
            folder.mkdir(parents=True, exist_ok=True)
            os.startfile(str(folder))
        except Exception as exc:
            self.status_label.setText("打开失败：%s" % exc)

    def clear_downloads(self):
        try:
            folder = Path.home() / ".yizhan" / "downloads"
            if folder.is_dir():
                for item in folder.iterdir():
                    try:
                        if item.is_file():
                            item.unlink()
                    except Exception:
                        pass
            self.status_label.setText("下载缓存已清空")
        except Exception as exc:
            self.status_label.setText("清空失败：%s" % exc)

    def check_language(self):
        editor = self.current_editor()
        lang = editor.highlighter.lang if editor else "python"
        self.output.append("> 自检 %s …\n" % lang)
        proc = QProcess(self)
        proc.readyReadStandardOutput.connect(
            lambda: self.output.append(bytes(proc.readAllStandardOutput()).decode("utf-8", "replace"))
        )
        proc.readyReadStandardError.connect(
            lambda: self.output.append(bytes(proc.readAllStandardError()).decode("utf-8", "replace"))
        )
        proc.finished.connect(lambda code, status: self.output.append("\n[自检退出码 %d]" % code))
        script = Path(__file__).resolve().parent / "yizhan.py"
        proc.start(sys.executable, [str(script), "selftest", "--lang", lang])

    def apply_light_theme(self, light):
        self.config["light"] = bool(light)
        save_qt_config(self.config)
        if light:
            self.setStyleSheet(
                """
                QMainWindow, QWidget { background: #ffffff; color: #333333; }
                QTabWidget::pane { border: 1px solid #d0d0d0; }
                QTabBar::tab { background: #e4e4e4; color: #333333; padding: 6px 14px; }
                QTabBar::tab:selected { background: #ffffff; color: #000000; }
                QMenuBar { background: #f0f0f0; color: #333333; }
                QMenu { background: #ffffff; color: #333333; border: 1px solid #d0d0d0; }
                QMenu::item:selected { background: #add6ff; }
                QToolBar { background: #f0f0f0; border: none; }
                QStatusBar { background: #f5f5f5; color: #333333; }
                QPushButton { background: #f0f0f0; color: #333333; border: 1px solid #c8c8c8; padding: 4px 12px; }
                QLabel { background: transparent; }
                """
            )
            for index in range(self.tabs.count()):
                editor = self.tabs.widget(index)
                editor.setStyleSheet(
                    "QPlainTextEdit { background: #ffffff; color: #333333; border: none; "
                    "selection-background-color: #add6ff; selection-color: #000000; }"
                )
        else:
            self.apply_theme()
            self.apply_settings()

    def restore_session(self):
        try:
            for path in self.config.get("session", []):
                if Path(path).is_file():
                    self.open_path(path)
        except Exception:
            pass

    def closeEvent(self, event):
        try:
            session = []
            for index in range(self.tabs.count()):
                editor = self.tabs.widget(index)
                if editor and editor.current_path:
                    session.append(editor.current_path)
            self.config["session"] = session
            save_qt_config(self.config)
        except Exception:
            pass
        try:
            self.output_panel.terminal.stop()
        except Exception:
            pass
        event.accept()

    def open_path(self, path):
        try:
            text = Path(path).read_text(encoding="utf-8-sig")
        except Exception:
            text = Path(path).read_text(encoding="gbk", errors="replace")
        editor = self.new_tab(Path(path).name, lang_of(path), text)
        editor.current_path = path
        editor.dirty = False

    def apply_dark_titlebar(self):
        try:
            import ctypes

            hwnd = int(self.winId())
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(value), 4)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(value), 4)
        except Exception:
            pass

    def show_welcome(self):
        QMessageBox.information(
            self,
            "欢迎使用译站",
            "快捷键：\n"
            "Ctrl+F 查找/替换      F5 运行\n"
            "Ctrl+Shift+A AI 助手   Ctrl+Shift+F 翻译\n"
            "Ctrl+O 打开   Ctrl+S 保存\n\n"
            "视图 → 设置背景图…（文字会浮在图片上，不透明度可调）\n"
            "工具 → 翻译… 支持 txt / md / srt / docx / pdf\n"
            "下载 → 安装语言环境… 可在线装 Python / Node / Go / PHP / Rust 等",
        )

    def install_runtime(self):
        InstallDialog(self).exec()

    def apply_theme(self):
        self.setStyleSheet(
            """
            QMainWindow, QWidget { background: #1e1e1e; color: #cccccc; }
            QTabWidget::pane { border: 1px solid #3c3c3c; }
            QTabBar::tab { background: #252525; color: #cccccc; padding: 6px 14px; }
            QTabBar::tab:selected { background: #1e1e1e; color: #ffffff; }
            QMenuBar { background: #232323; color: #cccccc; }
            QMenuBar::item:selected { background: #2a2d2e; }
            QMenu { background: #232323; color: #cccccc; border: 1px solid #3c3c3c; }
            QMenu::item:selected { background: #264f78; }
            QToolBar { background: #232323; border: none; }
            QStatusBar { background: #111111; color: #cccccc; }
            QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; }
            QPushButton:hover { background: #4a4a4a; }
            QLabel { background: transparent; }
            """
        )

    def build_actions(self):
        self.act_new = QAction("新建", self)
        self.act_new.setShortcut(QKeySequence("Ctrl+N"))
        self.act_new.triggered.connect(lambda: self.new_tab("untitled.py", "python"))
        self.act_open = QAction("打开", self)
        self.act_open.setShortcut(QKeySequence("Ctrl+O"))
        self.act_open.triggered.connect(self.open_file)
        self.act_save = QAction("保存", self)
        self.act_save.setShortcut(QKeySequence("Ctrl+S"))
        self.act_save.triggered.connect(self.save_file)
        self.act_find = QAction("查找/替换", self)
        self.act_find.setShortcut(QKeySequence("Ctrl+F"))
        self.act_find.triggered.connect(self.show_find)
        self.act_search = QAction("全局搜索…", self)
        self.act_search.setShortcut(QKeySequence("Ctrl+Shift+F"))
        self.act_search.triggered.connect(lambda: SearchDialog(self).exec())
        self.act_run = QAction("运行", self)
        self.act_run.setShortcut(QKeySequence("F5"))
        self.act_run.triggered.connect(self.run_code)
        self.act_stop = QAction("停止", self)
        self.act_stop.triggered.connect(self.stop_code)
        self.act_bg = QAction("设置背景图…", self)
        self.act_bg.triggered.connect(self.choose_background)
        self.act_clear_bg = QAction("清除背景图", self)
        self.act_clear_bg.triggered.connect(self.clear_background)
        self.act_settings = QAction("设置…", self)
        self.act_settings.triggered.connect(self.open_settings)
        self.act_about = QAction("关于", self)
        self.act_about.triggered.connect(self.show_about)
        self.act_install = QAction("安装语言环境…", self)
        self.act_install.triggered.connect(self.install_runtime)
        self.act_restart = QAction("重启进程", self)
        self.act_restart.triggered.connect(self.restart_app)
        self.act_files = QAction("资源管理器", self)
        self.act_panel = QAction("输出面板", self)
        self.act_panel.setShortcut(QKeySequence("Ctrl+`"))
        self.act_panel.triggered.connect(self.toggle_panel)
        self.act_files.triggered.connect(self.toggle_file_tree)
        self.act_open_downloads = QAction("打开下载目录", self)
        self.act_open_downloads.triggered.connect(self.open_downloads_folder)
        self.act_clear_downloads = QAction("清空下载缓存", self)
        self.act_clear_downloads.triggered.connect(self.clear_downloads)
        self.act_health = QAction("环境健康检查…", self)
        self.act_health.triggered.connect(lambda: EnvHealthDialog(self).exec())
        self.act_clear_overrides = QAction("清除全部版本覆盖", self)
        self.act_clear_overrides.triggered.connect(self.clear_all_overrides)
        self.act_project_settings = QAction("项目设置…", self)
        self.act_project_settings.triggered.connect(lambda: ProjectSettingsDialog(self).exec())
        self.act_debug = QAction("调试运行 (pdb)…", self)
        self.act_debug.setShortcut(QKeySequence("F9"))
        self.act_debug.triggered.connect(self.run_debug)
        self.act_run_config = QAction("运行配置…", self)
        self.act_run_config.triggered.connect(self.open_run_config)
        self.act_palette = QAction("命令面板…", self)
        self.act_palette.setShortcut(QKeySequence("Ctrl+Shift+P"))
        self.act_palette.triggered.connect(lambda: CommandPalette(self).exec())
        self.act_check = QAction("自检当前语言", self)
        self.act_check.triggered.connect(self.check_language)
        self.act_ai = QAction("AI 助手", self)
        self.act_ai.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.act_ai.triggered.connect(self.toggle_ai)
        self.act_translate = QAction("翻译…", self)
        self.act_translate.setShortcut(QKeySequence("Ctrl+Alt+F"))
        self.act_translate.triggered.connect(lambda: TranslateDialog(self).exec())

    def build_menu(self):
        menu = self.menuBar()
        file_menu = menu.addMenu("文件")
        file_menu.addAction(self.act_new)
        file_menu.addAction(self.act_open)
        file_menu.addAction(self.act_save)
        self.act_drafts = QAction("恢复草稿…", self)
        self.act_drafts.triggered.connect(self.restore_drafts)
        file_menu.addAction(self.act_drafts)
        self.recent_menu = file_menu.addMenu("最近项目")
        edit_menu = menu.addMenu("编辑")
        edit_menu.addAction(self.act_find)
        edit_menu.addAction(self.act_search)
        run_menu = menu.addMenu("运行")
        run_menu.addAction(self.act_run)
        run_menu.addAction(self.act_stop)
        run_menu.addAction(self.act_debug)
        run_menu.addAction(self.act_run_config)
        run_menu.addAction(self.act_project_settings)
        run_menu.addAction(self.act_clear_overrides)
        tool_menu = menu.addMenu("工具")
        tool_menu.addAction(self.act_ai)
        tool_menu.addAction(self.act_translate)
        tool_menu.addAction(self.act_check)
        tool_menu.addAction(self.act_palette)
        tool_menu.addAction(self.act_health)
        download_menu = menu.addMenu("下载")
        download_menu.addAction(self.act_install)
        download_menu.addAction(self.act_open_downloads)
        download_menu.addAction(self.act_clear_downloads)
        view_menu = menu.addMenu("视图")
        view_menu.addAction(self.act_files)
        view_menu.addAction(self.act_panel)
        view_menu.addAction(self.act_bg)
        view_menu.addAction(self.act_clear_bg)
        view_menu.addAction(self.act_settings)
        help_menu = menu.addMenu("帮助")
        help_menu.addAction(self.act_about)
        toolbar = QToolBar("工具")
        toolbar.addAction(self.act_run)
        toolbar.addAction(self.act_stop)
        toolbar.addAction(self.act_ai)
        toolbar.addAction(self.act_translate)
        toolbar.addAction(self.act_restart)
        toolbar.addAction(self.act_settings)
        self.addToolBar(toolbar)
        self.status_label = ClickableLabel("就绪")

        self.status_label.setStyleSheet("color: #cccccc;")

        self.status_label.clicked.connect(self.status_clicked)
        self.statusBar().addWidget(self.status_label)

    def apply_settings(self):
        try:
            size = int(self.config.get("font_size", 10))
            self.background_opacity = float(self.config.get("background_opacity", 0.2))
            for index in range(self.tabs.count()):
                editor = self.tabs.widget(index)
                editor.setFont(QFont("Consolas", size))
                if self.background_path:
                    editor.apply_background(self.background_path, self.background_opacity)
                else:
                    editor.apply_background("", self.background_opacity)
            self.output.setFont(QFont("Consolas", max(8, size - 1)))
        except Exception:
            import traceback
            error_log = Path.home() / ".yizhan" / "qt_error.log"
            error_log.parent.mkdir(parents=True, exist_ok=True)
            error_log.open("a", encoding="utf-8").write(traceback.format_exc())

    def new_tab(self, name, lang, content=""):
        editor = Editor()
        editor.set_language(lang)
        editor.setPlainText(content)
        editor.current_path = None
        if self.background_path:
            editor.apply_background(self.background_path, self.background_opacity)
        index = self.tabs.addTab(editor, name)
        self.tabs.setCurrentIndex(index)
        return editor

    def current_editor(self):
        return self.tabs.currentWidget()

    def open_file(self):
        picked, _ = QFileDialog.getOpenFileName(self, "打开文件", str(Path.home()))
        if not picked:
            return
        try:
            text = Path(picked).read_text(encoding="utf-8-sig")
        except Exception:
            text = Path(picked).read_text(encoding="gbk", errors="replace")
        editor = self.new_tab(Path(picked).name, lang_of(picked), text)
        editor.current_path = picked
        editor.dirty = False
        self.status_label.setText(picked)

    def save_file(self):
        editor = self.current_editor()
        if not editor:
            return
        if not editor.current_path:
            picked, _ = QFileDialog.getSaveFileName(self, "保存", str(Path.home() / "untitled.txt"))
            if not picked:
                return
            editor.current_path = picked
        Path(editor.current_path).write_text(editor.toPlainText(), encoding="utf-8")
        editor.dirty = False
        self.status_label.setText("已保存：" + editor.current_path)

    def show_find(self):
        editor = self.current_editor()
        if not editor:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("查找")
        dialog.setStyleSheet("QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; }")
        layout = QVBoxLayout(dialog)
        row = QHBoxLayout()
        entry = QLineEdit()
        entry.setPlaceholderText("查找")
        row.addWidget(entry)
        next_btn = QPushButton("下一个")
        row.addWidget(next_btn)
        replace_entry = QLineEdit()
        replace_entry.setPlaceholderText("替换为")
        layout.addLayout(row)
        layout.addWidget(replace_entry)
        replace_btn = QPushButton("替换")
        layout.addWidget(replace_btn)

        def find_next():
            text = entry.text()
            if not text:
                return
            if not editor.find(text):
                cursor = editor.textCursor()
                cursor.movePosition(QTextCursor.MoveOperation.Start)
                editor.setTextCursor(cursor)
                editor.find(text)

        def replace_one():
            cursor = editor.textCursor()
            if cursor.hasSelection():
                cursor.insertText(replace_entry.text())
            find_next()

        next_btn.clicked.connect(find_next)
        replace_btn.clicked.connect(replace_one)
        dialog.resize(380, 140)
        dialog.show()

    def close_tab(self, index):
        self.tabs.removeTab(index)
        if self.tabs.count() == 0:
            self.new_tab("untitled.py", "python")

    def on_tab_changed(self, index):
        if index < 0:
            return
        editor = self.tabs.widget(index)
        if editor:
            self.update_status_version()

    def choose_background(self):
        picked, _ = QFileDialog.getOpenFileName(
            self, "选择背景图", str(Path.home()), "图片 (*.png *.jpg *.jpeg *.bmp *.webp)"
        )
        if not picked:
            return
        self.background_path = picked
        self.config["background"] = picked
        save_qt_config(self.config)
        self.apply_settings()
        self.status_label.setText("背景图已设置，文字浮在图片上")

    def clear_background(self):
        self.background_path = ""
        self.config["background"] = ""
        save_qt_config(self.config)
        self.apply_settings()
        self.status_label.setText("已清除背景图")

    def cycle_mode(self):
        modes = ["code", "translate", "create"]
        labels = {"code": "编程模式", "translate": "翻译模式", "create": "创作模式"}
        current = self.config.get("mode", "code")
        nxt = modes[(modes.index(current) + 1) % len(modes)] if current in modes else "code"
        self.config["mode"] = nxt
        save_qt_config(self.config)
        self.mode = nxt
        self.apply_mode()
        self.status_label.setText("已切换到 " + labels[nxt])

    def open_yizhan_dir(self):
        try:
            os.startfile(str(Path.home() / ".yizhan"))
        except Exception:
            pass

    def open_error_log(self):
        try:
            log = Path.home() / ".yizhan" / "qt_error.log"
            if log.is_file():
                os.startfile(str(log))
        except Exception:
            pass

    def start_draft_timer(self):
        self.draft_timer = QTimer(self)
        self.draft_timer.timeout.connect(self.save_drafts)
        self.draft_timer.start(30000)

    def draft_dir(self):
        folder = Path.home() / ".yizhan" / "drafts"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def save_drafts(self):
        try:
            import hashlib

            folder = self.draft_dir()
            index = {}
            index_file = folder / "index.json"
            if index_file.is_file():
                try:
                    index = json.loads(index_file.read_text(encoding="utf-8-sig"))
                except Exception:
                    index = {}
            for tab_index in range(self.tabs.count()):
                editor = self.tabs.widget(tab_index)
                if not editor or not editor.current_path:
                    continue
                if not editor.document().isModified():
                    continue
                key = hashlib.md5(editor.current_path.encode("utf-8")).hexdigest()
                (folder / (key + ".txt")).write_text(editor.toPlainText(), encoding="utf-8")
                index[key] = editor.current_path
            index_file.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception:
            pass

    def restore_drafts(self):
        try:
            folder = self.draft_dir()
            index_file = folder / "index.json"
            if not index_file.is_file():
                self.status_label.setText("没有草稿")
                return
            index = json.loads(index_file.read_text(encoding="utf-8-sig"))
            if not index:
                self.status_label.setText("没有草稿")
                return
            menu = QMenu(self)
            for key, original in index.items():
                draft_file = folder / (key + ".txt")
                if draft_file.is_file():
                    action = menu.addAction(Path(original).name)
                    action.triggered.connect(lambda checked=False, f=draft_file, o=original: self.open_draft(f, o))
            menu.exec(self.status_label.mapToGlobal(self.status_label.rect().topLeft()))
        except Exception:
            pass

    def open_draft(self, draft_file, original):
        try:
            text = draft_file.read_text(encoding="utf-8")
            editor = self.new_tab(Path(original).name, lang_of(original), text)
            editor.current_path = original
            editor.document().setModified(True)
            self.status_label.setText("已恢复草稿：%s（另存后覆盖原文件）" % Path(original).name)
        except Exception:
            pass

    def remember_project(self, folder):
        try:
            resolved = str(Path(folder).resolve())
            projects = list(self.config.get("recent_projects") or [])
            if resolved in projects:
                projects.remove(resolved)
            projects.insert(0, resolved)
            self.config["recent_projects"] = projects[:12]
            save_qt_config(self.config)
            self.refresh_recent_menu()
        except Exception:
            pass

    def open_recent_project(self, folder):
        try:
            if not Path(folder).is_dir():
                self.status_label.setText("目录不存在：%s" % folder)
                return
            tree = getattr(self, "file_tree", None)
            if tree is None:
                return
            tree.root = Path(folder)
            tree.path_label.setText(str(folder))
            tree.refresh()
            self.load_project_env()
            self.remember_project(folder)
            self.status_label.setText("已切换到 " + str(Path(folder).name))
        except Exception:
            pass

    def refresh_recent_menu(self):
        try:
            menu = getattr(self, "recent_menu", None)
            if menu is None:
                return
            menu.clear()
            projects = self.config.get("recent_projects") or []
            if not projects:
                action = menu.addAction("（暂无）")
                action.setEnabled(False)
                return
            for folder in projects:
                action = menu.addAction(folder)
                action.triggered.connect(lambda checked=False, p=folder: self.open_recent_project(p))
        except Exception:
            pass

    def open_run_config(self):
        RunConfigDialog(self).exec()

    def open_settings(self):
        SettingsDialog(self).exec()

    def show_about(self):
        QMessageBox.information(self, "关于译站", "译站 %s" % yizhan.VERSION)

    def restart_app(self):
        os.execv(sys.executable, [sys.executable] + sys.argv)

    def toggle_ai(self):
        if hasattr(self, "ai_panel") and self.ai_panel.isVisible():
            self.ai_panel.hide()
            return
        if not hasattr(self, "ai_panel"):
            self.ai_panel = QDockWidget("AI 助手", self)
            self.ai_panel.setWidget(AiPanel(self))
            self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.ai_panel)
        self.ai_panel.show()

    def check_project_env(self, lang):
        project = getattr(self, "project_env", None)
        if not project:
            return True
        spec = project.spec(lang)
        version = str(spec.get("version", "")).strip()
        if not version:
            return True
        source = str(spec.get("source", "yizhan")).strip() or "yizhan"
        if source in ("system", "custom"):
            return True
        exe = self.runtime_exe(lang)
        if exe and exe != lang and Path(exe).is_file():
            return True
        on_missing = str(spec.get("onMissing", "prompt")).strip() or "prompt"
        label = {"python": "Python", "node": "Node", "java": "Java"}.get(lang, lang)
        if on_missing == "error":
            self.output.append("缺少 %s %s，按 onMissing=error 不运行" % (label, version))
            return False
        if on_missing == "ignore":
            return True
        if on_missing == "fallback":
            self.output.append("未找到 %s %s，按 fallback 用系统版本" % (label, version))
            return True
        answer = QMessageBox.question(self, "缺少运行时", "项目要求 %s %s，未找到。现在安装吗？" % (label, version))
        if answer == QMessageBox.StandardButton.Yes:
            dialog = InstallDialog(self)
            dialog.lang_combo.setCurrentText(lang)
            dialog.version_combo.setCurrentText(version)
            dialog.exec()
            return False
        return True

    def preflight_check(self):
        warnings = []
        try:
            root = getattr(getattr(self, "file_tree", None), "root", None)
            if root:
                text = str(root)
                if re.search(r"[^\x00-\x7f]", text):
                    warnings.append("项目路径含中文：%s，个别工具链可能不识别" % text)
                if " " in text:
                    warnings.append("项目路径含空格：%s" % text)
        except Exception:
            pass
        try:
            editor = self.current_editor()
            if editor and editor.current_path:
                raw = Path(editor.current_path).read_bytes()
                try:
                    raw.decode("utf-8")
                except UnicodeDecodeError:
                    warnings.append("%s 不是 UTF-8 编码，运行输出可能乱码" % Path(editor.current_path).name)
        except Exception:
            pass
        if warnings:
            self.output.append("[预检] " + "；".join(warnings))

    def run_with_config(self, config):
        root = getattr(getattr(self, "project_env", None), "root", None) or Path.cwd()
        cwd = Path(root) / str(config.get("cwd") or ".")
        command = str(config.get("command"))
        args = [str(a) for a in (config.get("args") or [])]
        self.output_panel.problems.clear_items()
        self.output.clear()
        self.output.append("> " + command + " " + " ".join(args) + "   (cwd=" + str(cwd) + ")")
        self.proc = QProcess(self)
        try:
            self.proc.setProcessEnvironment(self.build_process_env())
        except Exception:
            pass
        try:
            self.proc.setWorkingDirectory(str(cwd))
        except Exception:
            pass
        env_overrides = config.get("env") or {}
        if isinstance(env_overrides, dict) and env_overrides:
            env = self.proc.processEnvironment()
            for key, value in env_overrides.items():
                env.insert(str(key), str(value))
            self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self.on_stdout)
        self.proc.readyReadStandardError.connect(self.on_stderr)
        self.proc.finished.connect(self.on_finished)
        self.status_label.setText("运行中…")
        self.proc.start(command, args)

    def ai_explain(self, text):
        self.toggle_ai()
        if not hasattr(self, "ai_panel"):
            return
        panel = self.ai_panel.widget()
        if panel is None:
            return
        panel.input.setPlainText("请用中文解释这个报错，并给出最常见的原因和修复方法：\n\n" + text)
        panel.send()

    def run_debug(self):
        editor = self.current_editor()
        if not editor:
            return
        lang = editor.highlighter.lang
        if lang != "python":
            self.output.append(
                "调试运行目前只支持 Python。\n"
                "C/C++ 可用「运行 → 运行配置」把命令配成 gdb 或 gdb -tui。"
            )
            return
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            return
        workdir = Path(tempfile.gettempdir()) / "yizhan_qt_run"
        workdir.mkdir(parents=True, exist_ok=True)
        script = workdir / "main.py"
        script.write_text(editor.toPlainText(), encoding="utf-8")
        self.output_panel.problems.clear_items()
        self.output.clear()
        self.output.append("> python -m pdb %s" % script)
        self.output.append("pdb 命令：n 下一步 / s 进入函数 / c 继续 / p 变量 / q 退出")
        self.output.append("在「输出」底部的 stdin 输入框里敲命令回车\n")
        self.proc = QProcess(self)
        try:
            self.proc.setProcessEnvironment(self.build_process_env())
        except Exception:
            pass
        self.proc.readyReadStandardOutput.connect(self.on_stdout)
        self.proc.readyReadStandardError.connect(self.on_stderr)
        self.proc.finished.connect(self.on_finished)
        self.status_label.setText("调试中…")
        self.proc.start(self.runtime_exe("python"), ["-m", "pdb", str(script)])

    def confirm_version_mismatch(self, lang):
        project = getattr(self, "project_env", None)
        if not project or lang != "java":
            return True
        wanted = project.version_of(lang)
        if not wanted or self.config.get("java_warn_off"):
            return True
        try:
            runtimes = yizhan.detect_java()
            actual = runtimes[0].version if runtimes else ""
        except Exception:
            actual = ""
        if not actual or version_matches(actual, wanted):
            return True
        box = QMessageBox(self)
        box.setWindowTitle("Java 版本不符")
        box.setText(
            "项目要求 Java %s，当前检测到 %s。\n跨版本可能不兼容（NoSuchMethodError 等），继续运行吗？"
            % (wanted, actual)
        )
        box.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        check = QCheckBox("不再提示")
        box.setCheckBox(check)
        answer = box.exec()
        if check.isChecked():
            self.config["java_warn_off"] = True
            save_qt_config(self.config)
        return answer == QMessageBox.StandardButton.Yes

    def run_code(self):
        self.output_panel.problems.clear_items()
        editor = self.current_editor()
        if not editor:
            return
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            return
        lang = editor.highlighter.lang
        if not self.check_project_env(lang):
            return
        if not self.confirm_version_mismatch(lang):
            return
        self.preflight_check()
        project = getattr(self, "project_env", None)
        default_run = (project.run or {}).get("default") if project else None
        if default_run and default_run.get("command"):
            self.run_with_config(default_run)
            return
        text = editor.toPlainText()
        workdir = Path(tempfile.gettempdir()) / "yizhan_qt_run"
        workdir.mkdir(parents=True, exist_ok=True)
        suffix = {"python": ".py", "node": ".js", "java": ".java", "c": ".c", "cpp": ".cpp", "go": ".go", "rust": ".rs", "bash": ".sh", "powershell": ".ps1", "php": ".php"}.get(lang, ".txt")
        script = workdir / ("main" + suffix)
        script.write_text(text, encoding="utf-8")
        if lang == "python":
            cmd = [self.runtime_exe("python"), "-u", str(script)]
        elif lang == "node":
            cmd = [self.runtime_exe("node"), str(script)]
        elif lang == "java":
            cmd = [self.runtime_exe("java"), str(script)]
        elif lang == "c":
            exe = script.with_suffix(".exe")
            cmd = ["sh", "-c", "gcc '%s' -o '%s' && '%s'" % (script, exe, exe)]
        elif lang == "cpp":
            exe = script.with_suffix(".exe")
            cmd = ["sh", "-c", "g++ '%s' -o '%s' && '%s'" % (script, exe, exe)]
        elif lang == "go":
            cmd = ["go", "run", str(script)]
        elif lang == "rust":
            exe = script.with_suffix(".exe")
            cmd = ["sh", "-c", "rustc '%s' -o '%s' && '%s'" % (script, exe, exe)]
        elif lang == "bash":
            cmd = ["wsl", "bash", to_wsl_path(script)]
        elif lang == "powershell":
            shell = "pwsh" if project and str(project.spec("powershell").get("version", "")).startswith("7") else "powershell"
            cmd = [shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        elif lang == "php":
            cmd = [self.runtime_exe("php"), str(script)]
        else:
            self.output.setPlainText("暂不支持直接运行 " + lang)
            return
        self.output.setPlainText("> " + " ".join(cmd) + "\n")
        self.proc = QProcess(self)
        env = self.proc.processEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        env.insert("PYTHONUTF8", "1")
        self.proc.setProcessEnvironment(env)
        self.proc.readyReadStandardOutput.connect(self.on_stdout)
        self.proc.readyReadStandardError.connect(self.on_stderr)
        self.proc.finished.connect(self.on_finished)
        self.proc.setWorkingDirectory(str(workdir))
        self.proc.start(cmd[0], cmd[1:])
        self.status_label.setText("运行中…")

    def on_stdout(self):
        data = bytes(self.proc.readAllStandardOutput())
        self.output.append(self.decode(data))

    def on_stderr(self):
        data = bytes(self.proc.readAllStandardError())
        text = self.decode(data)
        self.output.append(text)
        self.collect_problems(text)

    def collect_problems(self, text):
        for line in text.splitlines():
            match = re.search(r'File "([^"]+)", line (\d+)', line)
            if match:
                self.pending_problem = (match.group(1), int(match.group(2)))
                continue
            match = re.search(
                r"([A-Za-z]:[\\/][^:\r\n]+|\S+\.(?:c|cpp|h|java|cs|go|rs)):(\d+)(?::\d+)?:\s*(?:fatal error|error)",
                line,
            )
            if match:
                self.output_panel.problems.add_problem(match.group(1), int(match.group(2)), line.strip()[:160])
                continue
            match = re.search(r"^([A-Za-z]+Error|[A-Za-z]+Exception):", line)
            if match and getattr(self, "pending_problem", None):
                path, number = self.pending_problem
                self.output_panel.problems.add_problem(path, number, line.strip()[:160], hint_for(line))
                self.pending_problem = None

    def decode(self, data):
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            try:
                return data.decode("gbk")
            except UnicodeDecodeError:
                return data.decode("utf-8", "replace")

    def on_finished(self, code, status):
        self.output.append("\n[退出码 %d]" % code)
        self.status_label.setText("就绪")

    def stop_code(self):
        if self.proc:
            self.proc.kill()
            self.status_label.setText("已停止")


class AiSettingsDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("AI 助手配置")
        self.resize(520, 360)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; }"
        )
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.provider_combo = QComboBox()
        self.provider_combo.addItems(list(base.AI_PROVIDERS.keys()))
        form.addRow("服务商", self.provider_combo)
        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        form.addRow("模型", self.model_combo)
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_edit.setPlaceholderText("粘贴你的 API Key")
        form.addRow("API Key", self.key_edit)
        self.base_edit = QLineEdit()
        self.base_edit.setPlaceholderText("留空 = 用服务商默认地址")
        form.addRow("Base URL", self.base_edit)
        layout.addLayout(form)
        layout.addWidget(QLabel("系统提示词（人设，留空用默认）"))
        self.system_edit = QTextEdit()
        self.system_edit.setPlaceholderText(
            "本地模型可把 Modelfile 里 SYSTEM 的内容粘到这里；留空则用译站默认提示词"
        )
        self.system_edit.setMaximumHeight(120)
        layout.addWidget(self.system_edit)
        layout.addWidget(QLabel("Key 只保存在本机 ~/.yizhan/gui.json，不会上传"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.load_config()

    def load_config(self):
        config = base.load_gui_config().get("ai", {})
        provider = config.get("provider", "DeepSeek")
        if provider not in base.AI_PROVIDERS:
            provider = "DeepSeek"
        self.provider_combo.setCurrentText(provider)
        models = base.AI_PROVIDERS[provider][1]
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentText(config.get("model") or (models[0] if models else ""))
        self.key_edit.setText(config.get("api_key", ""))
        self.base_edit.setText(config.get("base_url", ""))
        self.system_edit.setPlainText(config.get("system_prompt", ""))

    def accept(self):
        config = base.load_gui_config()
        config["ai"] = {
            "provider": self.provider_combo.currentText(),
            "model": self.model_combo.currentText().strip(),
            "api_key": self.key_edit.text().strip(),
            "base_url": self.base_edit.text().strip(),
            "system_prompt": self.system_edit.toPlainText().strip(),
        }
        base.save_gui_config(config)
        super().accept()


class FileTree(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.root = Path.home() / ".yizhan" / "workspace"
        self.root.mkdir(parents=True, exist_ok=True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        bar = QHBoxLayout()
        self.open_btn = QPushButton("打开文件夹…")
        self.open_btn.clicked.connect(self.choose_folder)
        bar.addWidget(self.open_btn)
        self.path_label = QLabel(str(self.root))
        self.path_label.setStyleSheet("color: #858585; font-size: 11px;")
        bar.addWidget(self.path_label, 1)
        layout.addLayout(bar)
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setStyleSheet(
            "QTreeWidget { background: #181818; color: #cccccc; border: none; } "
            "QTreeWidget::item:selected { background: #264f78; color: #ffffff; }"
        )
        self.tree.itemDoubleClicked.connect(self.open_item)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.show_menu)
        layout.addWidget(self.tree, 1)
        self.refresh()

    def choose_folder(self):
        picked = QFileDialog.getExistingDirectory(self, "打开文件夹", str(self.root))
        if picked:
            self.root = Path(picked)
            self.path_label.setText(str(self.root))
            self.refresh()

    def refresh(self):
        self.tree.clear()
        if not self.root.is_dir():
            return
        try:
            entries = sorted(self.root.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        except Exception:
            return
        for entry in entries:
            node = QTreeWidgetItem([entry.name])
            node.setData(0, Qt.ItemDataRole.UserRole, str(entry))
            if entry.is_dir():
                try:
                    for child in sorted(entry.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
                        child_node = QTreeWidgetItem([child.name])
                        child_node.setData(0, Qt.ItemDataRole.UserRole, str(child))
                        node.addChild(child_node)
                except Exception:
                    pass
            self.tree.addTopLevelItem(node)

    def open_item(self, item, column):
        path = Path(item.data(0, Qt.ItemDataRole.UserRole))
        if path.is_file():
            self.main.open_path(str(path))

    def show_menu(self, pos):
        item = self.tree.itemAt(pos)
        path = Path(item.data(0, Qt.ItemDataRole.UserRole)) if item else self.root
        menu = QMenu(self)
        if path.is_dir():
            menu.addAction("新建文件…", lambda: self.new_file(path))
            menu.addAction("新建文件夹…", lambda: self.new_folder(path))
            menu.addSeparator()
        menu.addAction("重命名…", lambda: self.rename_path(path))
        menu.addAction("删除", lambda: self.delete_path(path))
        menu.addSeparator()
        menu.addAction("复制路径", lambda: self.copy_path(path))
        menu.addAction("在资源管理器中显示", lambda: self.reveal(path))
        menu.addAction("刷新", self.refresh)
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def new_file(self, folder):
        name, ok = QInputDialog.getText(self, "新建文件", "文件名（含扩展名）：")
        if ok and name:
            try:
                (folder / name).write_text("", encoding="utf-8")
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "新建失败", str(exc))

    def new_folder(self, folder):
        name, ok = QInputDialog.getText(self, "新建文件夹", "文件夹名：")
        if ok and name:
            try:
                (folder / name).mkdir(parents=True, exist_ok=True)
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "新建失败", str(exc))

    def rename_path(self, path):
        if path == self.root:
            return
        name, ok = QInputDialog.getText(self, "重命名", "新名称：", text=path.name)
        if ok and name:
            try:
                path.rename(path.with_name(name))
                self.refresh()
            except Exception as exc:
                QMessageBox.warning(self, "重命名失败", str(exc))

    def delete_path(self, path):
        if path == self.root:
            return
        answer = QMessageBox.question(self, "删除", "确定删除 %s 吗？" % path.name)
        if answer != QMessageBox.StandardButton.Yes:
            return
        try:
            if path.is_dir():
                shutil.rmtree(path)
            else:
                path.unlink()
            self.refresh()
        except Exception as exc:
            QMessageBox.warning(self, "删除失败", str(exc))

    def copy_path(self, path):
        QApplication.clipboard().setText(str(path))
        try:
            self.main.status_label.setText("已复制路径")
        except Exception:
            pass

    def reveal(self, path):
        try:
            os.startfile(str(path.parent if path.is_file() else path))
        except Exception:
            pass


class SearchDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("全局搜索")
        self.resize(760, 560)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; } "
            "QTreeWidget { background: #1e1e1e; color: #cccccc; border: 1px solid #3c3c3c; } "
            "QTreeWidget::item:selected { background: #264f78; }"
        )
        layout = QVBoxLayout(self)
        row = QHBoxLayout()
        self.entry = QLineEdit()
        self.entry.setPlaceholderText("搜索内容（跨文件）")
        self.entry.returnPressed.connect(self.search)
        self.search_btn = QPushButton("搜索")
        self.search_btn.clicked.connect(self.search)
        row.addWidget(self.entry, 1)
        row.addWidget(self.search_btn)
        layout.addLayout(row)
        self.status = QLabel("")
        layout.addWidget(self.status)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["文件", "行", "内容"])
        self.tree.itemDoubleClicked.connect(self.open_result)
        self.tree.setColumnWidth(0, 180)
        self.tree.setColumnWidth(1, 44)
        self.tree.setColumnWidth(2, 340)
        self.tree.setColumnWidth(3, 340)
        layout.addWidget(self.tree, 1)

    def search(self):
        keyword = self.entry.text().strip()
        if not keyword:
            return
        self.tree.clear()
        root = getattr(getattr(self.main, "file_tree", None), "root", Path.home())
        extensions = {
            ".py", ".js", ".ts", ".java", ".c", ".cpp", ".h", ".hpp", ".cs", ".go",
            ".rs", ".ps1", ".sh", ".php", ".txt", ".md", ".json", ".xml", ".html",
            ".css", ".yml", ".yaml", ".ini", ".cmd",
        }
        count = 0
        try:
            for path in root.rglob("*"):
                if not path.is_file() or path.suffix.lower() not in extensions:
                    continue
                try:
                    text = path.read_text(encoding="utf-8", errors="replace")
                except Exception:
                    continue
                for number, line in enumerate(text.splitlines(), 1):
                    if keyword in line:
                        node = QTreeWidgetItem([path.name, str(number), line.strip()[:120]])
                        node.setData(0, Qt.ItemDataRole.UserRole, str(path))
                        node.setData(1, Qt.ItemDataRole.UserRole, number)
                        self.tree.addTopLevelItem(node)
                        count += 1
                        if count >= 500:
                            break
                if count >= 500:
                    break
        except Exception:
            pass
        self.status.setText("找到 %d 处" % count)

    def open_result(self, item, column):
        path = item.data(0, Qt.ItemDataRole.UserRole)
        number = int(item.data(1, Qt.ItemDataRole.UserRole) or 1)
        self.main.open_path(path)
        editor = self.main.current_editor()
        if editor:
            cursor = editor.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.Start)
            for _ in range(number - 1):
                cursor.movePosition(QTextCursor.MoveOperation.Down)
            cursor.movePosition(QTextCursor.MoveOperation.EndOfLine)
            editor.setTextCursor(cursor)
            editor.centerCursor()


class AiPanel(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.history = []
        layout = QVBoxLayout(self)
        history_row = QHBoxLayout()
        self.history_combo = QComboBox()
        self.history_combo.currentIndexChanged.connect(self.on_history_changed)
        new_btn = QPushButton("新对话")
        new_btn.setFixedWidth(64)
        new_btn.clicked.connect(self.new_session)
        del_btn = QPushButton("删除")
        del_btn.setFixedWidth(48)
        del_btn.clicked.connect(self.delete_session)
        history_row.addWidget(self.history_combo, 1)
        history_row.addWidget(new_btn)
        history_row.addWidget(del_btn)
        layout.addLayout(history_row)
        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setStyleSheet("QTextEdit { background: #1e1e1e; color: #cccccc; border: none; }")
        self.input = QTextEdit()
        self.input.setMaximumHeight(90)
        self.input.installEventFilter(self)
        self._skip_safety = False
        self.input.setStyleSheet("QTextEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; }")
        self.queue = queue.Queue()
        self.history = []
        self.session_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.send_btn = QPushButton("发送 (Ctrl+Enter)")
        self.send_btn.clicked.connect(self.send)
        self.settings_btn = QPushButton("⚙ 配置")
        self.settings_btn.clicked.connect(self.open_settings)
        self.sel_btn = QPushButton("发送选中")
        self.sel_btn.clicked.connect(self.send_selection)
        layout.addWidget(self.chat, 1)
        layout.addWidget(self.input)
        self.input.setPlaceholderText("问点什么…")
        row = QHBoxLayout()
        row.addWidget(self.settings_btn)
        row.addWidget(self.sel_btn)
        row.addWidget(self.send_btn, 1)
        layout.addLayout(row)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(80)
        self.refresh_history_combo()

    def open_run_config(self):
        RunConfigDialog(self).exec()

    def open_settings(self):
        AiSettingsDialog(self.main).exec()

    def history_dir(self):
        folder = Path.home() / ".yizhan" / "ai"
        folder.mkdir(parents=True, exist_ok=True)
        return folder

    def list_sessions(self):
        sessions = []
        try:
            files = sorted(self.history_dir().glob("*.json"), reverse=True)[:20]
            for item in files:
                try:
                    data = json.loads(item.read_text(encoding="utf-8-sig"))
                    sessions.append((item.stem, data.get("title") or item.stem))
                except Exception:
                    continue
        except Exception:
            pass
        return sessions

    def new_session(self):
        self.session_id = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        self.history = []
        try:
            self.chat.clear()
        except Exception:
            pass
        self.save_session()
        self.refresh_history_combo()

    def save_session(self):
        if not self.history:
            return
        try:
            first = ""
            for message in self.history:
                if message.get("role") == "user":
                    first = str(message.get("content", ""))
                    break
            title = (first[:30] + "…") if len(first) > 30 else (first or "对话")
            path = self.history_dir() / (self.session_id + ".json")
            path.write_text(
                json.dumps(
                    {"title": title, "created": self.session_id, "messages": self.history},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
        except Exception:
            pass

    def load_session(self, session_id):
        path = self.history_dir() / (session_id + ".json")
        if not path.is_file():
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except Exception:
            return
        self.session_id = session_id
        self.history = data.get("messages") or []
        self.chat.clear()
        for message in self.history:
            role = "你" if message.get("role") == "user" else "AI"
            self.chat.append("%s：%s" % (role, message.get("content", "")))
        self.refresh_history_combo()

    def delete_session(self):
        try:
            path = self.history_dir() / (self.session_id + ".json")
            if path.is_file():
                path.unlink()
            sessions = self.list_sessions()
            if sessions:
                self.load_session(sessions[0][0])
            else:
                self.new_session()
        except Exception:
            pass

    def refresh_history_combo(self):
        try:
            self.history_combo.blockSignals(True)
            self.history_combo.clear()
            self.history_combo.addItem("（新对话）", "")
            for sid, title in self.list_sessions():
                self.history_combo.addItem(title, sid)
            index = self.history_combo.findData(self.session_id)
            if index >= 0:
                self.history_combo.setCurrentIndex(index)
            else:
                self.history_combo.setCurrentIndex(0)
            self.history_combo.blockSignals(False)
        except Exception:
            pass


    def on_history_changed(self, index):
        try:
            sid = self.history_combo.itemData(index)
            if sid and sid != self.session_id:
                self.load_session(sid)
        except Exception:
            pass

    def eventFilter(self, obj, event):
        try:
            if obj is self.input and event.type() == QEvent.Type.KeyPress:
                if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                    self.send()
                    return True
        except Exception:
            pass
        return super().eventFilter(obj, event)

    def filter_stream(self, text):
        if not hasattr(self, "_tag_buf"):
            self._tag_buf = ""
        out = []
        for ch in text:
            if self._tag_buf:
                self._tag_buf += ch
                if ch == ">":
                    buf = self._tag_buf
                    self._tag_buf = ""
                    lower = buf.lower()
                    if lower.startswith("<ds_safety"):
                        self._skip_safety = True
                        continue
                    if lower.startswith("</ds_safety"):
                        self._skip_safety = False
                        continue
                    if re.match(r"</?[a-zA-Z][^<>]{0,200}>$", buf):
                        continue
                    out.append(buf)
                elif len(self._tag_buf) > 200:
                    out.append(self._tag_buf)
                    self._tag_buf = ""
                continue
            if ch == "<":
                self._tag_buf = "<"
                continue
            if self._skip_safety:
                continue
            out.append(ch)
        cleaned = "".join(out)
        cleaned = re.sub(r"\*\*(.+?)\*\*", r"\1", cleaned)
        cleaned = re.sub(r"(?m)^#{1,6}\s*", "", cleaned)
        cleaned = re.sub(r"\s#\s", " ", cleaned)
        cleaned = cleaned.replace("**", "").replace("`", "")
        return cleaned


    def send(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        config = base.load_gui_config().get("ai", {})
        key = (config.get("api_key") or "").strip()
        if not key:
            self.chat.append("未配置 API Key：点 ⚙ 配置 填写")
            return
        self.input.clear()
        self._skip_safety = False
        self.chat.append("你：" + text)
        self.chat.append("AI：")
        import threading

        import yizhan_translate as translator

        system = (config.get("system_prompt") or "").strip() or (
            "你是译站里的 AI 助手，用中文回答；代码问题直接给可运行的代码。"
        )
        self.history.append({"role": "user", "content": text})

        def worker():
            try:
                parts = []

                def on_delta(chunk):
                    parts.append(chunk)
                    self.queue.put(("delta", chunk))

                translator.call_llm_stream(config, system, text, on_delta)
                self.history.append({"role": "assistant", "content": "".join(parts)})
                self.queue.put(("done", None))
            except Exception as exc:
                self.queue.put(("error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, data = self.queue.get_nowait()
                if kind == "delta":
                    clean = self.filter_stream(data)
                    if clean:
                        self.chat.moveCursor(QTextCursor.MoveOperation.End)
                        self.chat.insertPlainText(clean)
                elif kind == "done":
                    self.chat.append("")
                    self.save_session()
                    self.refresh_history_combo()
                elif kind == "error":
                    self.chat.append("\n失败：" + data)
        except queue.Empty:
            pass

    def send_selection(self):
        editor = self.main.current_editor()
        text = editor.textCursor().selectedText() if editor else ""
        if not text:
            self.chat.append("先在编辑器里选中一段代码")
            return
        self.input.setPlainText("请解释或改进这段代码：\n\n" + text)
        self.send()


_ERROR_HANDLE = None


def main():
    global _ERROR_HANDLE
    import faulthandler

    error_log = Path.home() / ".yizhan" / "qt_error.log"
    error_log.parent.mkdir(parents=True, exist_ok=True)
    try:
        _ERROR_HANDLE = error_log.open("a", encoding="utf-8")
        faulthandler.enable(_ERROR_HANDLE)
        sys.stderr = _ERROR_HANDLE

        def hook(exc_type, exc, tb):
            import traceback

            _ERROR_HANDLE.write("".join(traceback.format_exception(exc_type, exc, tb)))
            _ERROR_HANDLE.flush()

        sys.excepthook = hook
    except Exception:
        pass
    from PySide6.QtGui import QGuiApplication
    try:
        QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )
    except Exception:
        pass
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
