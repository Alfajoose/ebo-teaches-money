"""Build an Adobe Animate .fla for an Ebo Teaches Money episode.

usage: python3 -I build_episode_fla.py CAPTURE.json BG_DIR CAST_SRC_DIR OUT.fla WORK_DIR [SVG_DIR] [VOICE.mp3] [SFX.mp3]

VOICE.mp3, if given, is embedded: a "Voice" layer plays it (Sync: Stream) from frame 1; with
scenes, each scene gets its own clip of it, starting on that scene's frame 1.

BG_DIR is only used for captures made before backgrounds were captured as vectors; pass -
otherwise. SVG_DIR, if given, also receives every background as a standalone .svg file.

Layers on the main timeline (top → bottom):
  Captions     editable text in caption pills (one graphic symbol per caption chunk)
  Graphics     titles / lesson cards / numbers as editable vector symbols + text, keyed
  Props front  props drawn over the cast (things the characters hold)
  <cast>       one layer per character; each plays its own animated rig symbol
  Props        every other prop (vending machines, crates, cans, calendars …) as editable
               vector symbols in the hand-drawn style, one symbol per look, moved by keys
  Background   the set only, as editable vector symbols: a screen backdrop, the set in
               world space placed by the camera (camera moves are keyframes on it) and
               the vignette. Older captures: one symbol per set/framing. Older captures fall back to JPEG frames from BG_DIR,
               rendered with --props='{"layer":"set"}' so props aren't baked in

Each character's animated symbol ("<Name>/<Name> – <Episode>") is a copy of the user's own
rig with keyframes on every layer: rotation/position only, eye & mouth frame swaps.
"""
import sys, os, json, math, re, copy, shutil, zipfile, time, hashlib
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from xfl import NS as XNS

NSURI = 'http://ns.adobe.com/xfl/2008/'
ET.register_namespace('', NSURI)
ET.register_namespace('xsi', 'http://www.w3.org/2001/XMLSchema-instance')
N = lambda tag: f'{{{NSURI}}}{tag}'

CAST = {  # capture id -> (source folder, rig symbol, display name)
    'ebo': ('Ebo', 'Ebo', 'Ebo'),
    'mica': ('mica_drip', 'Obuor fast walk', 'Mica'),  # new master with views (Nov 2026)
    'obuor': ('obuor', 'Obuor', 'Obuor'),
    'ama': ('Ama', 'Ama', 'Ama'),  # new master (cast/masters/Ama.fla), rig = its frame-0 rest pose
    'christy': ('christy', 'Christy', 'Christy'),
    'pretty': ('Ama_pretty', 'Ama', 'Ama Pretty'),  # new master with views (Nov 2026)
    'etoo': ('Etoo', 'Ebo', 'Etoo'),  # new character with views (Nov 2026; the symbol is named Ebo in his file)
    'konka': ('Konka_rig', 'Obuor', 'Konka'),  # full rig with views (cast/masters/Konka_rig.fla, Nov 2026)
    'boss': ('obuor_boss', 'Obuor tricker', 'Boss'),  # Obuor in a suit (cast/masters/obuor_boss.fla)
}
RIG_DATA = {'konka': 'konka_rig.json'}  # cast id -> src/cast/data file, where they differ
POSE_LIBRARY: set = set()  # konka01's old pose library (folder 'konka', 'Symbol 2') is retired
LAYER_ORDER = ['konka', 'ebo', 'etoo', 'christy', 'pretty', 'mica', 'ama', 'boss', 'obuor']  # top → bottom
FONT_HEAVY = 'Arial-Black'
FONT_BOLD = 'Arial-BoldMT'

_id = [0x1000]
def new_id():
    _id[0] += 1
    return f'6b{int(time.time()) & 0xffffff:06x}-{_id[0]:08x}'

def fnum(v):
    s = f'{v:.4f}'.rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s

def matrix_el(parent, m):
    a, b, c, d, tx, ty = m
    me = ET.SubElement(ET.SubElement(parent, N('matrix')), N('Matrix'))
    for k, v, dflt in (('a', a, 1), ('b', b, 0), ('c', c, 0), ('d', d, 1), ('tx', tx, 0), ('ty', ty, 0)):
        if abs(v - dflt) > 1e-6:
            me.set(k, fnum(v))
    return me

def rkey(m):
    return tuple(round(v, 3) for v in m)

def linear_keys(states, tol=0.6, tol_s=0.003, breaks=()):
    """Per-frame placements (matrix tuples or None) → [(frame, state, tween)]: a key at each change, where a run
    of frames that moves in a straight line at a steady pace becomes one key tweened to the run's last frame."""
    def near(m, n):
        return all(abs(a - b) <= (tol_s if k < 4 else tol) for k, (a, b) in enumerate(zip(m, n)))
    def lerp(m, n, u):
        return tuple(a + (b - a) * u for a, b in zip(m, n))
    out, f, total = [], 0, len(states)
    while f < total:
        st = states[f]
        if st is None or f + 1 >= total or states[f + 1] is None or states[f + 1] == st or (f + 1) in breaks:
            out.append((f, st, False))
            g = f + 1
            while g < total and states[g] == st:
                g += 1
            f = g
            continue
        e = f + 1
        while e + 1 < total and (e + 1) not in breaks and states[e + 1] is not None and states[e + 1] != states[e] and all(
                near(states[k], lerp(st, states[e + 1], (k - f) / (e + 1 - f))) for k in range(f + 1, e + 1)):
            e += 1
        out.append((f, st, True))
        if (e + 1) in breaks or e + 1 >= total:
            # a shot ends here: close the tween on the shot's last frame, the next shot starts fresh
            out.append((e, states[e], False))
            f = e + 1
        else:
            f = e  # the move's last frame starts the next key
    # drop a repeated key (same state, no tween) the walk can leave behind
    clean = []
    for k in out:
        if clean and not clean[-1][2] and clean[-1][1] == k[1] and not k[2]:
            continue
        clean.append(k)
    return clean

def safe_name(s):
    s = s.split('/')[-1].replace('&#032', '').strip()
    return re.sub(r'\s+', ' ', s) or 'item'

# ───────────────────────── symbol import ─────────────────────────

class Library:
    def __init__(self, work):
        self.work = Path(work)
        (self.work / 'LIBRARY').mkdir(parents=True, exist_ok=True)
        (self.work / 'bin').mkdir(parents=True, exist_ok=True)
        self.symbols = []  # (href, itemID, icon)
        self.folders = []
        self.media = []  # DOMBitmapItem elements

    def folder(self, name):
        if name not in self.folders:
            self.folders.append(name)

    def write_symbol(self, root, name, icon='1'):
        # Advanced Layers on (as in the user's masters): Animate greys out the Camera and Layer Parenting without it
        for t in root.iter(N('DOMTimeline')):
            t.set('layerDepthEnabled', 'true')
        root.set('name', name)
        root.set('itemID', new_id())
        root.set('lastModified', str(int(time.time())))
        href = name + '.xml'
        p = self.work / 'LIBRARY' / href
        p.parent.mkdir(parents=True, exist_ok=True)
        ET.ElementTree(root).write(p, encoding='utf-8', xml_declaration=False)
        self.symbols.append((href, root.get('itemID'), icon))

def import_rig(lib, src_dir, rig_symbol, folder):
    """Copy a rig symbol and its dependencies into LIBRARY/<folder>/, renaming references."""
    src = Path(src_dir)
    doc = ET.parse(src / 'DOMDocument.xml').getroot()
    by_name = {}
    for inc in doc.findall(f'{N("symbols")}/{N("Include")}'):
        el = ET.parse(src / 'LIBRARY' / inc.get('href')).getroot()
        by_name[el.get('name')] = el
    needed, stack = [], [rig_symbol]
    while stack:
        n = stack.pop()
        if n in needed or n not in by_name:
            continue
        needed.append(n)
        for inst in by_name[n].iter(N('DOMSymbolInstance')):
            stack.append(inst.get('libraryItemName'))
    rename, used = {}, set()
    for n in needed:
        base = safe_name(n)
        cand, k = base, 2
        while cand.lower() in used:
            cand, k = f'{base} {k}', k + 1
        used.add(cand.lower())
        rename[n] = f'{folder}/{cand}'
    lib.folder(folder)
    copies = {}
    for n in needed:
        el = copy.deepcopy(by_name[n])
        for inst in el.iter(N('DOMSymbolInstance')):
            inst.set('libraryItemName', rename[inst.get('libraryItemName')])
        for attr in ('lastUniqueIdentifier',):
            el.attrib.pop(attr, None)
        copies[n] = el
    for n in needed:
        lib.write_symbol(copies[n], rename[n], '1' if copies[n].get('symbolType', 'graphic') == 'graphic' else '0')
    return rename, copies[rig_symbol]

def build_anim_symbol(lib, rig_el, rig_name, anim_name, recs, total, n_views=1):
    """recs: list over frames of None or {locals, frames}. Bakes keyframes per layer.
    The rig's own frames (its views: Ebo's ¾ / front / front hands-in / back) stay at the start of the symbol, as
    the user keeps them, and the animation follows from frame OFF (= rig length + 1); returns OFF."""
    el = copy.deepcopy(rig_el)
    tl = el.find(f'{N("timeline")}/{N("DOMTimeline")}')
    tl.set('name', anim_name.split('/')[-1])
    # the views are the rig symbol's first n_views keyframes (anything after them in a master, like Ama's test
    # animation, is left out)
    starts = sorted({int(fr.get('index')) for fr in tl.iter(N('DOMFrame'))})
    rig_len = starts[n_views] if len(starts) > n_views else max((int(fr.get('index')) + int(fr.get('duration', '1')) for fr in tl.iter(N('DOMFrame'))), default=1)
    OFF = rig_len + 1
    for layer in tl.findall(f'{N("layers")}/{N("DOMLayer")}'):
        lname = layer.get('name')
        frames_el = layer.find(N('frames'))
        # template: the first keyframe that holds the layer's instance(s) (a layer can be empty in
        # some views of a rig, like Ebo's in-front arm in his ¾ view)
        tmpl = next((fr for fr in frames_el.findall(N('DOMFrame')) if fr.find(f'{N("elements")}/{N("DOMSymbolInstance")}') is not None),
                    frames_el.find(N('DOMFrame')))
        n_inst = len(tmpl.findall(f'{N("elements")}/{N("DOMSymbolInstance")}'))
        keys = []  # (frame, state)
        last = None
        hold = None
        for f in range(total):
            r = recs[f]
            if r is None:
                st = hold
            elif lname in r.get('hidden', ()):
                st = 'hidden'
                hold = st
            else:
                st = []
                for k in range(n_inst):
                    nm = lname if k == 0 else f'{lname}__{k + 1}'
                    if nm in r['locals']:
                        st.append((rkey(r['locals'][nm]), r['frames'].get(nm, 0)))
                    else:
                        st.append(None)
                st = tuple(st)
                hold = st
            if st is None:
                continue
            if st != last:
                keys.append((f, st))
                last = st
        # keep the rig's view frames; the last one holds until the animation starts
        views = [fr for fr in frames_el.findall(N('DOMFrame')) if int(fr.get('index')) < rig_len]
        for v in views:
            for k in ('tweenType', 'motionTweenSnap', 'easeMethodName', 'acceleration'):
                v.attrib.pop(k, None)
        if views:
            lastv = views[-1]
            lastv.set('duration', str(OFF - int(lastv.get('index'))))
        for fr in list(frames_el):
            if fr not in views:
                frames_el.remove(fr)
        if not keys:
            continue
        if keys[0][0] != 0:
            keys[0] = (0, keys[0][1])
        for i, (f, st) in enumerate(keys):
            end = keys[i + 1][0] if i + 1 < len(keys) else total
            fr = copy.deepcopy(tmpl)
            fr.set('index', str(f + OFF))
            if end - f > 1:
                fr.set('duration', str(end - f))
            else:
                fr.attrib.pop('duration', None)
            fr.set('keyMode', '9728')
            if st == 'hidden':
                els = fr.find(N('elements'))
                for e in list(els):
                    els.remove(e)
                frames_el.append(fr)
                continue
            for k, inst in enumerate(fr.findall(f'{N("elements")}/{N("DOMSymbolInstance")}')):
                if st[k] is None:
                    continue
                m, ff = st[k]
                old = inst.find(N('matrix'))
                if old is not None:
                    inst.remove(old)
                inst.insert(0, _matrix_node(m))
                inst.set('firstFrame', str(ff))
                inst.set('loop', 'single frame')
            frames_el.append(fr)
    lib.write_symbol(el, anim_name, '1')
    return OFF

def build_poselib_symbol(lib, rig_el, anim_name, recs, total):
    """A pose-library character (Konka): his own symbol, re-keyed so each frame shows the pose the
    shot asks for (copied from his pose library frame), with the mouth / eye swaps from the capture
    (lip sync, blinks) and layers hidden where the capture hides them (pupils during a blink)."""
    el = copy.deepcopy(rig_el)
    tl = el.find(f'{N("timeline")}/{N("DOMTimeline")}')
    tl.set('name', anim_name.split('/')[-1])
    for layer in tl.findall(f'{N("layers")}/{N("DOMLayer")}'):
        lname = layer.get('name')
        frames_el = layer.find(N('frames'))
        src_frames = list(frames_el.findall(N('DOMFrame')))
        def src_at(p):
            for fr in src_frames:
                i = int(fr.get('index'))
                if i <= p < i + int(fr.get('duration', '1')):
                    return fr
            return src_frames[-1]
        keys, last, hold = [], None, None
        for f in range(total):
            r = recs[f]
            if r is None:
                st = hold
            else:
                st = (r.get('pose', 0), r['frames'].get(lname), lname in r.get('hidden', ()))
                hold = st
            if st is not None and st != last:
                keys.append((f, st))
                last = st
        for fr in src_frames:
            frames_el.remove(fr)
        if not keys:
            keys = [(0, (0, None, False))]
        for i, (f, (pose, swap, hidden)) in enumerate(keys):
            end = keys[i + 1][0] if i + 1 < len(keys) else total
            fr = copy.deepcopy(src_at(pose))
            for a in ('tweenType', 'motionTweenSnap', 'acceleration', 'name', 'labelType'):
                fr.attrib.pop(a, None)
            fr.set('index', str(f))
            fr.set('keyMode', '9728')
            if end - f > 1:
                fr.set('duration', str(end - f))
            else:
                fr.attrib.pop('duration', None)
            els = fr.find(N('elements'))
            if els is not None:
                if hidden:
                    for e in list(els):
                        els.remove(e)
                elif swap is not None:
                    inst = els.find(N('DOMSymbolInstance'))
                    if inst is not None:
                        inst.set('firstFrame', str(swap))
                        inst.set('loop', 'single frame')
            frames_el.append(fr)
    lib.write_symbol(el, anim_name, '1')
    return el

def _mp3_frames(data):
    """Count MPEG-1/2 Layer III frames (each is 1152 / 576 samples) and return (frames, samples, rate)."""
    rates = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}
    br1 = [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320]
    br2 = [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]
    i, n, samples, rate = 0, 0, 0, 44100
    while i + 4 <= len(data):
        if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
            ver = (data[i + 1] >> 3) & 3
            bi, si, pad = data[i + 2] >> 4, (data[i + 2] >> 2) & 3, (data[i + 2] >> 1) & 1
            if ver in rates and 0 < bi < 15 and si < 3:
                rate = rates[ver][si]
                if ver == 3:
                    size, per = 144000 * br1[bi] // rate + pad, 1152
                else:
                    size, per = 72000 * br2[bi] // rate + pad, 576
                n, samples, i = n + 1, samples + per, i + size
                continue
        i += 1
    return n, samples, rate

def embed_sound(work, src, start, length, name):
    """Put a clip of `src` (seconds start .. start+length) in the library as an Animate sound item:
    the mp3 in LIBRARY/, and in bin/ the .dat Animate keeps (the mp3 frames, a 0x01 byte, then an
    8-bit waveform preview at 1/8 of the sample rate, which draws the wave on the timeline)."""
    import subprocess, tempfile
    tmp = Path(tempfile.mkdtemp())
    mp3 = tmp / 'clip.mp3'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', f'{start:.3f}', '-t', f'{length:.3f}', '-i', src,
                    '-ac', '1', '-ar', '44100', '-c:a', 'libmp3lame', '-b:a', '128k', '-id3v2_version', '0', '-write_id3v1', '0', '-write_xing', '0', str(mp3)], check=True)
    pcm = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(mp3), '-ac', '1', '-ar', '5512', '-f', 'u8', '-'], check=True, capture_output=True).stdout
    data = mp3.read_bytes()
    frames, samples, rate = _mp3_frames(data)
    cached = samples // 8
    pcm = (pcm + b'\x80' * cached)[:cached]
    dat_name = f'M {new_id()[-6:]} {int(time.time())}.dat'
    (work / 'bin').mkdir(exist_ok=True)
    (work / 'bin' / dat_name).write_bytes(data + b'\x01' + pcm)
    href = name  # Library path (folder/file), as Animate writes it
    (work / 'LIBRARY' / href).parent.mkdir(parents=True, exist_ok=True)
    (work / 'LIBRARY' / href).write_bytes(data)
    return ET.Element(N('DOMSoundItem'), {
        'name': name, 'itemID': new_id(), 'sourceLastImported': str(int(time.time())), 'externalFileSize': str(len(data)),
        'href': href, 'soundDataHRef': dat_name, 'format': '44kHz 16bit Mono', 'sampleCount': str(samples),
        'exportFormat': '1', 'exportBits': '7', 'dataLength': str(len(data)), 'exportNative': 'true', 'cachedSampleCount': str(cached)})

def add_sound_layer(tl, sound_name, length, layer='Voice', color='#4FFF4F'):
    """A sound layer ("Voice", "SFX") on top of the timeline, streaming `sound_name` from frame 1."""
    layers = tl.find(N('layers'))
    L = ET.Element(N('DOMLayer'), {'name': layer, 'color': color, 'autoNamed': 'false'})
    fr = ET.SubElement(ET.SubElement(L, N('frames')), N('DOMFrame'), {'index': '0', 'duration': str(length), 'keyMode': '9728', 'soundName': sound_name, 'soundSync': 'stream'})
    env = ET.SubElement(fr, N('SoundEnvelope'))
    ET.SubElement(env, N('SoundEnvelopePoint'), {'level0': '32768', 'level1': '32768'})
    ET.SubElement(fr, N('elements'))
    layers.insert(0, L)

def slice_timeline(tl, a, b, name):
    """Frames [a, b) of a main timeline as their own scene timeline, starting at frame 0. A key
    that began before `a` is cut at `a`; its looping symbol instances (the characters) start that
    many frames later so they stay in sync."""
    out = ET.Element(N('DOMTimeline'), {'name': name})
    layers_out = ET.SubElement(out, N('layers'))
    for L in tl.findall(f'{N("layers")}/{N("DOMLayer")}'):
        L2 = ET.SubElement(layers_out, N('DOMLayer'), {k: v for k, v in L.attrib.items()})
        fe = ET.SubElement(L2, N('frames'))
        for fr in L.findall(f'{N("frames")}/{N("DOMFrame")}'):
            i, d = int(fr.get('index')), int(fr.get('duration', '1'))
            lo, hi = max(i, a), min(i + d, b)
            if lo >= hi:
                continue
            fr2 = copy.deepcopy(fr)
            fr2.set('index', str(lo - a))
            if hi - lo > 1:
                fr2.set('duration', str(hi - lo))
            else:
                fr2.attrib.pop('duration', None)
            if lo > i:
                for inst in fr2.iter(N('DOMSymbolInstance')):
                    if inst.get('loop') in ('loop', 'play once'):
                        inst.set('firstFrame', str(int(inst.get('firstFrame', '0')) + lo - i))
            fe.append(fr2)
        if not len(fe):
            ET.SubElement(fe, N('DOMFrame'), {'index': '0', 'duration': str(b - a), 'keyMode': '9728'}).append(ET.Element(N('elements')))
    return out

def _matrix_node(m):
    wrap = ET.Element(N('matrix'))
    me = ET.SubElement(wrap, N('Matrix'))
    for k, v, dflt in zip(('a', 'b', 'c', 'd', 'tx', 'ty'), m, (1, 0, 0, 1, 0, 0)):
        if abs(v - dflt) > 1e-6:
            me.set(k, fnum(v))
    return wrap

# ───────────────────────── SVG → XFL (graphics) ─────────────────────────

def parse_transform(s):
    m = [1, 0, 0, 1, 0, 0]
    if not s:
        return m
    for fn, args in re.findall(r'(\w+)\(([^)]*)\)', s):
        v = [float(x) for x in re.split(r'[\s,]+', args.strip()) if x]
        if fn == 'translate':
            t = [1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0]
        elif fn == 'scale':
            t = [v[0], 0, 0, v[1] if len(v) > 1 else v[0], 0, 0]
        elif fn == 'rotate':
            r = math.radians(v[0])
            c, sn = math.cos(r), math.sin(r)
            cx, cy = (v[1], v[2]) if len(v) > 2 else (0, 0)
            t = mmul([1, 0, 0, 1, cx, cy], mmul([c, sn, -sn, c, 0, 0], [1, 0, 0, 1, -cx, -cy]))
        elif fn == 'matrix':
            t = v
        else:
            continue
        m = mmul(m, t)
    return m

def mmul(m1, m2):
    a1, b1, c1, d1, x1, y1 = m1
    a2, b2, c2, d2, x2, y2 = m2
    return [a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2, a1 * x2 + c1 * y2 + x1, b1 * x2 + d1 * y2 + y1]

def tw(v):
    return str(int(round(v * 20)))

def edges_from_points(segs):
    """segs: list of ('M',x,y) / ('L',x,y) / ('Q',cx,cy,x,y). Returns XFL edges string."""
    out = []
    for s in segs:
        if s[0] == 'M':
            out.append(f'!{tw(s[1])} {tw(s[2])}')
        elif s[0] == 'L':
            out.append(f'|{tw(s[1])} {tw(s[2])}')
        else:
            out.append(f'[{tw(s[1])} {tw(s[2])} {tw(s[3])} {tw(s[4])}')
    return ''.join(out)

def rrect(x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2))
    x1, y1 = x + w, y + h
    if r == 0:
        return [('M', x, y), ('L', x1, y), ('L', x1, y1), ('L', x, y1), ('L', x, y)]
    return [('M', x + r, y), ('L', x1 - r, y), ('Q', x1, y, x1, y + r), ('L', x1, y1 - r), ('Q', x1, y1, x1 - r, y1),
            ('L', x + r, y1), ('Q', x, y1, x, y1 - r), ('L', x, y + r), ('Q', x, y, x + r, y)]

def circle(cx, cy, r):
    k = r / math.cos(math.pi / 8)
    pts = [('M', cx + r, cy)]
    for i in range(8):
        a0 = i * math.pi / 4
        a1 = (i + 1) * math.pi / 4
        am = (a0 + a1) / 2
        pts.append(('Q', cx + k * math.cos(am), cy + k * math.sin(am), cx + r * math.cos(a1), cy + r * math.sin(a1)))
    return pts

def arc_quads(p0, rx, ry, phi_deg, large, sweep, p1):
    """An SVG elliptical arc (endpoint form) as quadratic segments of at most 45 degrees."""
    if p0 == p1:
        return []
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0:
        return [('L', *p1)]
    phi = math.radians(phi_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx, dy = (p0[0] - p1[0]) / 2, (p0[1] - p1[1]) / 2
    x1, y1 = cp * dx + sp * dy, -sp * dx + cp * dy
    lam = x1 * x1 / (rx * rx) + y1 * y1 / (ry * ry)
    if lam > 1:
        rx, ry = rx * math.sqrt(lam), ry * math.sqrt(lam)
    num = rx * rx * ry * ry - rx * rx * y1 * y1 - ry * ry * x1 * x1
    den = rx * rx * y1 * y1 + ry * ry * x1 * x1
    co = math.sqrt(max(0.0, num / den)) * (-1 if large == sweep else 1)
    cx1, cy1 = co * rx * y1 / ry, -co * ry * x1 / rx
    cx = cp * cx1 - sp * cy1 + (p0[0] + p1[0]) / 2
    cy = sp * cx1 + cp * cy1 + (p0[1] + p1[1]) / 2
    ang = lambda ux, uy: math.atan2(uy, ux)
    t0 = ang((x1 - cx1) / rx, (y1 - cy1) / ry)
    dt = ang((-x1 - cx1) / rx, (-y1 - cy1) / ry) - t0
    if sweep and dt < 0:
        dt += 2 * math.pi
    elif not sweep and dt > 0:
        dt -= 2 * math.pi
    n = max(1, math.ceil(abs(dt) / (math.pi / 4)))
    h = dt / n
    pt = lambda t, k=1.0: (cx + k * (rx * math.cos(t) * cp - ry * math.sin(t) * sp), cy + k * (rx * math.cos(t) * sp + ry * math.sin(t) * cp))
    out = []
    for i in range(n):
        a, b = t0 + i * h, t0 + (i + 1) * h
        c = pt((a + b) / 2, 1 / math.cos(h / 2))
        out.append(('Q', *c, *(p1 if i == n - 1 else pt(b))))
    return out

def path_d(d):
    """M/L/H/V/Q/T/C/A/Z (absolute and relative) → segment list. Cubics become two quads; T reflects the last quad control;
    arcs become quads of at most 45 degrees each."""
    toks = re.findall(r'[MLHVQTCAZmlhvqtcaz]|-?(?:\d+\.?\d*|\.\d+)(?:e-?\d+)?', d)
    segs, i, cur, start, cmd, ctrl = [], 0, (0.0, 0.0), (0.0, 0.0), None, None
    nargs = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'Q': 4, 'T': 2, 'C': 6, 'A': 7}
    while i < len(toks):
        tk = toks[i]
        if tk.isalpha():
            cmd = tk
            i += 1
            if tk in 'Zz':
                segs.append(('L', *start))
                cur = start
            continue
        n = nargs[cmd.upper()]
        v = [float(x) for x in toks[i:i + n]]
        i += n
        rel = cmd.islower()
        ox, oy = cur if rel else (0.0, 0.0)
        C = cmd.upper()
        if C == 'H':
            v = [v[0] + ox, cur[1]]
            C, rel = 'L', False
        elif C == 'V':
            v = [cur[0], v[0] + oy]
            C, rel = 'L', False
        elif C == 'A':
            ctrl = None
            end = (v[5] + ox, v[6] + oy)
            segs += arc_quads(cur, v[0], v[1], v[2], int(v[3]), int(v[4]), end)
            cur = end
            continue
        pts = [(v[k] + ox, v[k + 1] + oy) for k in range(0, len(v), 2)]
        if C not in 'QT':
            ctrl = None
        if C == 'M':
            cur = start = pts[0]
            segs.append(('M', *cur))
            cmd = 'l' if rel else 'L'
        elif C == 'L':
            cur = pts[0]
            segs.append(('L', *cur))
        elif C == 'Q':
            segs.append(('Q', *pts[0], *pts[1]))
            ctrl, cur = pts[0], pts[1]
            continue
        elif C == 'T':
            c = (2 * cur[0] - ctrl[0], 2 * cur[1] - ctrl[1]) if ctrl else cur
            segs.append(('Q', *c, *pts[0]))
            ctrl, cur = c, pts[0]
            continue
        elif C == 'C':
            # split at t=0.5, then fit each half with one quad
            p0, p1, p2, p3 = cur, *pts
            mid = lambda u, w: ((u[0] + w[0]) / 2, (u[1] + w[1]) / 2)
            p01, p12, p23 = mid(p0, p1), mid(p1, p2), mid(p2, p3)
            pa, pb = mid(p01, p12), mid(p12, p23)
            pm = mid(pa, pb)
            for q0, q1, q2, q3 in ((p0, p01, pa, pm), (pm, pb, p23, p3)):
                segs.append(('Q', (3 * (q1[0] + q2[0]) - q0[0] - q3[0]) / 4, (3 * (q1[1] + q2[1]) - q0[1] - q3[1]) / 4, *q3))
            cur = p3
    return segs

def ellipse(cx, cy, rx, ry):
    return [(sg[0], *[cx + v * rx if k % 2 == 0 else cy + v * ry for k, v in enumerate(sg[1:])]) for sg in circle(0, 0, 1)]

# ── hand-drawn style for props: the same static waver as the video's hd-rough filter,
#    baked into the vector outlines (fixed seed, so it never changes between frames) ──

# the background and the still set pieces sit at 50% in Animate, so the animation reads over them (the user's call)
BG_ALPHA = 0.5
# a set's still pieces (src/components/SorryProps.tsx `Piece` names + furniture): the 'Set' layer, never animated
SET_PIECES = {'FarBuildings', 'ShopFront', 'BrickBuilding', 'LampPost', 'Hydrant', 'SettingSun', 'RestaurantWindow', 'PictureFrame',
              'PendantLamp', 'BlindsWindow', 'OfficeDoor', 'FilingCabinet', 'WallCabinets', 'KitchenCounter', 'Fridge', 'KitchenWindow',
              'LivingRoomPicture', 'StoreEntrance', 'DoorTrack', 'MenuBoard', 'CupShelf', 'RestaurantTable', 'OfficeDesk', 'KitchenTable',
              'BigCouch', 'CafeCounter', 'Chair', 'EboLegSneaker'}
ROUGH_PROPS = False  # the user asked for no wobbly lines (Nov 2026); True bakes the old hand-drawn waver into props
ROUGH_AMP = 2.25    # max sideways shift of a line (= half the filter's wobble of 4.5)
ROUGH_FREQ = 0.018  # waves per unit along a line (the filter's baseFrequency)
ROUGH_STEP = 22     # long straight lines are split this often so the waver shows

def _hash01(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 2147483647) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 0xFFFF

def _noise(x, y, seed):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = _hash01(ix, iy, seed), _hash01(ix + 1, iy, seed)
    c, d = _hash01(ix, iy + 1, seed), _hash01(ix + 1, iy + 1, seed)
    return (a + (b - a) * sx) + ((c + (d - c) * sx) - (a + (b - a) * sx)) * sy

def _wob(x, y):
    u, v = x * ROUGH_FREQ, y * ROUGH_FREQ
    return (x + (_noise(u, v, 11) - 0.5) * 2 * ROUGH_AMP, y + (_noise(u, v, 29) - 0.5) * 2 * ROUGH_AMP)

def roughen(segs):
    out, cur = [], (0.0, 0.0)
    for s in segs:
        if s[0] == 'M':
            cur = (s[1], s[2])
            out.append(('M', *_wob(*cur)))
        elif s[0] == 'L':
            (x0, y0), (x1, y1) = cur, (s[1], s[2])
            n = max(1, math.ceil(math.hypot(x1 - x0, y1 - y0) / ROUGH_STEP))
            for k in range(n):
                a, b = k / n, (k + 1) / n
                cx, cy = _wob(x0 + (x1 - x0) * (a + b) / 2, y0 + (y1 - y0) * (a + b) / 2)
                ex, ey = _wob(x0 + (x1 - x0) * b, y0 + (y1 - y0) * b)
                out.append(('Q', cx, cy, ex, ey) if n > 1 else ('L', ex, ey))
            cur = (x1, y1)
        else:
            out.append(('Q', *_wob(s[1], s[2]), *_wob(s[3], s[4])))
            cur = (s[3], s[4])
    return out

def signed_area(segs):
    pts = [(s[-2], s[-1]) for s in segs]
    return sum(pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1] for i in range(len(pts) - 1))

def color(v):
    if not v or v == 'none':
        return None
    v = v.strip()
    if v.startswith('#') and len(v) == 4:
        v = '#' + ''.join(ch * 2 for ch in v[1:])
    named = {'white': '#FFFFFF', 'black': '#000000'}
    return named.get(v, v).upper()

def shape_el(segs, m, fill, stroke, weight, closed=True, alpha=1.0):
    sh = ET.Element(N('DOMShape'), {'isDrawingObject': 'true'})
    sh.append(_matrix_node(m))
    attrs = {}
    if fill and closed:
        fills = ET.SubElement(sh, N('fills'))
        fs = ET.SubElement(fills, N('FillStyle'), {'index': '1'})
        if isinstance(fill, tuple):  # ('radial', matrix, [(ratio, color, alpha), ...])
            rg = ET.SubElement(fs, N('RadialGradient'))
            rg.append(_matrix_node(fill[1]))
            for ratio, col, a in fill[2]:
                ET.SubElement(rg, N('GradientEntry'), {'color': col, 'alpha': fnum(a * alpha), 'ratio': fnum(ratio)})
        else:
            sc = ET.SubElement(fs, N('SolidColor'), {'color': fill})
            if alpha < 1:
                sc.set('alpha', fnum(alpha))
        attrs['fillStyle1' if signed_area(segs) > 0 else 'fillStyle0'] = '1'
    if stroke and weight > 0:
        strokes = ET.SubElement(sh, N('strokes'))
        ss = ET.SubElement(strokes, N('StrokeStyle'), {'index': '1'})
        so = ET.SubElement(ss, N('SolidStroke'), {'scaleMode': 'normal', 'weight': fnum(weight), 'joints': 'round', 'caps': 'round'})
        sc = ET.SubElement(ET.SubElement(so, N('fill')), N('SolidColor'), {'color': stroke})
        if alpha < 1:
            sc.set('alpha', fnum(alpha))
        attrs['strokeStyle'] = '1'
    if not attrs:
        return None
    edges = ET.SubElement(sh, N('edges'))
    attrs['edges'] = edges_from_points(segs)
    ET.SubElement(edges, N('Edge'), attrs)
    return sh

def text_el(node, m, alpha=1.0):
    txt = ''.join(node.itertext())
    size = float(node.get('font-size', '40'))
    weight = int(node.get('font-weight', '400'))
    heavy = weight >= 900
    face = FONT_HEAVY if heavy else FONT_BOLD
    spacing = float(node.get('letter-spacing', '0') or 0)
    est = len(txt) * (size * (0.70 if heavy else 0.60) + spacing) + size * 0.4
    anchor = node.get('text-anchor', 'start')
    x, y = float(node.get('x', '0')), float(node.get('y', '0'))
    left = x - est / 2 if anchor == 'middle' else (x - est if anchor == 'end' else x)
    top = y - size * 0.98
    mm = mmul(mmul(m, parse_transform(node.get('transform'))), [1, 0, 0, 1, left, top])
    st = ET.Element(N('DOMStaticText'), {'width': fnum(est), 'height': fnum(size * 1.25), 'isSelectable': 'false', 'fontRenderingMode': 'standard'})
    st.append(_matrix_node(mm))
    runs = ET.SubElement(st, N('textRuns'))
    run = ET.SubElement(runs, N('DOMTextRun'))
    ET.SubElement(run, N('characters')).text = txt
    ta = ET.SubElement(ET.SubElement(run, N('textAttrs')), N('DOMTextAttrs'), {
        'alignment': {'middle': 'center', 'end': 'right'}.get(anchor, 'left'),
        'aliasText': 'false',
        'size': fnum(size),
        'bitmapSize': str(int(size * 20)),
        'face': face,
        'fillColor': color(node.get('fill')) or '#000000',
    })
    if spacing:
        ta.set('letterSpacing', fnum(spacing))
    if alpha < 1:
        ta.set('alpha', fnum(alpha))
    stroke = color(node.get('stroke'))
    sw = float(node.get('stroke-width', '0') or 0)
    if stroke and sw > 0:
        filters = ET.SubElement(st, N('filters'))
        ET.SubElement(filters, N('GlowFilter'), {'blurX': fnum(sw * 0.9), 'blurY': fnum(sw * 0.9), 'color': stroke, 'strength': '20', 'quality': '3'})
    return st

INHERITED = ('fill', 'stroke', 'stroke-width', 'font-size', 'font-weight', 'text-anchor', 'letter-spacing')

def svg_to_elements(svg, rough=False):
    """SVG markup → XFL shapes/text. Fill, stroke and font attributes inherit from groups as
    in SVG, and opacity multiplies down. rough=True bakes in the hand-drawn waver (props)."""
    root = ET.fromstring(svg.replace('&nbsp;', ' '))
    out = []
    grads = {}
    for g in root.iter():
        if g.tag.split('}')[-1] == 'radialGradient' and g.get('id'):
            stops = [(float(st.get('offset', '0').rstrip('%')) / (100 if '%' in st.get('offset', '') else 1),
                      color(st.get('stop-color', '#000000')), float(st.get('stop-opacity', '1'))) for st in g if st.tag.split('}')[-1] == 'stop']
            pct = lambda k, d: float(g.get(k, d).rstrip('%')) / 100
            grads[g.get('id')] = (pct('cx', '50%'), pct('cy', '50%'), pct('r', '50%'), stops)

    def fill_of(st, bbox):
        v = st.get('fill', '#000000')
        ref = re.match(r'url\(#([^)]+)\)', v or '')
        if not ref:
            return color(v)
        if ref.group(1) not in grads or bbox is None:
            return None
        # objectBoundingBox radial gradient → Animate gradient (its unit square is 1638.4 px wide)
        gx, gy, gr, stops = grads[ref.group(1)]
        x, y, w, h = bbox
        return ('radial', [gr * w / 819.2, 0, 0, gr * h / 819.2, x + gx * w, y + gy * h], stops)

    def add(segs, mm, st, closed=True, bbox=None):
        if rough:
            segs = roughen(segs)
        fill = fill_of(st, bbox) if closed else None
        el = shape_el(segs, mm, fill, color(st.get('stroke')), float(st.get('stroke-width', 1) or 0), closed, st['opacity'])
        if el is not None:
            out.append(el)

    def walk(node, m, st):
        tag = node.tag.split('}')[-1]
        st = dict(st)
        for k in INHERITED:
            if node.get(k) is not None:
                st[k] = node.get(k)
        st['opacity'] = st['opacity'] * float(node.get('opacity', 1))
        if st['opacity'] <= 0.004 or tag in ('defs', 'filter', 'style', 'clipPath', 'mask'):
            return
        mm = mmul(m, parse_transform(node.get('transform'))) if tag != 'text' else m
        f = lambda k, d=0: float(node.get(k, d) or 0)
        if tag in ('g', 'svg'):
            for ch in node:
                walk(ch, mm, st)
        elif tag == 'rect':
            add(rrect(f('x'), f('y'), f('width'), f('height'), f('rx') or f('ry')), mm, st, bbox=(f('x'), f('y'), f('width'), f('height')))
        elif tag == 'circle':
            add(circle(f('cx'), f('cy'), f('r')), mm, st)
        elif tag == 'ellipse':
            add(ellipse(f('cx'), f('cy'), f('rx'), f('ry')), mm, st)
        elif tag in ('polygon', 'polyline'):
            v = [float(x) for x in re.split(r'[\s,]+', node.get('points', '').strip()) if x]
            segs = [('M' if k == 0 else 'L', v[k], v[k + 1]) for k in range(0, len(v) - 1, 2)]
            if segs and tag == 'polygon':
                segs.append(('L', v[0], v[1]))
            add(segs, mm, st, closed=tag == 'polygon')
        elif tag == 'line':
            add([('M', f('x1'), f('y1')), ('L', f('x2'), f('y2'))], mm, st, closed=False)
        elif tag == 'path':
            add(path_d(node.get('d', '')), mm, st, closed=color(st.get('fill', '#000000')) is not None)
        elif tag == 'text':
            t = copy.copy(node)
            for k in INHERITED:
                if k in st and t.get(k) is None:
                    t.set(k, st[k])
            out.append(text_el(t, m, st['opacity']))

    walk(root, [1, 0, 0, 1, 0, 0], {'opacity': 1.0})
    return out

def graphic_symbol(lib, name, elements):
    root = ET.Element(N('DOMSymbolItem'), {'symbolType': 'graphic'})
    tl = ET.SubElement(ET.SubElement(root, N('timeline')), N('DOMTimeline'), {'name': name.split('/')[-1]})
    layer = ET.SubElement(ET.SubElement(tl, N('layers')), N('DOMLayer'), {'name': 'Layer_1', 'color': '#4FFF4F'})
    fr = ET.SubElement(ET.SubElement(layer, N('frames')), N('DOMFrame'), {'index': '0', 'keyMode': '9728'})
    els = ET.SubElement(fr, N('elements'))
    for e in elements:
        els.append(e)
    lib.write_symbol(root, name, '1')

# ───────────────────────── main ─────────────────────────

def main(capture_path, bg_dir, cast_src, out_fla, work, svg_dir=None, voice=None, sfx=None):
    cap = json.load(open(capture_path))
    total, W, H, fps = cap['duration'], cap['width'], cap['height'], cap['fps']
    frames = cap['frames']
    work = Path(work)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    lib = Library(work)

    # ── characters ──
    char_layers = {}
    for who in LAYER_ORDER:
        src_folder, rig_sym, disp = CAST[who]
        recs = [next((c for c in fr['chars'] if c['who'] == who), None) for fr in frames]
        if not any(recs):
            continue
        rename, rig_el = import_rig(lib, Path(cast_src) / src_folder, rig_sym, disp)
        anim_name = f"{disp}/{disp} – {cap.get('episode', 'Ep01')}"
        if who in POSE_LIBRARY:
            build_poselib_symbol(lib, rig_el, anim_name, recs, total)
            off = 0
        else:
            try:
                n_views = int(json.load(open(Path(__file__).resolve().parents[2] / 'src' / 'cast' / 'data' / RIG_DATA.get(who, f'{who}.json'))).get('views') or 1)
            except (OSError, ValueError):
                n_views = 1
            off = build_anim_symbol(lib, rig_el, rename[rig_sym], anim_name, recs, total, n_views)
        char_layers[who] = (disp, anim_name, recs, off)

    # ── graphics ──
    lib.folder('Graphics')
    gsyms = {}
    for fr in frames:
        for g in fr['graphics']:
            if g['key'] not in gsyms:
                name = f'Graphics/g{len(gsyms) + 1:02d} ' + re.sub(r'[^A-Za-z0-9 $+≈.-]', '', ' '.join(re.findall(r'>([^<]+)<', g['svg']))[:24]).strip()
                graphic_symbol(lib, name, svg_to_elements(g['svg']))
                gsyms[g['key']] = name

    # ── props (vector symbols, hand-drawn) ──
    lib.folder('Props')
    psyms, pcount = {}, {}
    for fr in frames:
        for pr in fr.get('props', []):
            if pr['key'] not in psyms:
                pcount[pr['name']] = pcount.get(pr['name'], 0) + 1
                psyms[pr['key']] = f"Props/{pr['name']} {pcount[pr['name']]:02d}"
                graphic_symbol(lib, psyms[pr['key']], svg_to_elements(pr['svg'], rough=ROUGH_PROPS))

    # ── captions ──
    lib.folder('Captions')
    csyms = {}
    for fr in frames:
        c = fr['caption']
        if c and c not in csyms:
            size = 54
            est = len(c) * size * 0.58 + 20
            # top of a vertical Short, bottom of a 16:9 long-form video (as in src/series/kit.tsx)
            top = H - 60 - 82 if W > H else 150
            pill = rrect(W / 2 - est / 2 - 26, top, est + 52, 82, 18)
            pill_el = shape_el(pill, [1, 0, 0, 1, 0, 0], '#0C0C0E', None, 0, alpha=0.92)
            tnode = ET.Element('text', {'x': str(W / 2), 'y': str(top + 59), 'text-anchor': 'middle', 'font-size': str(size), 'font-weight': '800', 'fill': '#FFFFFF'})
            tnode.text = c
            csyms[c] = f'Captions/c{len(csyms) + 1:02d} ' + re.sub(r'[^A-Za-z0-9 ]', '', c)[:20].strip()
            graphic_symbol(lib, csyms[c], [pill_el, text_el(tnode, [1, 0, 0, 1, 0, 0])])

    # ── background: vector symbols of each frame's set (or JPEG frames for old captures) ──
    lib.folder('Background')
    media_els = []
    bsyms, bstates = {}, []
    if all(fr.get('background', {}).get('world') for fr in frames):
        # camera-aware: backdrop + the set in world space (keyed by the camera matrix) + vignette
        if svg_dir:
            Path(svg_dir).mkdir(parents=True, exist_ok=True)
        part_syms = {}

        def part_symbol(kind, part, shot):
            if part['key'] not in part_syms:
                n = sum(1 for k in part_syms.values() if k.split('/')[-1].startswith(kind)) + 1
                name = f'Background/{kind} {n:02d}' + (f' shot {shot + 1:02d}' if kind == 'set' else '')
                graphic_symbol(lib, name, svg_to_elements(part['svg']))
                part_syms[part['key']] = name
                if svg_dir and kind == 'set':
                    # the whole set in world coordinates (not just what one camera framing shows)
                    world = part['svg'].replace('<svg xmlns="http://www.w3.org/2000/svg">', '<svg xmlns="http://www.w3.org/2000/svg" viewBox="-300 -150 2600 1500" width="2600" height="1500">', 1)
                    (Path(svg_dir) / f'set{n:02d}_shot{shot + 1:02d}.svg').write_text(world)
            return part_syms[part['key']]

        for fr in frames:
            bgr = fr['background']
            back = part_symbol('backdrop', bgr['back'], fr['shot'])
            world = part_symbol('set', bgr['world'], fr['shot'])
            front = part_symbol('vignette', bgr['front'], fr['shot'])
            bstates.append((back, world, rkey(bgr['cam']), front))
        bsyms = {'camera': True}
        bg_count = sum(1 for k in part_syms.values() if '/set ' in k)
    elif all(fr.get('background') for fr in frames):
        if svg_dir:
            Path(svg_dir).mkdir(parents=True, exist_ok=True)
        for fr in frames:
            bgr = fr['background']
            if bgr['key'] not in bsyms:
                n = len(bsyms) + 1
                bsyms[bgr['key']] = f'Background/bg{n:02d} shot {fr["shot"] + 1:02d}'
                graphic_symbol(lib, bsyms[bgr['key']], svg_to_elements(bgr['svg']))
                if svg_dir:
                    (Path(svg_dir) / f'bg{n:02d}_shot{fr["shot"] + 1:02d}.svg').write_text(bgr['svg'])
            bstates.append(bgr['key'])
        bg_count = len(bsyms)
    else:
        from PIL import Image, ImageChops
        bg_files = sorted(Path(bg_dir).glob('*.jpeg'))
        bg_keys, ref = [], None
        for f, p in enumerate(bg_files):
            small = Image.open(p).convert('L').resize((270, 480))
            changed = ref is None or ImageChops.difference(small, ref).point(lambda v: 255 if v > 28 else 0).histogram()[255] > 120
            if changed:
                bg_keys.append((f, p))
                ref = small
        for i, (f, p) in enumerate(bg_keys):
            name = f'Background/bg{i + 1:04d}.jpg'
            dst = work / 'LIBRARY' / name
            dst.parent.mkdir(parents=True, exist_ok=True)
            im = Image.open(p).convert('RGB')
            im.save(dst, 'JPEG', quality=74, optimize=True, progressive=False)
            data = dst.read_bytes()
            w, h = im.size
            dat = f'M {i + 1} {int(time.time())}.dat'
            (work / 'bin' / dat).write_bytes(data + (0).to_bytes(4, 'little') + (w * 20).to_bytes(4, 'little') + (0).to_bytes(4, 'little') + (h * 20).to_bytes(4, 'little'))
            media_els.append(ET.Element(N('DOMBitmapItem'), {
                'name': name, 'itemID': new_id(), 'sourceLastImported': str(int(time.time())), 'externalFileSize': str(len(data)),
                'allowSmoothing': 'true', 'quality': '80', 'href': name, 'bitmapDataHRef': dat,
                'frameRight': str(w * 20), 'frameBottom': str(h * 20), 'isJPEG': 'true'}))
        bg_count = len(bg_keys)

    # ── main timeline ──
    tl = ET.Element(N('DOMTimeline'), {'name': 'Scene 1'})
    layers = ET.SubElement(tl, N('layers'))

    def add_layer(name, keys, color='#4F80FF'):
        """keys: list of (frame, [element, ...]) — frames held until the next key."""
        L = ET.SubElement(layers, N('DOMLayer'), {'name': name, 'color': color, 'autoNamed': 'false'})
        fe = ET.SubElement(L, N('frames'))
        if not keys or keys[0][0] != 0:
            keys = [(0, [])] + keys
        for i, key in enumerate(keys):
            f, els = key[0], key[1]
            tween = len(key) > 2 and key[2]
            end = keys[i + 1][0] if i + 1 < len(keys) else total
            fr = ET.SubElement(fe, N('DOMFrame'), {'index': str(f), 'keyMode': '22017' if tween else '9728'})
            if tween:
                # a classic tween to the next key: one move = one key, not a key per frame
                fr.set('tweenType', 'motion')
                fr.set('motionTweenSnap', 'true')
            if end - f > 1:
                fr.set('duration', str(end - f))
            ee = ET.SubElement(fr, N('elements'))
            for e in els:
                ee.append(e)
        return L

    def inst(name, m, first=None, loop='single frame', alpha=1.0):
        e = ET.Element(N('DOMSymbolInstance'), {'libraryItemName': name, 'symbolType': 'graphic', 'loop': loop})
        if first is not None:
            e.set('firstFrame', str(first))
        e.append(_matrix_node(m))
        if alpha < 1:
            ET.SubElement(ET.SubElement(e, N('color')), N('Color'), {'alphaMultiplier': fnum(alpha)})
        return e

    def keyed(states, make):
        keys, last = [], object()
        for f, st in enumerate(states):
            if st != last:
                keys.append((f, make(f, st)))
                last = st
        return keys

    # captions
    add_layer('Captions', keyed([fr['caption'] for fr in frames], lambda f, c: [inst(csyms[c], [1, 0, 0, 1, 0, 0])] if c else []), '#FFFF4F')
    # graphics
    gstates = [tuple((g['key'], rkey(g['matrix'])) for g in fr['graphics']) for fr in frames]
    add_layer('Graphics', keyed(gstates, lambda f, st: [inst(gsyms[k], list(m)) for k, m in st]), '#FF4FFF')
    # props held / drawn in front of the cast
    def prop_states(front, kind=None):
        # kind: 'set' = the still pieces of a set (buildings, furniture…), 'moving' = everything else, None = both
        def keep(p):
            if p['front'] != front:
                return False
            if kind is None:
                return True
            return (p['name'] in SET_PIECES) == (kind == 'set')
        return [tuple((p['key'], rkey(p['matrix'])) for p in fr.get('props', []) if keep(p)) for fr in frames]
    if any(prop_states(True)):
        add_layer('Props front', keyed(prop_states(True), lambda f, st: [inst(psyms[k], list(m)) for k, m in st]), '#FF9933')
    # characters
    for who in LAYER_ORDER:
        if who not in char_layers:
            continue
        disp, anim, recs, off = char_layers[who]
        states = [rkey(r['outer']) if r else None for r in recs]
        keys = []
        shot_starts = {sc['start'] for sc in (cap.get('scenes') or [])}
        # no tweens (the user's call): a key on every frame the placement changes, the symbol playing on unbroken
        last_st = object()
        frame_keys = []
        for f, st in enumerate(states):
            if st != last_st or f in shot_starts:
                frame_keys.append((f, st, False))
                last_st = st
        for f, st, tween in frame_keys:
            # a key where the character enters/leaves or a move starts; a steady move between two keys is a tween,
            # so the character's symbol plays on unbroken instead of restarting on every frame
            # the symbol's first frames are the rig's views; the animation starts at `off` and plays once
            keys.append((f, [inst(anim, list(st), first=f + off, loop='play once' if off else 'loop')] if st else [], tween))
        add_layer(disp, keys, '#4FFFFF')
    # props behind the cast: the moving ones, then the still set pieces on their own layer (never animated, 50%)
    if any(prop_states(False, 'moving')):
        add_layer('Props', keyed(prop_states(False, 'moving'), lambda f, st: [inst(psyms[k], list(m)) for k, m in st]), '#FF9933')
    if any(prop_states(False, 'set')):
        add_layer('Set', keyed(prop_states(False, 'set'), lambda f, st: [inst(psyms[k], list(m), alpha=BG_ALPHA) for k, m in st]), '#CC9966')
    # background (set only)
    if bsyms.get('camera'):
        plain = all(fr['background'].get('plain') for fr in frames)
        add_layer('Background', keyed(bstates, lambda f, st: [inst(st[1], list(st[2]), alpha=BG_ALPHA)] if plain else [inst(st[0], [1, 0, 0, 1, 0, 0]), inst(st[1], list(st[2])), inst(st[3], [1, 0, 0, 1, 0, 0])]), '#9933CC')
    elif bsyms:
        add_layer('Background', keyed(bstates, lambda f, k: [inst(bsyms[k], [1, 0, 0, 1, 0, 0])]), '#9933CC')
    else:
        bkeys = [(f, [ET.Element(N('DOMBitmapInstance'), {'libraryItemName': f'Background/bg{i + 1:04d}.jpg'})]) for i, (f, _) in enumerate(bg_keys)]
        add_layer('Background', bkeys, '#9933CC')

    # ── DOMDocument ──
    tmpl_doc = ET.parse(Path(cast_src) / 'Ebo' / 'DOMDocument.xml').getroot()
    doc = ET.Element(N('DOMDocument'))
    for k in ('xflVersion', 'creatorInfo', 'platform', 'versionInfo', 'majorVersion', 'buildNumber'):
        if tmpl_doc.get(k):
            doc.set(k, tmpl_doc.get(k))
    doc.set('width', str(W))
    doc.set('height', str(H))
    doc.set('frameRate', str(fps))
    doc.set('backgroundColor', '#FFFFFF')  # white stage, as in the user's masters (the Frame Picker draws its thumbnails on it)
    doc.set('currentTimeline', '1')
    doc.set('filetypeGUID', tmpl_doc.get('filetypeGUID', ''))
    doc.set('fileGUID', hashlib.md5(out_fla.encode()).hexdigest().upper())
    fol = ET.SubElement(doc, N('folders'))
    for name in lib.folders:
        ET.SubElement(fol, N('DOMFolderItem'), {'name': name, 'itemID': new_id()})
    med = ET.SubElement(doc, N('media'))
    for m in media_els:
        med.append(m)
    syms = ET.SubElement(doc, N('symbols'))  # filled below, once the per-scene symbols exist
    tls = ET.SubElement(doc, N('timelines'))
    scenes = cap.get('scenes')
    parts = []  # (timeline, first frame, end frame)
    scene_syms = []  # per scene: {whole-episode character symbol: that scene's symbol}
    if scenes:
        # one Animate scene per section of the episode (Window > Scene); each starts at frame 1
        bounds = [sc['start'] for sc in scenes] + [total]
        for k, sc in enumerate(scenes):
            # a name that already starts with its number ("01 Hook", one scene per shot) is used as is
            nm = sc['name'] if re.match(r'\d', sc['name']) else f"{k + 1} {sc['name']}"
            parts.append((slice_timeline(tl, bounds[k], bounds[k + 1], nm), bounds[k], bounds[k + 1]))
        print(f'scenes: {len(scenes)} ({", ".join(sc["name"] for sc in scenes)})')
        # each scene gets its own character symbols holding only that scene's animation (the user: entering a
        # character in one scene must not show the whole episode), so a scene is self-contained
        anim_names = {anim for (_, anim, _, _) in char_layers.values()}
        anim_off = {anim: off for (_, anim, _, off) in char_layers.values()}
        loaded = {}
        for k, (t, a, b) in enumerate(parts):
            made = {}
            scene_syms.append(made)
            for inst in t.iter(N('DOMSymbolInstance')):
                src_name = inst.get('libraryItemName')
                if src_name not in anim_names:
                    continue
                if src_name not in made:
                    if src_name not in loaded:
                        loaded[src_name] = ET.parse(work / 'LIBRARY' / (src_name + '.xml')).getroot()
                    src_root = loaded[src_name]
                    src_tl = src_root.find(f"{N('timeline')}/{N('DOMTimeline')}")
                    new_name = f"{src_name} – {t.get('name')}"
                    root = ET.Element(N('DOMSymbolItem'), {kk: vv for kk, vv in src_root.attrib.items() if kk not in ('name', 'itemID', 'lastModified')})
                    off = anim_off[src_name]
                    sl = slice_timeline(src_tl, a + off, b + off, new_name.split('/')[-1])
                    if off:
                        # put the rig's view frames back in front of this scene's animation
                        src_layers = src_tl.findall(f"{N('layers')}/{N('DOMLayer')}")
                        for L_src, L_new in zip(src_layers, sl.findall(f"{N('layers')}/{N('DOMLayer')}")):
                            fe = L_new.find(N('frames'))
                            for fr in fe.findall(N('DOMFrame')):
                                fr.set('index', str(int(fr.get('index')) + off))
                            views = [copy.deepcopy(fr) for fr in L_src.find(N('frames')).findall(N('DOMFrame')) if int(fr.get('index')) < off]
                            for k, fr in enumerate(views):
                                fe.insert(k, fr)
                    ET.SubElement(root, N('timeline')).append(sl)
                    lib.write_symbol(root, new_name, '1')
                    made[src_name] = new_name
                inst.set('libraryItemName', made[src_name])
                inst.set('firstFrame', str(max(0, int(inst.get('firstFrame', '0')) - a)))
        # the whole-episode character symbols are no longer used by any scene: drop them from the library
        drop = {n + '.xml' for n in anim_names}
        lib.symbols = [sym for sym in lib.symbols if sym[0] not in drop]
        for n in anim_names:
            (work / 'LIBRARY' / (n + '.xml')).unlink(missing_ok=True)
    else:
        parts.append((tl, 0, total))
    for href, iid, icon in lib.symbols:
        ET.SubElement(syms, N('Include'), {'href': href, 'itemIcon': icon, 'loadImmediate': 'false', 'itemID': iid})
    # each scene keeps only the layers it uses: a character (or captions / graphics / props) layer that's empty for the
    # whole scene is left out, so a shot lists only who's in it
    for t, _, _ in parts:
        lay = t.find(N('layers'))
        for L in list(lay.findall(N('DOMLayer'))):
            if not any(len(fr.find(N('elements')) if fr.find(N('elements')) is not None else []) for fr in L.iter(N('DOMFrame'))):
                lay.remove(L)
    if voice:
        ET.SubElement(fol, N('DOMFolderItem'), {'name': 'Voice', 'itemID': new_id()})
        # who says what (words.json next to the voice) and which character each voice belongs to (voice_cast.json)
        vdir = Path(voice).parent
        words = json.load(open(vdir / 'words.json')) if (vdir / 'words.json').exists() else []
        vcast = json.load(open(vdir / 'voice_cast.json')) if (vdir / 'voice_cast.json').exists() else {}
        speakers = sorted({w.get('who') for w in words if w.get('who')})
        tracks = {}
        import tempfile
        vtmp = Path(tempfile.mkdtemp())  # speaker tracks live outside the .fla's folder
        if scenes and words and vcast:
            import subprocess
            for spk in speakers:
                spans = []
                for w in words:
                    if w.get('who') != spk:
                        continue
                    a0, b0 = max(0.0, w['s'] - 0.06), w['e'] + 0.12
                    if spans and a0 <= spans[-1][1] + 0.25:
                        spans[-1][1] = max(spans[-1][1], b0)
                    else:
                        spans.append([a0, b0])
                expr = '+'.join(f'between(t,{x:.3f},{y:.3f})' for x, y in spans) or '0'
                out = vtmp / f'voice_{spk}.wav'
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', voice, '-af', f"volume='if({expr},1,0)':eval=frame", '-ac', '1', '-ar', '44100', str(out)], check=True)
                tracks[spk] = (str(out), spans)
        who_of_anim = {anim: who for who, (_, anim, _, _) in char_layers.items()}
        for k, (t, a, b) in enumerate(parts):
            label = t.get('name') if scenes else 'voice'
            t0, t1 = a / fps, b / fps
            # speakers with a line in this scene, and whether their character is on screen here
            inside, outside = [], []
            for spk, (_, spans) in tracks.items():
                if not any(x < t1 and y > t0 for x, y in spans):
                    continue
                anim_src = next((src for src, new in (scene_syms[k].items() if k < len(scene_syms) else []) if who_of_anim.get(src) == vcast.get(spk)), None)
                (inside if anim_src else outside).append((spk, anim_src))
            for spk, anim_src in inside:
                # Animate doesn't reliably play a stream sound inside a graphic symbol (it cuts out wherever the
                # instance is re-keyed, e.g. while the character moves), so each speaker's lines go on their own
                # "Voice – <name>" layer in the scene, placed just above that character's layer
                disp = char_layers[vcast[spk]][0]
                name = f"Voice/{label} - {disp}.mp3"
                med.append(embed_sound(work, tracks[spk][0], t0, t1 - t0, name))
                add_sound_layer(t, name, b - a, f'Voice – {disp}')
                lay = t.find(N('layers'))
                Ls = lay.findall(N('DOMLayer'))
                vL = Ls[0]
                target = next((L for L in Ls if L.get('name') == disp), None)
                if target is not None:
                    lay.remove(vL)
                    lay.insert(list(lay).index(target), vL)
            if outside or not tracks:
                # lines whose speaker isn't in the shot (voice-over), or no speaker info: on the scene's Voice layer
                if tracks:
                    import subprocess
                    mix = vtmp / f'voice_out_{k}.wav'
                    ins = [x for spk, _ in outside for x in ('-i', tracks[spk][0])]
                    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', *ins, '-filter_complex', f'amix=inputs={len(outside)}:normalize=0', str(mix)] if len(outside) > 1 else ['ffmpeg', '-nostdin', '-v', 'error', '-y', *ins, str(mix)], check=True)
                    src = str(mix)
                else:
                    src = voice
                name = f"Voice/{label}.mp3"
                med.append(embed_sound(work, src, t0, t1 - t0, name))
                add_sound_layer(t, name, b - a)
        print(f'voice: {voice} embedded (Sync: Stream){" — each line inside its speaker" if tracks else ""}')
    if sfx:
        # the sound-effects track, cut per scene like the voice, on its own layer
        ET.SubElement(fol, N('DOMFolderItem'), {'name': 'SFX', 'itemID': new_id()})
        for k, (t, a, b) in enumerate(parts):
            name = f"SFX/{k + 1:02d} {t.get('name').split(' ', 1)[-1] if scenes else 'sfx'}.mp3"
            med.append(embed_sound(work, sfx, a / fps, (b - a) / fps, name))
            add_sound_layer(t, name, b - a, 'SFX', '#FF9933')
        print(f'sfx: {sfx} embedded ({len(parts)} clip{"s" if len(parts) > 1 else ""}, Sync: Stream)')
    for t, _, _ in parts:
        t.set('layerDepthEnabled', 'true')  # Advanced Layers: Camera and Layer Parenting available in every scene
        tls.append(t)
    ET.ElementTree(doc).write(work / 'DOMDocument.xml', encoding='utf-8', xml_declaration=False)

    src0 = Path(cast_src) / 'Ebo'
    for f in ('PublishSettings.xml', 'MobileSettings.xml', 'mimetype'):
        if (src0 / f).exists():
            shutil.copy(src0 / f, work / f)
    (work / 'META-INF').mkdir(exist_ok=True)
    (work / 'META-INF' / 'metadata.xml').write_bytes(b'')
    stem = Path(out_fla).stem
    (work / f'{stem}.xfl').write_text('PROXY-CS5')

    with zipfile.ZipFile(out_fla, 'w') as z:
        z.write(work / 'mimetype', 'mimetype', compress_type=zipfile.ZIP_STORED)
        for p in sorted(work.rglob('*')):
            rel = p.relative_to(work).as_posix()
            if rel == 'mimetype':
                continue
            if p.is_dir():
                z.writestr(rel + '/', b'')
            else:
                z.write(p, rel, compress_type=zipfile.ZIP_STORED if p.suffix.lower() in ('.dat', '.jpg', '.jpeg') else zipfile.ZIP_DEFLATED)

    print(f'characters: {", ".join(v[0] for v in char_layers.values())}')
    print(f'graphics: {len(gsyms)}  props: {len(psyms)}  captions: {len(csyms)}  backgrounds: {bg_count}{" (vector)" if bsyms else " (JPEG)"}')
    print(f'wrote {out_fla} ({os.path.getsize(out_fla) / 1e6:.1f} MB)')

if __name__ == '__main__':
    main(*[a if a != '-' else None for a in sys.argv[1:9]])
