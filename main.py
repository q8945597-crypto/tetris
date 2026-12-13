import json
import math
import os
import random
import struct
import wave
from kivy.app import App
from kivy.clock import Clock
from kivy.core.audio import SoundLoader
from kivy.core.text import Label as CoreLabel
from kivy.core.window import Window
from kivy.graphics import (
    ClearBuffers,
    ClearColor,
    Color,
    Fbo,
    InstructionGroup,
    Line,
    Rectangle,
    RoundedRectangle,
)
from kivy.uix.widget import Widget
from kivy.utils import platform

COLS = 10
ROWS = 20

SHAPES = {
    "I": [
        [(0, 1), (1, 1), (2, 1), (3, 1)],
        [(2, 0), (2, 1), (2, 2), (2, 3)],
        [(0, 2), (1, 2), (2, 2), (3, 2)],
        [(1, 0), (1, 1), (1, 2), (1, 3)],
    ],
    "O": [
        [(1, 0), (2, 0), (1, 1), (2, 1)],
    ],
    "T": [
        [(1, 0), (0, 1), (1, 1), (2, 1)],
        [(1, 0), (1, 1), (2, 1), (1, 2)],
        [(0, 1), (1, 1), (2, 1), (1, 2)],
        [(1, 0), (0, 1), (1, 1), (1, 2)],
    ],
    "S": [
        [(1, 0), (2, 0), (0, 1), (1, 1)],
        [(1, 0), (1, 1), (2, 1), (2, 2)],
        [(1, 1), (2, 1), (0, 2), (1, 2)],
        [(0, 0), (0, 1), (1, 1), (1, 2)],
    ],
    "Z": [
        [(0, 0), (1, 0), (1, 1), (2, 1)],
        [(2, 0), (1, 1), (2, 1), (1, 2)],
        [(0, 1), (1, 1), (1, 2), (2, 2)],
        [(1, 0), (0, 1), (1, 1), (0, 2)],
    ],
    "J": [
        [(0, 0), (0, 1), (1, 1), (2, 1)],
        [(1, 0), (2, 0), (1, 1), (1, 2)],
        [(0, 1), (1, 1), (2, 1), (2, 2)],
        [(1, 0), (1, 1), (0, 2), (1, 2)],
    ],
    "L": [
        [(2, 0), (0, 1), (1, 1), (2, 1)],
        [(1, 0), (1, 1), (1, 2), (2, 2)],
        [(0, 1), (1, 1), (2, 1), (0, 2)],
        [(0, 0), (1, 0), (1, 1), (1, 2)],
    ],
}

# 主色、顶部内高光、底部暗边倒角
COLORS = {
    "I": ((0.14, 0.84, 0.94, 1), (0.64, 0.97, 1.00, 0.52), (0.05, 0.42, 0.52, 0.72)),
    "O": ((0.98, 0.80, 0.16, 1), (1.00, 0.95, 0.64, 0.52), (0.56, 0.40, 0.04, 0.72)),
    "T": ((0.70, 0.36, 0.96, 1), (0.88, 0.70, 1.00, 0.52), (0.34, 0.12, 0.56, 0.72)),
    "S": ((0.20, 0.84, 0.48, 1), (0.64, 0.96, 0.78, 0.52), (0.06, 0.44, 0.22, 0.72)),
    "Z": ((0.96, 0.30, 0.38, 1), (1.00, 0.68, 0.72, 0.52), (0.52, 0.10, 0.16, 0.72)),
    "J": ((0.26, 0.54, 0.98, 1), (0.68, 0.82, 1.00, 0.52), (0.08, 0.24, 0.56, 0.72)),
    "L": ((0.98, 0.54, 0.18, 1), (1.00, 0.80, 0.60, 0.52), (0.56, 0.24, 0.04, 0.72)),
}

# 一次消四行 (1600) 是四次单消 (4 * 100 = 400) 的 4 倍
LINE_SCORES = {1: 100, 2: 300, 3: 600, 4: 1600}
POINTS_PER_LEVEL = 2000


class SoundBank:
    """启动时生成极短单声道 WAV 并预加载，无外部资源依赖。"""

    def __init__(self, cache_dir):
        self.sounds = {}
        try:
            os.makedirs(cache_dir, exist_ok=True)
            specs = {
                "move": [(260, 0.035, 0.12)],
                "rotate": [(380, 0.03, 0.14), (520, 0.04, 0.14)],
                "drop": [(170, 0.06, 0.22), (110, 0.07, 0.18)],
                "clear": [(523, 0.06, 0.22), (659, 0.07, 0.22), (784, 0.09, 0.20)],
                "tetris": [(523, 0.06, 0.24), (659, 0.06, 0.24), (784, 0.07, 0.24), (1046, 0.14, 0.26)],
                "level": [(440, 0.06, 0.20), (554, 0.06, 0.20), (659, 0.06, 0.20), (880, 0.12, 0.22)],
                "over": [(320, 0.11, 0.22), (240, 0.12, 0.22), (160, 0.18, 0.22)],
            }
            for name, notes in specs.items():
                path = os.path.join(cache_dir, f"sfx_{name}.wav")
                if not os.path.exists(path):
                    self._write_wav(path, notes)
                snd = SoundLoader.load(path)
                if snd is not None:
                    self.sounds[name] = snd
        except Exception:
            self.sounds = {}

    @staticmethod
    def _write_wav(path, notes, sr=16000):
        frames = bytearray()
        for freq, dur, vol in notes:
            total = max(1, int(sr * dur))
            for i in range(total):
                env = 1.0 - (i / total)
                sample = math.sin(2.0 * math.pi * freq * (i / sr)) * vol * env
                val = max(-32767, min(32767, int(sample * 32767)))
                frames.extend(struct.pack("<h", val))
        with wave.open(path, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(frames)

    def play(self, name):
        try:
            snd = self.sounds.get(name)
            if snd is not None:
                snd.stop()
                snd.play()
        except Exception:
            pass


def trigger_vibrate(ms):
    if platform != "android":
        return
    try:
        from jnius import autoclass

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        Context = autoclass("android.content.Context")
        activity = PythonActivity.mActivity
        vibrator = activity.getSystemService(Context.VIBRATOR_SERVICE)
        if vibrator is not None and vibrator.hasVibrator():
            vibrator.vibrate(int(ms))
    except Exception:
        pass


class TetrisWidget(Widget):
    def __init__(self, data_dir, **kwargs):
        super().__init__
