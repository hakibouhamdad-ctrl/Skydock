import array
import math
import threading
import time

from skydock.config import Settings
from skydock.core.engine import Engine
from skydock.core.states import AgentState
from skydock.voice import microphone_manager as mic
from skydock.voice.speech_output import SpeechOutput, build_command
from skydock.voice.speech_recognition import SpeechRecognizer
from skydock.voice.voice_service import VoiceService
from tests.helpers import wait_until


def tone(ms, amp):
    n = 16 * ms
    a = array.array("h", (int(amp * math.sin(i * 0.3)) for i in range(n)))
    return a.tobytes()


def blocks(seq):
    """seq : liste de (durée_ms, amplitude) ; produit des blocs de 100 ms ; suit les fermetures."""
    state = {"closed": False}
    def gen():
        try:
            for ms, amp in seq:
                for _ in range(ms // 100):
                    yield tone(100, amp)
            while True:
                yield tone(100, 0)
        finally:
            state["closed"] = True
    return gen, state


def test_vad_stops_after_silence_and_returns_speech_only():
    g, st = blocks([(500, 0), (600, 5000), (3000, 0)])
    pcm = mic.record_utterance(g, threading.Event(), silence_ms=800, max_s=30)
    assert pcm is not None and 600 * 32 <= len(pcm) <= (300 + 600 + 900) * 32 + 3200
    assert st["closed"]                                    # micro relâché


def test_vad_returns_none_when_nobody_speaks():
    g, st = blocks([(500, 0)])
    assert mic.record_utterance(g, threading.Event(), silence_ms=500, max_s=2) is None and st["closed"]


def test_vad_stop_event_cancels_immediately():
    g, st = blocks([(100000, 5000)]); ev = threading.Event(); ev.set()
    assert mic.record_utterance(g, ev, 1000, 30) is None and st["closed"]


def test_recognizer_lazy_load_and_release():
    created = []
    class Seg:  text = " bonjour le monde "
    class Model:
        def transcribe(self, audio, **kw): created.append(len(audio)); return [Seg()], None
    r = SpeechRecognizer("tiny", "fr", model_factory=lambda s: Model())
    assert not r.loaded
    assert r.transcribe(tone(500, 3000)) == "bonjour le monde" and r.loaded and created == [8000]
    r.release(); assert not r.loaded


def test_tts_command_never_embeds_text():
    cmd = " ".join(build_command())
    assert "SKYDOCK_TTS_TEXT" in cmd and "bonjour" not in cmd
    assert SpeechOutput().speak("") is False


def make_service(qapp, seq, text="ouvre le bloc-notes", avail=True, engine=None):
    s = Settings(); eng = engine or Engine()
    g, st = blocks(seq)
    class FakeRec(SpeechRecognizer):
        def __init__(self, size, lang): super().__init__(size, lang, model_factory=lambda s_: type("M", (), {
            "transcribe": lambda self_, a, **k: ([type("S", (), {"text": text})()], None)})())
    svc = VoiceService(s, eng, stream_factory=g, recognizer_factory=FakeRec, available=lambda: avail)
    return svc, eng, st


def test_voice_flow_listening_indicator_then_transcript(qapp):
    svc, eng, st = make_service(qapp, [(300, 0), (700, 5000)])
    got, states = [], []
    svc.transcript.connect(got.append); eng.state_changed.connect(lambda s, d: states.append(s))
    assert svc.start()
    assert svc.listening                                                # le micro n'est ouvert que pendant l'écoute
    assert wait_until(qapp, lambda: got == ["ouvre le bloc-notes"], 10)
    assert not svc.listening and eng.state is AgentState.IDLE and st["closed"]
    assert states[0] == "listening"                                      # l'indicateur d'écoute a bien été émis en premier


def test_voice_interrupt_releases_mic_and_sends_nothing(qapp):
    svc, eng, st = make_service(qapp, [(100000, 0)])
    got, errs = [], []
    svc.transcript.connect(got.append); svc.error.connect(errs.append)
    svc.start(); time.sleep(0.2); svc.stop()
    assert wait_until(qapp, lambda: not svc.listening, 5)
    assert got == [] and errs == [] and st["closed"] and eng.state is AgentState.IDLE


def test_voice_unavailable_or_disabled_is_reported_not_faked(qapp):
    svc, eng, _ = make_service(qapp, [], avail=False); errs = []
    svc.error.connect(errs.append)
    assert not svc.start() and errs and "README" in errs[0]
    svc.settings.voice.enabled = False
    assert "désactivée" in svc.availability()[1]


def test_voice_refused_while_task_running(qapp):
    eng = Engine(); gate = threading.Event(); eng.set_runner(lambda c: (gate.wait(5), "ok")[1])
    eng.submit("x")
    svc, _, _ = make_service(qapp, [(500, 5000)], engine=eng); errs = []
    svc.error.connect(errs.append)
    assert not svc.start() and "tâche" in errs[0]
    gate.set(); wait_until(qapp, lambda: not eng.busy)


def test_quiet_microphone_is_heard_and_first_syllable_kept():
    g, _ = blocks([(500, 0), (600, 400), (2000, 0)])         # voix faible (ancien seuil fixe : ignorée)
    pcm = mic.record_utterance(g, threading.Event(), silence_ms=700, max_s=30)
    assert pcm is not None and pcm[:3200] == bytes(3200)      # du silence précède la parole : rien n'est coupé
