"""Deterministic PTT watchdog and interruption check (no real audio recorded)."""
import os,tempfile,time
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
window.finish('')
end=time.monotonic()+1
while window.busy and time.monotonic()<end:app.processEvents();time.sleep(.01)
assert window.input.text()=='Test voice'
window.start_ptt();assert window.voice.open;window.cancel();assert not window.voice.open and not window.recording
window.server.close();runtime.cleanup();print('PTT interruption, repeated press, watchdog release, correction and cancel passed')
