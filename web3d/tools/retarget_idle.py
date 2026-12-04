"""Retarget the baked "Breathing Idle" from the old Sketchfab rig to the MetaPerson (Mixamo-named) rig.

Method, per frame and per mapped bone:
  1. world rotation of the source bone away from its rest:      D = S(t) · S_rest⁻¹
  2. the target's rest, turned so each bone points where the source bone points at rest (the rigs rest in different
     poses): T' = A · T_rest, A = shortest arc from the target bone direction to the source bone direction
  3. target world rotation: D · T'; local = parent_world⁻¹ · world (unmapped bones keep their rest local)
The hips also carry the source's hip translation, scaled by the ratio of hip heights.
The two worlds can face different ways, so the source world is first turned (about Y) to face like the target.

usage: python3 retarget.py <designer.json> <metaperson.glb> <out idle.json>
"""
import base64
import json
import struct
import sys

import numpy as np


# ── quaternions (x, y, z, w) ──
def qmul(a, b):
    ax, ay, az, aw = a; bx, by, bz, bw = b
    return np.array([aw * bx + ax * bw + ay * bz - az * by, aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw, aw * bw - ax * bx - ay * by - az * bz])

def qinv(q): return np.array([-q[0], -q[1], -q[2], q[3]]) / np.dot(q, q)

def qrot(q, v): return qmul(qmul(q, np.array([*v, 0.0])), qinv(q))[:3]

def qarc(u, v):
    """shortest rotation taking unit vector u onto unit vector v"""
    u = u / np.linalg.norm(u); v = v / np.linalg.norm(v)
    d = np.dot(u, v)
    if d < -0.999999:
        axis = np.cross([1, 0, 0], u)
        if np.linalg.norm(axis) < 1e-6: axis = np.cross([0, 1, 0], u)
        axis /= np.linalg.norm(axis); return np.array([*axis, 0.0])
    c = np.cross(u, v); q = np.array([*c, 1 + d]); return q / np.linalg.norm(q)

def qaxis(axis, ang):
    axis = np.asarray(axis, float) / np.linalg.norm(axis); s = np.sin(ang / 2)
    return np.array([*(axis * s), np.cos(ang / 2)])


class Rig:
    """node hierarchy with rest TRS; world() evaluates rotations/positions for given local overrides"""
    def __init__(self, nodes):
        self.nodes = nodes
        self.name = {n.get('name', f'#{i}'): i for i, n in enumerate(nodes)}
        self.parent = {}
        for i, n in enumerate(nodes):
            for c in n.get('children', []): self.parent[c] = i
        self.order = []
        roots = [i for i in range(len(nodes)) if i not in self.parent]
        stack = list(reversed(roots))
        while stack:
            i = stack.pop(); self.order.append(i); stack.extend(reversed(nodes[i].get('children', [])))
        self.rq = [np.array(n.get('rotation', [0, 0, 0, 1]), float) for n in nodes]
        self.rt = [np.array(n.get('translation', [0, 0, 0]), float) for n in nodes]
        self.rs = [np.array(n.get('scale', [1, 1, 1]), float) for n in nodes]
        for i, n in enumerate(nodes):
            if 'matrix' in n: self.rt[i], self.rq[i], self.rs[i] = decompose(n['matrix'])

    def world(self, lq=None, lt=None):
        lq = lq or {}; lt = lt or {}
        wq, wp, ws = {}, {}, {}
        for i in self.order:
            q = lq.get(i, self.rq[i]); t = lt.get(i, self.rt[i]); s = self.rs[i]
            p = self.parent.get(i)
            if p is None: wq[i], wp[i], ws[i] = q, t, s
            else:
                wq[i] = qmul(wq[p], q); wp[i] = wp[p] + qrot(wq[p], ws[p] * t); ws[i] = ws[p] * s
        return wq, wp, ws


def decompose(m):
    """glTF column-major 4×4 (no shear) → translation, quaternion, scale"""
    M = np.array(m, float).reshape(4, 4).T
    t = M[:3, 3]; R = M[:3, :3]; s = np.linalg.norm(R, axis=0)
    if np.linalg.det(R) < 0: s[0] = -s[0]
    R = R / s
    w = np.sqrt(max(0.0, 1 + R[0, 0] + R[1, 1] + R[2, 2])) / 2
    x = np.sqrt(max(0.0, 1 + R[0, 0] - R[1, 1] - R[2, 2])) / 2
    y = np.sqrt(max(0.0, 1 - R[0, 0] + R[1, 1] - R[2, 2])) / 2
    z = np.sqrt(max(0.0, 1 - R[0, 0] - R[1, 1] + R[2, 2])) / 2
    x = np.copysign(x, R[2, 1] - R[1, 2]); y = np.copysign(y, R[0, 2] - R[2, 0]); z = np.copysign(z, R[1, 0] - R[0, 1])
    q = np.array([x, y, z, w]); return t, q / np.linalg.norm(q), s


def glb_json(path):
    b = open(path, 'rb').read(); jl = struct.unpack('<I', b[12:16])[0]; return json.loads(b[20:20 + jl])

def dec(s): return np.frombuffer(base64.b64decode(s), dtype='<f4')
def enc(a): return base64.b64encode(np.asarray(a, '<f4').tobytes()).decode()


P = 'rp_nathan_animated_003_walking_'
MAP = {  # source suffix → target name
    'hip_02': 'Hips', 'spine_01_03': 'Spine', 'spine_02_04': 'Spine1', 'spine_03_05': 'Spine2', 'neck_06': 'Neck', 'head_07': 'Head',
    'upperleg_l_074': 'LeftUpLeg', 'lowerleg_l_075': 'LeftLeg', 'foot_l_076': 'LeftFoot', 'ball_l_077': 'LeftToeBase',
    'upperleg_r_081': 'RightUpLeg', 'lowerleg_r_082': 'RightLeg', 'foot_r_083': 'RightFoot', 'ball_r_084': 'RightToeBase',
}
for side, S, n0 in (('l', 'Left', 23), ('r', 'Right', 48)):
    MAP.update({f'shoulder_{side}_{n0:03d}': f'{S}Shoulder', f'upperarm_{side}_{n0+1:03d}': f'{S}Arm',
                f'lowerarm_{side}_{n0+2:03d}': f'{S}ForeArm', f'hand_{side}_{n0+3:03d}': f'{S}Hand'})
    k = n0 + 4
    for fsrc, ftgt in (('thumb', 'Thumb'), ('index', 'Index'), ('middle', 'Middle'), ('ring', 'Ring'), ('pinky', 'Pinky')):
        for seg in (1, 2, 3):
            if fsrc == 'middle' and side == 'l' and seg == 1:   # the source rig names this one "_00", outside the count
                MAP[f'{fsrc}_0{seg}_{side}_00'] = f'{S}Hand{ftgt}{seg}'; continue
            MAP[f'{fsrc}_0{seg}_{side}_{k:03d}'] = f'{S}Hand{ftgt}{seg}'
            k += 1
        k += 1   # the *_end bone
# direction of each target bone: towards this child (target names); the source uses the mapped equivalents
CHILD = {'Hips': 'Spine', 'Spine': 'Spine1', 'Spine1': 'Spine2', 'Spine2': 'Neck', 'Neck': 'Head', 'Head': 'HeadTop_End'}
for S in ('Left', 'Right'):
    CHILD.update({f'{S}Shoulder': f'{S}Arm', f'{S}Arm': f'{S}ForeArm', f'{S}ForeArm': f'{S}Hand', f'{S}Hand': f'{S}HandMiddle1',
                  f'{S}UpLeg': f'{S}Leg', f'{S}Leg': f'{S}Foot', f'{S}Foot': f'{S}ToeBase', f'{S}ToeBase': f'{S}Toe_End'})
    for f in ('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'):
        for seg in (1, 2, 3): CHILD[f'{S}Hand{f}{seg}'] = f'{S}Hand{f}{seg + 1}'
SRC_END = {'HeadTop_End': 'head_end_08', 'LeftToe_End': 'foot_end_l_078', 'RightToe_End': 'foot_end_r_085'}   # source ends, by target child name
for side, S, ends in (('l', 'Left', (30, 34, 37, 41, 45)), ('r', 'Right', (55, 59, 63, 67, 71))):
    for f, e in zip(('Thumb', 'Index', 'Middle', 'Ring', 'Pinky'), ends):
        SRC_END[f'{S}Hand{f}4'] = f'{f.lower()}_end_{side}_{e:03d}'


def main(src_pack, tgt_glb, out):
    pack = json.load(open(src_pack)); idle = pack['idle']
    src = Rig(pack['gltf']['nodes']); tgt = Rig(glb_json(tgt_glb)['nodes'])
    inv_map = {v: k for k, v in MAP.items()}
    missing = [n for n in MAP.values() if n not in tgt.name] + [P + k for k in MAP if P + k not in src.name]
    if missing: raise SystemExit(f'bones not found: {missing}')

    F = idle['frames']
    tracks = {src.name[name]: {k: dec(v).reshape(F, -1) for k, v in tr.items()} for name, tr in idle['tracks'].items() if name in src.name}

    sq, sp, _ = src.world(); tq, tp, _ = tgt.world()
    S = lambda tname: src.name[P + inv_map[tname]] if tname in inv_map else src.name[P + SRC_END[tname]]
    T = lambda tname: tgt.name[tname]

    # turn the source world to face like the target: compare the hips→toes direction projected on the ground
    def fwd(wp, idx):
        v = (wp[idx('LeftToeBase')] + wp[idx('RightToeBase')]) / 2 - (wp[idx('LeftFoot')] + wp[idx('RightFoot')]) / 2
        v[1] = 0; return v / np.linalg.norm(v)
    up_s = sp[S('Head')] - sp[S('Hips')]; up_t = tp[T('Head')] - tp[T('Hips')]
    R_up = qarc(up_s, up_t)                              # in case the source world is not Y-up
    fs = qrot(R_up, fwd(sp, S)); fs[1] = 0; fs /= np.linalg.norm(fs)
    R0 = qmul(qarc(fs, fwd(tp, T)), R_up)
    hip_ratio = (tp[T('Hips')][1] - min(tp[T('LeftToe_End')][1], tp[T('LeftFoot')][1])) / \
                np.linalg.norm(qrot(R0, sp[S('Hips')] - (sp[S('LeftFoot')] + sp[S('RightFoot')]) / 2))
    print('source→target world turn (deg):', round(float(np.degrees(2 * np.arccos(min(1, abs(R0[3]))))), 1), ' hip scale:', round(float(hip_ratio), 4))

    # rest alignment per mapped target bone
    Tprime, Srest_inv = {}, {}
    for tname in MAP.values():
        si, ti = S(tname), T(tname)
        ds = qrot(R0, sp[S(CHILD[tname])] - sp[si]) if tname in CHILD else None
        dt = tp[T(CHILD[tname])] - tp[ti] if tname in CHILD else None
        A = qarc(dt, ds) if ds is not None else np.array([0, 0, 0, 1.0])
        Tprime[tname] = qmul(A, tq[ti])
        Srest_inv[tname] = qinv(qmul(R0, sq[si]))

    out_q = {n: np.zeros((F, 4)) for n in MAP.values()}
    out_p = np.zeros((F, 3))
    hips_rest_local = tgt.rt[T('Hips')]
    src_hip_rest = qrot(R0, sp[S('Hips')])
    for f in range(F):
        lq = {i: tr['q'][f] for i, tr in tracks.items() if 'q' in tr}
        lt = {i: tr['p'][f] for i, tr in tracks.items() if 'p' in tr}
        wq, wp, _ = src.world(lq, lt)
        gq = {}
        for i in tgt.order:   # parents before children
            name = tgt.nodes[i].get('name')
            p = tgt.parent.get(i)
            pq = gq[p] if p is not None else np.array([0, 0, 0, 1.0])
            if name in out_q:
                D = qmul(qmul(R0, wq[S(name)]), Srest_inv[name])
                g = qmul(D, Tprime[name]); g /= np.linalg.norm(g)
                loc = qmul(qinv(pq), g); loc /= np.linalg.norm(loc)
                if f and np.dot(loc, out_q[name][f - 1]) < 0: loc = -loc    # keep the track continuous for slerp
                out_q[name][f] = loc; gq[i] = g
            else:
                gq[i] = qmul(pq, tgt.rq[i])
        # hips translation: the source hip's motion, turned and scaled, in the hips' parent space (AvatarRoot, no rotation)
        out_p[f] = hips_rest_local + (qrot(R0, wp[S('Hips')]) - src_hip_rest) * hip_ratio

    res = {'fps': idle['fps'], 'frames': F, 'tracks': {n: {'q': enc(q.ravel())} for n, q in out_q.items()}}
    # the hips' motion as an offset from rest, so one file serves avatars whose rest hips sit at different heights
    res['tracks']['Hips']['dp'] = enc((out_p - hips_rest_local).ravel())
    json.dump(res, open(out, 'w'), separators=(',', ':'))
    print('wrote', out, len(res['tracks']), 'tracks;', 'hips travel (m):', np.round(out_p.max(0) - out_p.min(0), 4))


if __name__ == '__main__':
    main(*sys.argv[1:4])
