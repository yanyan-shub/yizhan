import json
import os
import queue
import shutil
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from PyQt6.QtCore import QRect, QSize, Qt, QProcess, QRegularExpression, QTimer
from PyQt6.QtGui import (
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
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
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
        painter = __import__("PyQt6.QtGui", fromlist=["QPainter"]).QPainter(self.line_numbers)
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
        from PyQt6.QtWidgets import QTextEdit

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
        if text in "([{":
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
        except Exception:
            import traceback
            error_log = Path.home() / ".yizhan" / "qt_error.log"
            error_log.parent.mkdir(parents=True, exist_ok=True)
            error_log.open("a", encoding="utf-8").write(traceback.format_exc())
        super().accept()


class InstallDialog(QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.setWindowTitle("安装语言环境")
        self.resize(760, 700)
        self.setStyleSheet(
            "QDialog { background: #1e1e1e; } QLabel { color: #cccccc; } "
            "QComboBox, QLineEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 3px; } "
            "QPushButton { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; padding: 4px 12px; } "
            "QTextEdit { background: #111111; color: #cccccc; border: 1px solid #3c3c3c; } "
            "QTableWidget { background: #1e1e1e; color: #cccccc; gridline-color: #3c3c3c; border: 1px solid #3c3c3c; }"
        )
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.lang_combo = QComboBox()
        self.lang_combo.addItems(["python", "node", "go", "php", "rust", "typescript", "cpp", "c"])
        form.addRow("语言", self.lang_combo)
        self.version_combo = QComboBox()
        self.version_combo.setEditable(True)
        form.addRow("版本", self.version_combo)
        self.mirror_combo = QComboBox()
        self.mirror_combo.addItems(["auto（自动）", "npmmirror", "huawei", "official"])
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
        self.start_btn = QPushButton("开始安装")
        self.start_btn.clicked.connect(self.start)
        layout.addWidget(self.start_btn)

        from PyQt6.QtWidgets import QTableWidget

        installed_label = QLabel("已通过译站安装的语言环境")
        installed_label.setStyleSheet("color: #ffffff; font-weight: bold;")
        layout.addWidget(installed_label)
        self.installed_table = QTableWidget(0, 3)
        self.installed_table.setHorizontalHeaderLabels(["语言", "版本", "路径"])
        self.installed_table.horizontalHeader().setStretchLastSection(True)
        self.installed_table.setMaximumHeight(160)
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
        self.proc = None
        self.lang_combo.currentTextChanged.connect(self.update_versions)
        self.update_versions()
        self.refresh_installed()

    def update_versions(self):
        presets = {
            "python": ["3.13.5", "3.12.10", "3.11.9", "3.10.11"],
            "node": ["22.14.0", "20.19.0", "18.20.8"],
            "go": ["1.23.4", "1.22.10"],
            "php": ["8.3.14", "8.2.27"],
            "rust": ["1.83.0", "1.82.0"],
            "typescript": ["5.7.2", "5.6.3"],
        }
        lang = self.lang_combo.currentText()
        self.version_combo.clear()
        versions = presets.get(lang, [])
        if versions:
            self.version_combo.addItems(versions)
        self.version_combo.setCurrentText(versions[0] if versions else "")

    def choose_target(self):
        picked = QFileDialog.getExistingDirectory(self, "选择安装目录", str(Path.home()))
        if picked:
            self.target_edit.setText(picked)

    def refresh_installed(self):
        from PyQt6.QtWidgets import QTableWidgetItem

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
        self.run_command(args)

    def update_installed(self):
        row = self.installed_table.currentRow()
        if row < 0:
            self.status.setText("先在列表里选中一个环境")
            return
        lang = self.installed_table.item(row, 0).text()
        args = [str(Path(__file__).resolve().parent / "yizhan.py"), "install", lang, "--force"]
        self.run_command(args)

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
        self.table = __import__("PyQt6.QtWidgets", fromlist=["QTableWidget"]).QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["原文", "译文"])
        self.table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.table, 1)
        bottom = QHBoxLayout()
        self.progress = __import__("PyQt6.QtWidgets", fromlist=["QProgressBar"]).QProgressBar()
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
            self.table.setItem(index, 0, __import__("PyQt6.QtWidgets", fromlist=["QTableWidgetItem"]).QTableWidgetItem(segment["text"][:200]))
            self.table.setItem(index, 1, __import__("PyQt6.QtWidgets", fromlist=["QTableWidgetItem"]).QTableWidgetItem(""))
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
        from PyQt6.QtWidgets import QTableWidgetItem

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
        self.proc.setArguments(["/Q"])
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyRead.connect(self.on_output)
        self.proc.finished.connect(self.on_finished)
        self.proc.start()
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
        self.problems = QTextEdit()
        self.problems.setReadOnly(True)
        self.problems.setPlainText("暂无问题")
        self.output = QTextEdit()
        self.output.setReadOnly(True)
        self.terminal = TerminalView(self)
        self.ports = QTextEdit()
        self.ports.setReadOnly(True)
        self.ports.setPlainText("暂无端口")
        self.tabs.addTab(self.problems, "问题")
        self.tabs.addTab(self.output, "输出")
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


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_TITLE)
        self.resize(1400, 860)
        self.config = load_qt_config()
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
        self.restore_session()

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
        self.act_check = QAction("自检当前语言", self)
        self.act_check.triggered.connect(self.check_language)
        self.act_ai = QAction("AI 助手", self)
        self.act_ai.setShortcut(QKeySequence("Ctrl+Shift+A"))
        self.act_ai.triggered.connect(self.toggle_ai)
        self.act_translate = QAction("翻译…", self)
        self.act_translate.setShortcut(QKeySequence("Ctrl+Shift+F"))
        self.act_translate.triggered.connect(lambda: TranslateDialog(self).exec())

    def build_menu(self):
        menu = self.menuBar()
        file_menu = menu.addMenu("文件")
        file_menu.addAction(self.act_new)
        file_menu.addAction(self.act_open)
        file_menu.addAction(self.act_save)
        edit_menu = menu.addMenu("编辑")
        edit_menu.addAction(self.act_find)
        run_menu = menu.addMenu("运行")
        run_menu.addAction(self.act_run)
        run_menu.addAction(self.act_stop)
        tool_menu = menu.addMenu("工具")
        tool_menu.addAction(self.act_ai)
        tool_menu.addAction(self.act_translate)
        tool_menu.addAction(self.act_check)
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
        self.status_label = QLabel("就绪")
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
            self.status_label.setText("语言 " + editor.highlighter.lang)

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

    def run_code(self):
        editor = self.current_editor()
        if not editor:
            return
        if self.proc and self.proc.state() != QProcess.ProcessState.NotRunning:
            return
        lang = editor.highlighter.lang
        text = editor.toPlainText()
        workdir = Path(tempfile.gettempdir()) / "yizhan_qt_run"
        workdir.mkdir(parents=True, exist_ok=True)
        suffix = {"python": ".py", "node": ".js", "java": ".java", "c": ".c", "cpp": ".cpp", "go": ".go", "rust": ".rs", "bash": ".sh", "powershell": ".ps1", "php": ".php"}.get(lang, ".txt")
        script = workdir / ("main" + suffix)
        script.write_text(text, encoding="utf-8")
        if lang == "python":
            cmd = [sys.executable, "-u", str(script)]
        elif lang == "node":
            cmd = ["node", str(script)]
        elif lang == "java":
            cmd = ["java", str(script)]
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
            cmd = ["bash", str(script)]
        elif lang == "powershell":
            cmd = ["powershell", "-NoProfile", "-File", str(script)]
        elif lang == "php":
            cmd = ["php", str(script)]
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
        self.output.append(self.decode(data))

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

    def accept(self):
        config = base.load_gui_config()
        config["ai"] = {
            "provider": self.provider_combo.currentText(),
            "model": self.model_combo.currentText().strip(),
            "api_key": self.key_edit.text().strip(),
            "base_url": self.base_edit.text().strip(),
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


class AiPanel(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.history = []
        layout = QVBoxLayout(self)
        self.chat = QTextEdit()
        self.chat.setReadOnly(True)
        self.chat.setStyleSheet("QTextEdit { background: #1e1e1e; color: #cccccc; border: none; }")
        self.input = QTextEdit()
        self.input.setMaximumHeight(90)
        self.input.setStyleSheet("QTextEdit { background: #3a3a3a; color: #cccccc; border: 1px solid #555555; }")
        self.send_btn = QPushButton("发送 (Ctrl+Enter)")
        self.send_btn.clicked.connect(self.send)
        self.settings_btn = QPushButton("⚙ 配置")
        self.settings_btn.clicked.connect(self.open_settings)
        layout.addWidget(self.chat, 1)
        layout.addWidget(self.input)
        self.input.setPlaceholderText("问点什么…")
        row = QHBoxLayout()
        row.addWidget(self.settings_btn)
        row.addWidget(self.send_btn, 1)
        layout.addLayout(row)

    def open_settings(self):
        AiSettingsDialog(self.main).exec()

    def send(self):
        text = self.input.toPlainText().strip()
        if not text:
            return
        config = base.load_gui_config().get("ai", {})
        key = (config.get("api_key") or "").strip()
        if not key:
            self.chat.append("未配置 API Key：先用 Tk 版设置页填，或改 ~/.yizhan/gui.json 的 ai 字段")
            return
        self.input.clear()
        self.chat.append("你：" + text)
        import yizhan_translate as translator

        system = "你是译站里的 AI 助手，用中文回答；代码问题直接给可运行的代码。"
        try:
            reply, usage = translator.call_llm(config, system, text)
        except Exception as exc:
            self.chat.append("失败：" + str(exc))
            return
        self.chat.append("AI：" + reply)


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
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
