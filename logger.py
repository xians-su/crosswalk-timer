#!/usr/bin/env python3
"""Sampler for Taipei traffic camera 415 (承德路一段 × 南京西路, looking east along 南京西路).
About once a second it fetches the newest video part, decodes one frame and counts lit green / red / yellow
pixels in five small boxes (ROIS) that sit on signal lamps — see docs/camera-lamps.jpg:
  A = 南京西路 lamp at 25 巷 (中山站 3・4 號出口)   B = 南京西路 lamp at 赤峰街 (the one check.py measures)
  C, D, E = the near 南京西路 lamp cluster at 承德路
Usage:  logger.py MINUTES OUT.csv          every frame (10 a second) for MINUTES — what the scheduled check runs
        logger.py MINUTES OUT.csv coarse   one frame a second for MINUTES
        logger.py                          one frame a second until stopped, data/YYYYMMDD.csv plus small crops
CSV columns: unix time, HH:MM:SS, video segment, then green,red,yellow counts for A, B, C, D, E."""
import cv2, time, re, os, sys, urllib.request, datetime, numpy as np
B = 'https://jtmctrafficcctv3.gov.taipei/NVR/4309f60c-3f97-41ea-8598-84a0dd149f87'
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data')
TZ = datetime.timezone(datetime.timedelta(hours=8))
ROIS = {'A': (383, 148, 8, 10), 'B': (392, 150, 8, 8), 'C': (421, 152, 7, 8),
        'D': (422, 160, 6, 6), 'E': (430, 166, 6, 6)}
CROP = (300, 100, 180, 100)  # x,y,w,h

def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'})
    return urllib.request.urlopen(r, timeout=8).read()

def counts(im, roi):
    x, y, w, h = roi
    hsv = cv2.cvtColor(im[y:y+h, x:x+w], cv2.COLOR_BGR2HSV)
    H, S, V = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    lit = (S > 70) & (V > 140)
    g = int((lit & (H >= 55) & (H <= 100)).sum())
    r = int((lit & ((H <= 8) | (H >= 170))).sum())
    yl = int((lit & (H >= 12) & (H <= 35)).sum())
    return g, r, yl

WRAP = 2 ** 33 / 90000          # MPEG-TS timestamps (90 kHz, 33 bits) wrap every 26.5 hours

def pts_list(b):
    """Presentation times (s) of the video frames in an MPEG-TS segment, in display order: one PES packet per frame."""
    out = []
    for i in range(0, len(b) - 187, 188):
        p = b[i:i+188]
        if p[0] != 0x47 or not p[1] & 0x40 or not p[3] & 0x10: continue      # sync byte, start of a PES packet, has payload
        j = 4 + (1 + p[4] if p[3] & 0x20 else 0)
        if p[j:j+3] != b'\x00\x00\x01' or not 0xE0 <= p[j+3] <= 0xEF or not p[j+7] & 0x80: continue   # video stream with a PTS
        q = p[j+9:j+14]
        out.append((((q[0] >> 1) & 7) << 30 | q[1] << 22 | (q[2] >> 1) << 15 | q[3] << 7 | q[4] >> 1) / 90000)
    return sorted(out)

def frames(data, tmp):
    """Decoded 720x480 frames of one segment, each with its presentation time (s)."""
    open(tmp, 'wb').write(data); c = cv2.VideoCapture(tmp); ims = []
    while True:
        ok, im = c.read()
        if not ok: break
        ims.append(im)
    c.release(); ts = pts_list(data)
    if len(ts) != len(ims) and ts: ts = [ts[0] + k / 10 for k in range(len(ims))]   # should not happen; 10 frames a second
    return [(t, im) for t, im in zip(ts, ims) if im.shape[:2] == (480, 720)]

def segments(pl):
    """Segment numbers listed in the playlist (the camera server sends MPEG-TS parts of about 3 s since 2026-12-01)."""
    return [int(n) for n in re.findall(r'\nlive(\d+)\.ts', pl)]

def main(minutes=None, out=None):
    """Coarse: about one frame a second, stamped from the moment the newest segment was downloaded."""
    seen = None
    tmp = (out + '.ts') if out else os.path.join(D, 't.ts')
    t_end = time.time() + minutes * 60 if minutes else None
    if not out: os.makedirs(D, exist_ok=True)      # the data/ folder is not part of the repository
    while t_end is None or time.time() < t_end:
        t0 = time.time()
        try:
            seg = segments(get(B + '/live.m3u8').decode())[-1]
            if seg != seen:
                seen = seg
                fr = frames(get(B + f'/live{seg}.ts'), tmp); dl = time.time()
                if not fr: print(time.strftime('%F %T'), 'decode fail', flush=True)
                end = fr[-1][0] + 0.1 if fr else 0; last = None
                for pts, im in fr:
                    ts = dl - (end - pts)                         # newest frame = moment of download, as before the format change
                    if last is not None and ts - last < 0.95: continue
                    last = ts; now = datetime.datetime.fromtimestamp(ts, TZ)
                    row = [f'{ts:.2f}', now.strftime('%H:%M:%S'), str(seg)]
                    for k in ROIS:
                        row += map(str, counts(im, ROIS[k]))
                    with open(out or os.path.join(D, now.strftime('%Y%m%d') + '.csv'), 'a') as f:
                        f.write(','.join(row) + '\n')
                    if not out:
                        x, y, w, h = CROP
                        cd = os.path.join(D, 'crops', now.strftime('%Y%m%d/%H'))
                        os.makedirs(cd, exist_ok=True)
                        cv2.imwrite(os.path.join(cd, now.strftime('%M%S') + '.jpg'), im[y:y+h, x:x+w],
                                    [cv2.IMWRITE_JPEG_QUALITY, 85])
                        if now.minute % 10 == 0 and now.second < 2:
                            cv2.imwrite(os.path.join(D, 'crops', now.strftime('%Y%m%d/full_%H%M.jpg')), im)
        except Exception as e:
            print(time.strftime('%F %T'), 'err', repr(e)[:120], flush=True)
            time.sleep(2)
        time.sleep(max(0.05, 0.5 - (time.time() - t0)))

def fine(minutes, out):
    """Fine sampling for the scheduled check: every segment, all 10 frames a second, timed on the stream's own media clock.

    Why not simply stamp each frame with the time it was downloaded: download and decode times wander by a second or more.
    The stream carries a steady media clock (MPEG-TS PTS, 90 kHz), so each frame's position on that clock is exact.
    Media time is tied to wall time by the smallest value of (moment the request was sent - media time of the segment's end)
    seen so far: that is the segment we asked for the instant it appeared, so what is left is only the camera-to-server
    delay, a constant that check.py removes as BIAS. Using the moment the request was *sent* keeps the result the same
    whether the sampler runs next to the camera server or on another continent.
    Until 2026-12-01 the server sent 1-second fMP4 parts (init.mp4 + liveN.mp4, media time from tfdt); now ~3-second
    MPEG-TS parts (liveN.ts). Segments are complete when first served (checked 2026-12-22)."""
    import http.client
    host, path = B.split('/')[2], '/' + '/'.join(B.split('/')[3:]) + '/'
    conn = [None]
    def req(name):
        for _ in (1, 2):
            try:
                if conn[0] is None: conn[0] = http.client.HTTPSConnection(host, timeout=8)
                sent = time.time(); conn[0].request('GET', path + name, headers={'User-Agent': 'Mozilla/5.0', 'Connection': 'keep-alive'})
                r = conn[0].getresponse(); return r.status, r.read(), sent
            except Exception:
                try: conn[0].close()
                except Exception: pass
                conn[0] = None
        return 0, b'', time.time()
    def newest():
        st, pl, _ = req('live.m3u8'); nums = segments(pl.decode()) if st == 200 else []
        return nums[-1] if nums else None
    st, pl, _ = req('live.m3u8'); assert st == 200, f'camera playlist not reachable (HTTP {st})'
    n = newest(); assert n is not None, 'camera playlist lists no .ts segments (stream format changed again?)'
    t_end = time.time() + minutes * 60; tmp = out + '.ts'; f = open(out, 'w')
    off, held, misses, segs, nframes, first = None, [], 0, 0, 0, None
    def write(rows):
        for media, seg, cs in rows:
            ts = media + off; now = datetime.datetime.fromtimestamp(ts, TZ)
            f.write(','.join([f'{ts:.2f}', now.strftime('%H:%M:%S'), str(seg)] + [str(v) for v in cs]) + '\n')
    while time.time() < t_end:
        st, data, sent = req(f'live{n}.ts')
        if st != 200 or len(data) < 2000:
            misses += 1; time.sleep(0.1)
            if misses > 100:                              # fell out of the window, or the numbering restarted
                m = newest(); n = m if m is not None else n; misses = 0
            continue
        misses = 0; fr = frames(data, tmp)
        if not fr: n += 1; continue
        if first is None: first = fr[0][0]
        fr = [(t + WRAP if t < first - WRAP / 2 else t, im) for t, im in fr]      # a run that crosses the 26.5-hour wrap
        lag = sent - (fr[-1][0] + 0.1)
        rows = [(t, n, [v for r in ROIS.values() for v in counts(im, r)]) for t, im in fr]
        segs += 1; nframes += len(rows); n += 1
        if off is None:                                   # hold the first minute, then stamp it with the best offset seen
            held.append((lag, rows))
            if sum(len(rs) for _, rs in held) >= 600:
                off = min(l for l, _ in held)
                for _, rs in held: write(rs)
                held = []
        else:
            off = min(off, lag); write(rows)
        if segs % 10 == 0: f.flush()
    if off is None and held:
        off = min(l for l, _ in held)
        for _, rs in held: write(rs)
    f.close()
    try: os.remove(tmp)
    except OSError: pass
    print(f'{nframes} frames from {segs} segments')
    assert nframes > 0, 'no frames decoded from the camera stream'

if __name__ == '__main__':
    # logger.py MINUTES OUT.csv         -> fine sampling for MINUTES (what the scheduled check runs)
    # logger.py MINUTES OUT.csv coarse  -> one frame a second for MINUTES (light on the camera server; for multi-day logs)
    # logger.py                         -> one frame a second until stopped, daily CSV plus small crops under data/ (manual calibration)
    if len(sys.argv) > 3 and sys.argv[3] == 'coarse': main(float(sys.argv[1]), sys.argv[2])
    elif len(sys.argv) > 2: fine(float(sys.argv[1]), sys.argv[2])
    else: main()
