"""Render representative UI states with synthetic, non-private text."""
import os,tempfile,threading
from pathlib import Path
runtime=tempfile.TemporaryDirectory(prefix='dive-ui-preview-')
os.environ['XDG_RUNTIME_DIR']=runtime.name
os.environ['QT_QPA_PLATFORM']='offscreen'
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QTimer
from dive.ui import Assistant
app=QApplication([])
Path(runtime.name,'omarchy-dive').mkdir()
window=Assistant();target=Path('artifacts/screenshots');target.mkdir(parents=True,exist_ok=True)
def grab(w,name):
    app.processEvents();w.grab().save(str(target/name))
window.show();grab(window,'expanded.png')
window.recording=True;window.voice.level=.04;window.show_compact('Listening');window.update_wave();grab(window.compact,'listening.png');window.recording=False
window.busy=True;window.voice_request=True;window.elide_preview(window.compact_query,'You: What workspace am I on?');window.set_status('Thinking');grab(window.compact,'thinking.png')
window.set_status('Switching workspace');grab(window.compact,'acting.png')
window.set_status('Completed · expand for full reply');window.elide_preview(window.compact_response,'You are on workspace 3.');grab(window.compact,'voice-result.png')
window.busy=False;window.voice_request=False;window.restore();window.output.setPlainText('You  Describe the available workspaces.\n\nWorkspace 1 · Browser\nWorkspace 2 · Terminal\nWorkspace 3 · Notes\n\nYou are currently on workspace 3. To switch, ask Dive to open the workspace by number. Guidance can also highlight controls in a visible application.');grab(window,'long-response.png')
def confirm_snapshot():
    grab(window.confirm_dialog,'confirmation.png');window.confirm_dialog.reject()
QTimer.singleShot(100,confirm_snapshot)
window.ask_confirmation({'name':'click_target','args':{'target':'Delete test item','window':'Disposable fixture'},'event':threading.Event(),'allowed':False})
window.cancel();window.server.close();runtime.cleanup()
print('Rendered 7 representative states')
