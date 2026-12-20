"""Bounded conventional tool loop with an independent authorization gate."""
import json
import subprocess
from threading import Event

from dive import desktop


def tool(name, description, properties):
    return {'type':'function','function':{'name':name,'description':description,
        'parameters':{'type':'object','properties':{k:{'type':v} for k,v in properties.items()},
                      'required':list(properties),'additionalProperties':False}}}

READ_TOOLS = {
    'list_windows': (desktop.windows, tool('list_windows','List windows and addresses',{})),
    'active_window': (lambda: desktop.hypr('activewindow'), tool('active_window','Identify active window',{})),
}
ACTION_TOOLS = {
    'workspace': (desktop.workspace, tool('workspace','Switch workspace',{'number':'integer'})),
    'focus': (desktop.focus, tool('focus','Focus window by exact address',{'address':'string'})),
    'move_window': (desktop.move_window, tool('move_window','Move window to workspace',{'address':'string','number':'integer'})),
    'launch': (desktop.launch, tool('launch','Open installed desktop file by ID',{'desktop_id':'string'})),
    'click': (desktop.click, tool('click','Click a verified logical screen point',{'x':'integer','y':'integer'})),
    'scroll': (desktop.scroll, tool('scroll','Scroll vertically',{'direction':'string','amount':'integer'})),
    'drag': (desktop.drag, tool('drag','Drag between verified logical points',{'x':'integer','y':'integer','end_x':'integer','end_y':'integer'})),
    'write_text': (desktop.write_text, tool('write_text','Type text in active window',{'text':'string'})),
    'shortcut': (desktop.shortcut, tool('shortcut','Send shortcut to active window',{'keys':'string'})),
}


def execute(name, arguments, action_mode, confirm, cancelled):
    if cancelled.is_set():
        return {'error':'Cancelled'}
    if name in READ_TOOLS:
        return READ_TOOLS[name][0](**arguments)
    if name not in ACTION_TOOLS or not action_mode:
        return {'error':'Action is unavailable in guidance mode'}
    if not confirm(name, arguments) or cancelled.is_set():
        return {'error':'User denied or cancelled action'}
    return ACTION_TOOLS[name][0](**arguments)


def respond(brain, messages, action_mode=False, confirm=lambda *_:False, cancelled=None):
    messages = list(messages)
    cancelled = cancelled or Event()
    tools = dict(READ_TOOLS)
    if action_mode:
        tools.update(ACTION_TOOLS)
    for _ in range(5):
        if cancelled.is_set():
            return
        reply = brain.step(messages, [item[1] for item in tools.values()], max_tokens=512)
        if not reply.tool_calls:
            if reply.content:
                yield reply.content
            return
        messages.append({'role':'assistant','content':reply.content or '', 'tool_calls':reply.tool_calls})
        for call in reply.tool_calls:
            if cancelled.is_set():
                return
            function = call['function']
            try:
                args = json.loads(function['arguments'])
                if not isinstance(args, dict):
                    raise ValueError('Invalid arguments')
                result = execute(function['name'],args,action_mode,confirm,cancelled)
            except (ValueError,TypeError,RuntimeError,OSError,subprocess.SubprocessError) as exc:
                result = {'error':str(exc)[:300]}
            messages.append({'role':'tool','tool_call_id':call['id'],'content':json.dumps(result,ensure_ascii=False)[:10000]})
        if cancelled.is_set():
            return
    yield 'Stopped at the tool step limit.'
