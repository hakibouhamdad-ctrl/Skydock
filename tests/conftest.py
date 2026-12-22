import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["SKYDOCK_DATA_DIR"] = tempfile.mkdtemp(prefix="skydock-tests-")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest


@pytest.fixture(scope="session")
def qapp():
    from PyQt6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


import traceback


def _hook(et, ev, tb):                       # PyQt6 abandonne le processus sur toute exception dans un slot : on la montre
    traceback.print_exception(et, ev, tb, file=sys.__stderr__)


sys.excepthook = _hook
