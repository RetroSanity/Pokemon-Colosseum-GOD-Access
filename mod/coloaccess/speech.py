"""Speaking through the screen reader.

Prism (lib/prism.dll, github.com/ethindp/prism) is used first: it speaks through whichever
screen reader is running (NVDA, JAWS, Narrator, ZDSR, System Access and others) or, with
none running, a Windows voice, and it notices when a screen reader is started or closed.
Without Prism, NVDA is used directly through its controller DLL, and failing that Windows'
own SAPI voice (through pywin32 if it is installed). The text is always logged too.
"""
import ctypes
import logging
import os
import threading
import time

log = logging.getLogger("speech")

HERE = os.path.dirname(os.path.abspath(__file__))
from . import profile
DLL = os.path.join(profile.LIB, "nvdaControllerClient64.dll")
PRISM_DLL = os.path.join(profile.LIB, "prism.dll")

PRISM_E_NOT_INITIALIZED = 1
PRISM_E_BACKEND_NOT_AVAILABLE = 16

_AVAILABILITY = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint64, ctypes.c_char_p, ctypes.c_bool)
_BASELINE = ctypes.CFUNCTYPE(None, ctypes.c_void_p)


class _PrismConfig(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint8),
                ("registry", ctypes.c_void_p),
                ("availability_callback", _AVAILABILITY),
                ("availability_userdata", ctypes.c_void_p),
                ("availability_poll_interval_ms", ctypes.c_uint32),
                ("availability_debounce_samples", ctypes.c_uint32),
                ("availability_backoff_max_ms", ctypes.c_uint32),
                ("availability_auto_power_manage", ctypes.c_bool),
                ("availability_baseline_callback", _BASELINE)]


class Prism:
    """prism.dll: one way to talk through every screen reader it knows, or a Windows voice."""

    def __init__(self):
        self.ctx = None
        self.backend = None
        self.name = "none"
        self.reselect = True          # set by Prism's own thread when what is running changes
        self.tried = 0.0
        dll = ctypes.CDLL(PRISM_DLL)
        dll.prism_config_init.restype = _PrismConfig
        dll.prism_init.argtypes = [ctypes.POINTER(_PrismConfig)]
        dll.prism_init.restype = ctypes.c_void_p
        dll.prism_registry_create_best.argtypes = [ctypes.c_void_p]
        dll.prism_registry_create_best.restype = ctypes.c_void_p
        dll.prism_backend_free.argtypes = [ctypes.c_void_p]
        dll.prism_backend_name.argtypes = [ctypes.c_void_p]
        dll.prism_backend_name.restype = ctypes.c_char_p
        dll.prism_backend_output.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool]
        dll.prism_backend_output.restype = ctypes.c_int
        dll.prism_backend_stop.argtypes = [ctypes.c_void_p]
        dll.prism_backend_stop.restype = ctypes.c_int
        self.dll = dll
        # (kept so they aren't freed while Prism can still call them)
        self._on_change = _AVAILABILITY(lambda user, ident, name, available: self._changed())
        self._on_baseline = _BASELINE(lambda user: self._changed())
        cfg = dll.prism_config_init()
        cfg.availability_callback = self._on_change
        cfg.availability_baseline_callback = self._on_baseline
        self.ctx = dll.prism_init(ctypes.byref(cfg))
        if not self.ctx:
            raise OSError("prism_init failed")

    def _changed(self):
        self.reselect = True

    def _pick(self):
        if self.reselect:
            self.reselect = False
            self._free()
            self.tried = 0.0
        if not self.backend:
            now = time.monotonic()
            if self.tried and now - self.tried < 2.0:
                return None
            self.tried = now
            self.backend = self.dll.prism_registry_create_best(self.ctx)
            name = self.dll.prism_backend_name(self.backend) if self.backend else None
            new_name = name.decode("utf-8", "replace") if name else "none"
            if new_name != self.name:
                log.info("speaking through %s (Prism)", new_name)
            self.name = new_name
        return self.backend

    def _free(self):
        if self.backend:
            self.dll.prism_backend_free(self.backend)
            self.backend = None

    def say(self, text, interrupt):
        backend = self._pick()
        if not backend:
            return False
        data = text.encode("utf-8")
        err = self.dll.prism_backend_output(backend, data, bool(interrupt))
        if err in (PRISM_E_BACKEND_NOT_AVAILABLE, PRISM_E_NOT_INITIALIZED):
            # The screen reader was closed: pick again straight away.
            self._free()
            self.tried = 0.0
            backend = self._pick()
            if not backend:
                return False
            err = self.dll.prism_backend_output(backend, data, bool(interrupt))
        return err == 0

    def stop(self):
        backend = self._pick()
        if backend:
            self.dll.prism_backend_stop(backend)
            return True
        return False


class Speech:
    def __init__(self):
        self._lock = threading.Lock()
        self.prism = None
        self.nvda = None
        self.sapi = None
        self.last = ""
        try:
            self.prism = Prism()
        except Exception as exc:
            log.warning("Prism not loaded: %s", exc)
            self.prism = None
        try:
            self.nvda = ctypes.WinDLL(DLL)
            self.nvda.nvdaController_speakText.argtypes = [ctypes.c_wchar_p]
        except OSError as exc:
            log.warning("NVDA controller not loaded: %s", exc)
        if not self.prism and not self.nvda_running():
            self._load_sapi()

    def _load_sapi(self):
        if self.sapi is None:
            try:
                import win32com.client  # type: ignore
                self.sapi = win32com.client.Dispatch("SAPI.SpVoice")
            except Exception:
                self.sapi = False
        return self.sapi or None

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
            if self.prism is not None:
                try:
                    if self.prism.say(text, interrupt):
                        return
                except Exception:
                    log.exception("Prism")
            if self.nvda_running():
                if interrupt:
                    self.nvda.nvdaController_cancelSpeech()
                self.nvda.nvdaController_speakText(text)
            elif self._load_sapi():
                # 1 = async, 2 = purge what was queued before
                self.sapi.Speak(text, 1 | (2 if interrupt else 0))

    def stop(self):
        with self._lock:
            if self.prism is not None:
                try:
                    if self.prism.stop():
                        return
                except Exception:
                    log.exception("Prism")
            if self.nvda_running():
                self.nvda.nvdaController_cancelSpeech()
