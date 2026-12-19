# Inspect the level file the mod wrote: settings keys, MoveCamera events, suspicious values.
import io
import json
import os
import re

P = r'C:\Users\miden\Documents\A Dance of Fire and Ice\Worlds\CI-X_三球\main.adofai'
out = []

raw = io.open(P, 'r', encoding='utf-8-sig').read()
out.append('file size = %d chars' % len(raw))

try:
    data = json.loads(raw)
    out.append('JSON parsed OK. top keys = %s' % list(data.keys()))
    st = data.get('settings') or {}
    out.append('settings keys = %s' % list(st.keys()))
    for k in ('song', 'songFilename', 'bpm', 'levelDesc', 'requiredMods', 'version'):
        if k in st:
            out.append('  settings[%s] = %r' % (k, st[k]))
    acts = data.get('actions') or []
    out.append('actions total = %d' % len(acts))
    cam = [a for a in acts if a.get('eventType') == 'MoveCamera']
    out.append('MoveCamera = %d' % len(cam))
    # key sets used by camera events
    keysets = {}
    for a in cam:
        keys = tuple(sorted(a.keys()))
        keysets[keys] = keysets.get(keys, 0) + 1
    for keys, n in sorted(keysets.items(), key=lambda kv: -kv[1]):
        out.append('  keys(%d): %s' % (n, list(keys)))
    # how position / relativeTo look
    posforms = {}
    relforms = {}
    for a in cam:
        pos = a.get('position', '<missing>')
        posforms[type(pos).__name__ + ':' + repr(pos)[:40]] = posforms.get(type(pos).__name__ + ':' + repr(pos)[:40], 0) + 1
        relforms[repr(a.get('relativeTo', '<missing>'))] = relforms.get(repr(a.get('relativeTo', '<missing>')), 0) + 1
    out.append('  position forms:')
    for k, n in sorted(posforms.items(), key=lambda kv: -kv[1])[:12]:
        out.append('    %-60s x%d' % (k, n))
    out.append('  relativeTo forms:')
    for k, n in sorted(relforms.items(), key=lambda kv: -kv[1])[:12]:
        out.append('    %-30s x%d' % (k, n))
    follow = [a for a in cam if str(a.get('relativeTo')) == 'Player']
    out.append('  follow-player events = %d' % len(follow))
    for a in follow[:6]:
        out.append('    floor=%s keys=%s' % (a.get('floor'), sorted(a.keys())))
        out.append('      %s' % json.dumps({k: v for k, v in a.items() if k != 'eventType'}, ensure_ascii=False)[:300])
    # floors histogram for inserted follow events
    fl = sorted(int(a['floor']) for a in follow if isinstance(a.get('floor'), (int, float)))
    out.append('  follow floors (first 40) = %s' % fl[:40])
except Exception as exc:
    out.append('JSON parse FAILED: %r' % (exc,))

# any string mentioning CI / Worlds
hits = re.findall(r'"(?:[^"\\]|\\.)*?(?:Worlds|\\\\CI|CI-X)(?:[^"\\]|\\.)*?"', raw)
uniq = []
for h in hits:
    if h not in uniq:
        uniq.append(h)
out.append('strings mentioning Worlds/CI = %d unique' % len(uniq))
for h in uniq[:15]:
    out.append('    %s' % h[:200])

io.open(r'C:\Users\miden\Documents\ChatGPT\冰与火devmod\.workbuddy\_inspect248.txt', 'w', encoding='utf-8').write('\n'.join(out))
print('done')
