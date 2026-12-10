"""Speaking through the screen reader.

NVDA is used directly through its controller DLL. If NVDA is not running,
Windows' own SAPI voice is used instead (through pywin32 if it is installed),
and failing that the text is only printed and logged.
"""
import ctypes
import logging
import os
import threading

log = logging.getLogger("speech")

HERE = os.path.dirname(os.path.abspath(__file__))
from . import profile
DLL = os.path.join(profile.LIB, "nvdaControllerClient64.dll")


class Speech:
    def __init__(self):
        self._lock = threading.Lock()
        self.nvda = None
        self.sapi = None
        self.last = ""
        try:
            self.nvda = ctypes.WinDLL(DLL)
            self.nvda.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
        except OSError as exc:
            log.warning("NVDA controller not loaded: %s", exc)
        if not self.nvda_running():
            try:
                import win32com.client  # type: ignore
                self.sapi = win32com.client.Dispatch("SAPI.SpVoice")
            except Exception:
                self.sapi = None

    def nvda_running(self):
        return bool(self.nvda) and self.nvda.nvdaController_testIfRunning() == 0

    def say(self, text, interrupt=False, remember=True):
        text = (text or "").strip()
        if not text:
            return
        if remember:
            self.last = text
        log.info("SAY%s %s", "!" if interrupt else "", text)
        print(text)
        with self._lock:
            if self.nvda_running():
                if interrupt:
                    self.nvda.nvdaController_cancelSpeech()
                self.nvda.nvdaController_speakText(text)
            elif self.sapi is not None:
                # 1 = async, 2 = purge what was queued before
                self.sapi.Speak(text, 1 | (2 if interrupt else 0))

    def stop(self):
        with self._lock:
            if self.nvda_running():
                self.nvda.nvdaController_cancelSpeech()
