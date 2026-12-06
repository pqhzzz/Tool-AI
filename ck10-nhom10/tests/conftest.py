import os, sys, tempfile
from pathlib import Path
_t = tempfile.mkdtemp()
os.environ.update(DB_PATH=os.path.join(_t, "test.db"), OUT_DIR=_t, LLM_MODE="offline")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
