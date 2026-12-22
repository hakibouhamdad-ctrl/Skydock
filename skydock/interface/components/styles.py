"""Thème sombre Windows 11 : cartes translucides, coins arrondis, accent bleu discret."""
ACCENT = "#5aa9ff"
OK, WARN, ERR = "#48cf90", "#ffb84c", "#f45f5f"

QSS = f"""
* {{ font-family: "Segoe UI Variable Text", "Segoe UI", "Inter", Arial; font-size: 10pt; color: #e8e9ee; }}
QMainWindow, QDialog, QStackedWidget, #page {{ background: #101114; }}
#sidebar {{ background: #0b0c0e; border-right: 1px solid rgba(255,255,255,0.06); }}
#brand {{ font-size: 15pt; font-weight: 600; padding: 4px 6px; }}
QPushButton#nav {{ text-align: left; padding: 10px 14px; border: none; border-radius: 10px; background: transparent; color: #b4b9c4; }}
QPushButton#nav:hover {{ background: rgba(255,255,255,0.06); }}
QPushButton#nav:checked {{ background: rgba(90,169,255,0.16); color: white; }}
#card {{ background: rgba(255,255,255,0.045); border: 1px solid rgba(255,255,255,0.08); border-radius: 14px; }}
#h1 {{ font-size: 20pt; font-weight: 600; }}
#h2 {{ font-size: 12pt; font-weight: 600; }}
#muted {{ color: #9aa0ab; }}
QPushButton {{ background: rgba(255,255,255,0.08); border: 1px solid rgba(255,255,255,0.10); border-radius: 9px; padding: 7px 14px; }}
QPushButton:hover {{ background: rgba(255,255,255,0.14); }}
QPushButton:pressed {{ background: rgba(255,255,255,0.05); }}
QPushButton:disabled {{ color: #666b75; background: rgba(255,255,255,0.03); border-color: rgba(255,255,255,0.05); }}
QPushButton[primary="true"] {{ background: {ACCENT}; color: #06121f; border: none; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: #7bbcff; }}
QPushButton[primary="true"]:disabled {{ background: rgba(90,169,255,0.25); color: rgba(6,18,31,0.6); }}
QPushButton[danger="true"] {{ background: rgba(244,95,95,0.22); border: 1px solid rgba(244,95,95,0.35); }}
QPushButton[danger="true"]:hover {{ background: rgba(244,95,95,0.35); }}
QLineEdit, QSpinBox, QComboBox, QTextEdit, QTextBrowser, QPlainTextEdit {{
    background: rgba(255,255,255,0.06); border: 1px solid rgba(255,255,255,0.10); border-radius: 9px; padding: 6px 10px;
    selection-background-color: rgba(90,169,255,0.45); }}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {{ border: 1px solid {ACCENT}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: #1a1c21; border: 1px solid rgba(255,255,255,0.12); selection-background-color: rgba(90,169,255,0.35); outline: none; }}
QCheckBox {{ spacing: 10px; }}
QCheckBox::indicator {{ width: 38px; height: 20px; border-radius: 10px; background: rgba(255,255,255,0.16); }}
QCheckBox::indicator:checked {{ background: {ACCENT}; }}
QRadioButton {{ spacing: 10px; }}
QRadioButton::indicator {{ width: 16px; height: 16px; border-radius: 9px; border: 2px solid rgba(255,255,255,0.35); background: transparent; }}
QRadioButton::indicator:checked {{ border: 2px solid {ACCENT}; background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5, stop:0 {ACCENT}, stop:0.55 {ACCENT}, stop:0.6 transparent); }}
QTabWidget::pane {{ border: none; top: -1px; }}
QTabBar::tab {{ background: transparent; color: #9aa0ab; padding: 8px 18px; border: none; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: white; border-bottom: 2px solid {ACCENT}; }}
QTabBar::tab:hover {{ color: white; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: rgba(255,255,255,0.18); border-radius: 5px; min-width: 28px; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView {{ background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,0.16); border-radius: 2px; }}
QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {ACCENT}; }}
QTableWidget, QListWidget {{ selection-background-color: rgba(90,169,255,0.25); alternate-background-color: transparent; background: rgba(255,255,255,0.03); border: 1px solid rgba(255,255,255,0.08); border-radius: 10px; gridline-color: transparent; outline: none; }}
QTableWidget::item, QListWidget::item {{ padding: 6px; border-radius: 6px; }}
QTableWidget::item:selected, QListWidget::item:selected {{ background: rgba(90,169,255,0.22); color: white; }}
QHeaderView::section {{ background: transparent; border: none; border-bottom: 1px solid rgba(255,255,255,0.08); padding: 6px; color: #9aa0ab; }}
QScrollBar:vertical {{ background: transparent; width: 10px; }}
QScrollBar::handle:vertical {{ background: rgba(255,255,255,0.18); border-radius: 5px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollArea {{ border: none; background: transparent; }}
QGroupBox {{ border: 1px solid rgba(255,255,255,0.08); border-radius: 12px; margin-top: 14px; padding: 14px 10px 8px 10px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #b4b9c4; }}
QToolTip {{ background: #1a1c21; color: white; border: 1px solid rgba(255,255,255,0.15); padding: 4px 8px; }}
"""
