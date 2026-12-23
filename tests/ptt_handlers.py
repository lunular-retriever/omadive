"""Deterministic PTT watchdog and interruption check (no real audio recorded)."""
import os,tempfile,time,asyncio,threading
from unittest.mock import patch
from dive.local_http import run_cancellable
from pathlib import Path
runtime=tempfile.TemporaryDirectory(prefix='dive-ptt-')
os.environ['XDG_RUNTIME_DIR']=runtime.name
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication
from dive.ui import Assistant
app=QApplication([]);Path(runtime.name,'omarchy-dive').mkdir()
window=Assistant();window.settings['auto_submit']=False
class FakeVoice:
    level=0.1
    def __init__(self):self.open=False;self.stops=0
    def start(self):self.open=True
    def stop(self):self.open=False;self.stops+=1
    def take_audio(self):self.open=False;return ['synthetic']
    def poll_ptt_preview(self):pass
    def partial_text(self):return ''
    def transcribe(self,audio):assert audio==['synthetic'];return 'Test voice'
window.voice=FakeVoice()
window.busy=True
old=window.cancelled
window.start_ptt();assert old.is_set() and window.voice.stops==1 and window.voice.open
window.start_ptt();assert window.voice.stops==1
window.record_limit.start(30)
end=time.monotonic()+1
while window.recording and time.monotonic()<end:app.processEvents();time.sleep(.01)
assert not window.voice.open and not window.recording and window.pending_transcription
assert 'Microphone off' in window.status.text()
window.post_ui('status', 'Reading screen');window.process_ui_events()
assert 'Microphone off' in window.status.text()
window.finish('')
end=time.monotonic()+1
while window.busy and time.monotonic()<end:app.processEvents();time.sleep(.01)
assert window.input.text()=='Test voice'
window.start_ptt();assert window.voice.open;window.cancel();assert not window.voice.open and not window.recording
marker=Path(runtime.name,'hold-marker');window.start_ptt(hold_marker=marker);assert not window.recording
marker.touch();window.start_ptt(hold_marker=marker);assert window.recording
marker.unlink();end=time.monotonic()+1
while (window.recording or window.busy) and time.monotonic()<end:app.processEvents();time.sleep(.01)
assert not window.recording and not window.voice.open and not window.busy and window.input.text()=='Test voice'
# Exercise the real GUI event queue with an interrupted request worker stalled in
# inference. Releasing must automatically transcribe as soon as cancellation exits.
entered=threading.Event()
class FakeBrain:
    def close(self):pass
def stalled_response(brain, history, action, confirm, cancelled, *args, **kwargs):
    async def stalled():
        entered.set();await asyncio.sleep(60)
    run_cancellable(stalled, cancelled, 120)
    yield 'unreachable'
with patch('dive.ui.ensure_strata'),patch('dive.ui.StrataBrain',FakeBrain),patch('dive.ui.respond',stalled_response):
    window.start_request('Synthetic task');assert entered.wait(1)
    window.start_ptt();window.end_ptt();begin=time.monotonic()
    while window.busy and time.monotonic()-begin<1:app.processEvents();time.sleep(.01)
    # The pending audio must be transcribed without manually calling finish().
    assert not window.busy and not window.recording and not window.pending_transcription
    assert window.input.text()=='Test voice'
window.server.close();runtime.cleanup();print('PTT interruption, released status, stale progress, watchdog, correction, cancel and missing release recovery and interrupted inference handoff passed')
