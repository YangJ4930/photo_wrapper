import os
import sys
from typing import List

from PySide6.QtCore import Qt, QSize, QUrl
from PySide6.QtGui import QPixmap, QImageReader, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QFileDialog,
    QLabel,
    QLineEdit,
    QSpinBox,
    QSlider,
    QComboBox,
    QCheckBox,
    QGroupBox,
    QFormLayout,
    QMessageBox,
    QAbstractItemView,
)

# Use utilities from the existing CLI for watermark drawing and EXIF date
try:
    from photo_exif_dates import (
        extract_date_from_exif,
        POS_CHOICES,
        annotate_image,
    )
except Exception as e:
    print("Failed to import watermark utilities from photo_exif_dates.py:", e, file=sys.stderr)
    print("Ensure the file exists and is error-free.", file=sys.stderr)
    raise

SUPPORTED_EXTS = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".webp", ".bmp"}


def is_image_file(path: str) -> bool:
    ext = os.path.splitext(path)[1].lower()
    return ext in SUPPORTED_EXTS


class DraggableListWidget(QListWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setIconSize(QSize(96, 96))
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            urls = event.mimeData().urls()
            paths = []
            for url in urls:
                local = url.toLocalFile()
                if not local:
                    continue
                if os.path.isdir(local):
                    # add images recursively from folder
                    for root, _, files in os.walk(local):
                        for name in files:
                            fp = os.path.join(root, name)
                            if is_image_file(fp):
                                paths.append(fp)
                else:
                    if is_image_file(local):
                        paths.append(local)
            self.add_image_items(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)

    def add_image_items(self, paths: List[str]):
        for p in paths:
            self.add_image_item(p)

    def add_image_item(self, path: str):
        if not os.path.isfile(path) or not is_image_file(path):
            return
        # avoid duplicates
        for i in range(self.count()):
            item = self.item(i)
            if item and item.data(Qt.UserRole) == path:
                return
        item = QListWidgetItem()
        item.setText(os.path.basename(path))
        item.setToolTip(path)
        item.setData(Qt.UserRole, path)
        icon = make_icon_from_file(path, self.iconSize())
        if icon is not None:
            item.setIcon(icon)
        self.addItem(item)

    def get_all_paths(self) -> List[str]:
        out = []
        for i in range(self.count()):
            item = self.item(i)
            if item:
                out.append(item.data(Qt.UserRole))
        return out


def make_icon_from_file(path: str, size: QSize) -> QIcon | None:
    try:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        img = reader.read()
        if img.isNull():
            pix = QPixmap(path)
        else:
            pix = QPixmap.fromImage(img)
        if not pix.isNull():
            return QIcon(pix.scaled(size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        return None
    except Exception:
        return None


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("图片水印（EXIF日期）应用")
        self.resize(1000, 650)

        # central layout
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QHBoxLayout(central)

        # left: list
        left_layout = QVBoxLayout()
        self.list_widget = DraggableListWidget()
        left_layout.addWidget(QLabel("已导入图片（支持拖拽、文件选择、批量导入文件夹）"))
        left_layout.addWidget(self.list_widget)

        btn_layout = QHBoxLayout()
        self.btn_add_files = QPushButton("添加文件")
        self.btn_add_folder = QPushButton("添加文件夹")
        self.btn_clear = QPushButton("清空列表")
        btn_layout.addWidget(self.btn_add_files)
        btn_layout.addWidget(self.btn_add_folder)
        btn_layout.addWidget(self.btn_clear)
        left_layout.addLayout(btn_layout)

        root_layout.addLayout(left_layout, 2)

        # right: controls
        right_layout = QVBoxLayout()

        # Watermark controls
        wm_group = QGroupBox("水印设置")
        wm_form = QFormLayout()
        self.input_text = QLineEdit()
        self.input_text.setPlaceholderText("自定义水印文本；如果选择使用EXIF日期则忽略此项")
        self.chk_use_exif = QCheckBox("使用EXIF拍摄日期作为水印（YYYY-MM-DD）")
        self.spin_font_size = QSpinBox()
        self.spin_font_size.setRange(6, 256)
        self.spin_font_size.setValue(36)
        self.input_color = QLineEdit("#FFFFFF")
        self.input_color.setPlaceholderText("颜色，如 #FFFFFF 或 red 或 255,0,0")
        self.slider_opacity = QSlider(Qt.Horizontal)
        self.slider_opacity.setRange(0, 255)
        self.slider_opacity.setValue(200)
        self.spin_margin = QSpinBox()
        self.spin_margin.setRange(0, 200)
        self.spin_margin.setValue(20)
        self.combo_position = QComboBox()
        self.combo_position.addItems(POS_CHOICES)
        self.font_path = QLineEdit()
        self.font_path.setPlaceholderText("字体文件路径（.ttf/.otf，可选）")
        btn_font_browse = QPushButton("选择字体文件")

        wm_form.addRow("水印文本：", self.input_text)
        wm_form.addRow("使用EXIF日期：", self.chk_use_exif)
        wm_form.addRow("字体大小：", self.spin_font_size)
        wm_form.addRow("字体颜色：", self.input_color)
        wm_form.addRow("不透明度：", self.slider_opacity)
        wm_form.addRow("文字位置：", self.combo_position)
        wm_form.addRow("边距：", self.spin_margin)
        row_font = QHBoxLayout()
        row_font.addWidget(self.font_path)
        row_font.addWidget(btn_font_browse)
        row_font_w = QWidget()
        row_font_w.setLayout(row_font)
        wm_form.addRow("字体文件：", row_font_w)

        wm_group.setLayout(wm_form)
        right_layout.addWidget(wm_group)

        # Output controls
        out_group = QGroupBox("导出设置")
        out_form = QFormLayout()
        self.output_dir = QLineEdit()
        self.output_dir.setPlaceholderText("选择导出文件夹（默认禁止导出到原文件夹）")
        btn_out_browse = QPushButton("选择输出文件夹")
        self.combo_format = QComboBox()
        self.combo_format.addItems(["JPEG", "PNG"])  # 用户可选择输出格式
        # 命名规则
        self.combo_naming = QComboBox()
        self.combo_naming.addItems(["保留原文件名", "添加前缀", "添加后缀"])
        self.naming_text = QLineEdit()
        self.naming_text.setPlaceholderText("前缀或后缀内容（当选择添加前缀/后缀时生效）")

        out_form.addRow("输出文件夹：", self.output_dir)
        out_form.addRow("选择输出文件夹：", btn_out_browse)
        out_form.addRow("输出格式：", self.combo_format)
        out_form.addRow("命名规则：", self.combo_naming)
        out_form.addRow("前缀/后缀：", self.naming_text)

        out_group.setLayout(out_form)
        right_layout.addWidget(out_group)

        # actions
        self.btn_export = QPushButton("开始导出")
        self.status_label = QLabel("准备就绪")
        right_layout.addWidget(self.btn_export)
        right_layout.addWidget(self.status_label)
        right_layout.addStretch(1)

        root_layout.addLayout(right_layout, 3)

        # connections
        self.btn_add_files.clicked.connect(self.on_add_files)
        self.btn_add_folder.clicked.connect(self.on_add_folder)
        self.btn_clear.clicked.connect(self.on_clear)
        btn_font_browse.clicked.connect(self.on_browse_font)
        btn_out_browse.clicked.connect(self.on_browse_output)
        self.btn_export.clicked.connect(self.on_export)

    # --- actions ---
    def on_add_files(self):
        files, _ = QFileDialog.getOpenFileNames(
            self, "选择图片文件", "", "Images (*.jpg *.jpeg *.png *.bmp *.tif *.tiff *.webp)"
        )
        self.list_widget.add_image_items(files)
        self.update_status()

    def on_add_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "选择图片文件夹", "")
        if folder:
            paths = []
            for root, _, files in os.walk(folder):
                for name in files:
                    fp = os.path.join(root, name)
                    if is_image_file(fp):
                        paths.append(fp)
            self.list_widget.add_image_items(paths)
            self.update_status()

    def on_clear(self):
        self.list_widget.clear()
        self.update_status()

    def on_browse_font(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择字体文件", "", "Font Files (*.ttf *.otf)"
        )
        if path:
            self.font_path.setText(path)

    def on_browse_output(self):
        folder = QFileDialog.getExistingDirectory(self, "选择导出文件夹", "")
        if folder:
            self.output_dir.setText(folder)

    def update_status(self):
        count = self.list_widget.count()
        self.status_label.setText(f"已导入图片：{count} 张")

    def on_export(self):
        paths = self.list_widget.get_all_paths()
        if not paths:
            QMessageBox.warning(self, "提示", "请先导入图片")
            return
        out_dir = self.output_dir.text().strip()
        if not out_dir:
            QMessageBox.warning(self, "提示", "请先选择导出文件夹")
            return
        # 默认禁止导出到原文件夹：如果所有图片都来自同一个文件夹且与输出文件夹相同，则阻止
        parent_dirs = {os.path.dirname(p) for p in paths}
        if len(parent_dirs) == 1:
            src_parent = next(iter(parent_dirs))
            if os.path.abspath(src_parent) == os.path.abspath(out_dir):
                QMessageBox.warning(self, "提示", "默认禁止导出到原文件夹，请选择其他文件夹")
                return

        # ensure output exists
        os.makedirs(out_dir, exist_ok=True)

        # gather watermark settings
        use_exif = self.chk_use_exif.isChecked()
        text_input = self.input_text.text().strip()
        font_size = self.spin_font_size.value()
        color = self.input_color.text().strip() or "#FFFFFF"
        opacity = self.slider_opacity.value()
        position = self.combo_position.currentText()
        margin = self.spin_margin.value()
        font_path = self.font_path.text().strip() or None

        # naming
        naming_mode = self.combo_naming.currentText()
        naming_value = self.naming_text.text().strip()
        out_fmt = self.combo_format.currentText().lower()  # 'jpeg' or 'png'
        ext = ".jpg" if out_fmt == "jpeg" else ".png"

        processed = 0
        skipped = 0
        failed = 0

        for src in paths:
            # determine text
            wm_text = None
            if use_exif:
                wm_text = extract_date_from_exif(src)
            if not wm_text:
                wm_text = text_input
            if not wm_text:
                skipped += 1
                continue

            # naming rules
            base_name = os.path.splitext(os.path.basename(src))[0]
            if naming_mode == "添加前缀" and naming_value:
                out_name = f"{naming_value}{base_name}{ext}"
            elif naming_mode == "添加后缀" and naming_value:
                out_name = f"{base_name}{naming_value}{ext}"
            else:
                out_name = f"{base_name}{ext}"

            out_path = os.path.join(out_dir, out_name)

            ok = annotate_image(
                src_path=src,
                text=wm_text,
                out_path=out_path,
                font_size=font_size,
                color=color,
                opacity=opacity,
                position=position,
                margin=margin,
                font_path=font_path,
            )
            if ok:
                processed += 1
            else:
                failed += 1

        self.status_label.setText(f"导出完成：成功 {processed}，跳过 {skipped}，失败 {failed}")
        QMessageBox.information(self, "完成", f"成功 {processed}，跳过 {skipped}，失败 {failed}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = MainWindow()
    w.show()
    sys.exit(app.exec())