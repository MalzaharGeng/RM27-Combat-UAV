"""Resolve frozen scene labels against the ARM package, never the WSL filesystem."""
import hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
INDEX=json.loads((ROOT/'mapping.json').read_text())
def resource(label):
    key=str(label)
    if key not in INDEX:
        raise ValueError('undeclared survey input: '+key)
    h=INDEX[key]
    if not re.fullmatch('[a-f0-9]{64}',h):
        raise ValueError('invalid survey digest')
    p=ROOT/'assets'/h
    if p.is_symlink() or not p.is_file():
        raise FileNotFoundError(p)
    return p

def digest(label):
    p=resource(label) if str(label) in INDEX else Path(label)
    hasher=hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024), b''):
            hasher.update(block)
    return hasher.hexdigest()

def verify_scene():
    seen=set()
    counts={}
    for file,key in [('route_design','survey_assets_sha256'),('return_geometry','source_hashes'),
                     ('continuous_turn_geometry','assets_sha256'),('continuous_viba2_geometry','assets_sha256')]:
        d=json.loads((ROOT/'snapshot'/(file+'.json')).read_text())
        if not d[key] or any(d.get('intersections',{}).values()):
            raise ValueError('invalid clearance: '+file)
        counts[file]=len(d[key])
        for label,h in d[key].items():
            if INDEX.get(label)!=h or (label not in seen and digest(resource(label))!=h):
                raise ValueError('survey input changed: '+label)
            seen.add(label)
    if seen!=set(INDEX):
        raise ValueError('survey inventory mismatch')
    return counts
