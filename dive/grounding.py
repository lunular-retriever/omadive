"""Local OCR and Deixis grounding, with strict coordinate validation."""
import csv
import io
import json
from dataclasses import dataclass
import subprocess

import httpx
from localdive.grounding.deixis import build_deixis_prompt
from localdive.providers.openai_compat import vision_message

from dive.desktop import Capture


@dataclass(frozen=True)
class Target:
    x: int
    y: int
    source: str


def ocr_target(shot, target):
    data = io.BytesIO()
    shot.image.save(data, format='PNG')
    result = subprocess.run(['tesseract','stdin','stdout','-l','eng','tsv'],input=data.getvalue(),
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True,timeout=12)
    rows = list(csv.DictReader(io.StringIO(result.stdout.decode()),delimiter='\t'))
    matches = []
    for row in rows:
        text = row['text'].strip()
        if text.casefold() == target.strip().casefold() and float(row['conf']) >= 80:
            x = int(row['left']) + int(row['width'])//2
            y = int(row['top']) + int(row['height'])//2
            matches.append(Target(*shot.to_desktop(x,y),'OCR'))
    return matches[0] if len(matches) == 1 else None


def parse_point(shot, result):
    if not isinstance(result, dict) or result.get('not_found') is True:
        return None
    if set(result) != {'x','y'}:
        return None
    x,y = result['x'], result['y']
    if type(x) is not int or type(y) is not int or not (0 <= x <= 1000 and 0 <= y <= 1000):
        return None
    width,height = shot.image.size
    return Target(*shot.to_desktop(min(width-1,round(x*width/1000)),
                                  min(height-1,round(y*height/1000))), 'Deixis')


def locate(shot: Capture, target: str, *, use_ocr=True):
    if not target.strip() or len(target) > 250:
        raise ValueError('Invalid target description')
    if use_ocr:
        found = ocr_target(shot,target)
        if found:
            return found
    with httpx.Client(timeout=60,trust_env=False) as client:
        response = client.post('http://127.0.0.1:18284/v1/chat/completions',json={
            'model':'deixis-0.8b', 'messages':[vision_message(build_deixis_prompt(target),shot.image,image_first=True)],
            'max_tokens':128,'temperature':0,'chat_template_kwargs':{'enable_thinking':False}})
        response.raise_for_status()
    content = response.json()['choices'][0]['message']['content']
    try:
        return parse_point(shot,json.loads(content))
    except (ValueError,TypeError):
        return None
