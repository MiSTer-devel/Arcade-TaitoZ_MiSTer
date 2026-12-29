#!/usr/bin/env python3
"""video_view.py [--port 8765] [--size 1280x720] [--ideal video_tune_ideal.png] [--device 0] [--file CAPTURE.png]

Shows the board's video from the capture card in a browser, for setting up the scaler: the picture as it
is captured, the exact values of the pixels under the pointer, and a comparison with the picture that
the video_tune page of testroms should give (util/video_tune_ideal.py makes it).

Run it where the capture card is, and open http://localhost:PORT there or through a forwarded port.
util/video_view.sh does all of it from the Mac. The card is only open while a browser asks for pictures,
so other programs can use it when the page is closed or paused. With --file a saved capture is shown in
place of the card.

The size of the capture is 1280x720 or 1920x1080, from --size or from the page. Set it to what the scaler
sends: the card scales the picture itself when they differ, and then nothing is sharp. The board's picture
can have any scale from 2 to 7 capture pixels for a pixel, and can be cut off at the sides.

Everything that takes a picture of the board for this project goes through this server, so that only one
program has the card. For scripts:

  /image.png    the frame of the capture, lossless. mode=live (default), ideal or diff
  /board.png    the 320 x 240 pixels of the board: from the middle of each, the mean of 2 x 2 capture pixels
                when a pixel is 4 or more wide, or else one
  /record.npz   frames=N frames in a row as a numpy file: frames (N, h, w, 3) RGB and times (seconds).
                At most 120, or 1200 with board=1
  /record.mp4   seconds=S of video, for looking at: at most 10, or 60 with board=1 for the board's pixels,
                which are made scale=K times larger (default 3)
  /stats.json   the fit of the pixel grid on the test page and the measurements
  /status.json  frame number, size, and the grid and levels that are remembered, without any analysis
  /probe.json   the pixels around x, y of the capture
  /size         w, h: the size to capture at
  /             the page

Parameters of image.png, board.png and the recordings:
  fresh=1   only frames that the card gives after the request came, less the skip=N first ones (default 2).
            Use it after changing what the board shows
  mean=N    the mean of N frames in a row (not for recordings)
  full=1    colours stretched so that the board's black is 0 and its white 255

The grid of board.png and the levels of full=1 are those of the video_tune test page, remembered in
video_view_levels.json from the last time it was seen with analysis on (the page, or stats.json). After a
change of the scaler's settings show the test page once and ask for stats.json. The answers have the
headers X-Grid (sx, ox, sy, oy) and X-Frame-Times; the recordings have X-Frames and X-Lost-Frames (frames
of the card that are missing in it, from the card's own times). The frames of a
recording are kept in memory until it ends, 6 MB each for the whole frame at 1080p.

On a Mac the picture comes from AVFoundation. It is converted from what the card sends, so the values of the
pixels are not exact there as they are on Linux.

Needs opencv and numpy."""
import sys, time, json, threading, argparse, os, io, tempfile
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
import numpy as np
import cv2

SIZES = ((1280, 720), (1920, 1080))
IDLE = 4.0          # seconds without a request after which the card is closed


MAC = sys.platform == "darwin"

def mac_permission(device):
    """macOS only asks for the camera from the main thread, and OpenCV does not wait for the answer"""
    for i in range(30):
        cam = cv2.VideoCapture(device, cv2.CAP_AVFOUNDATION); ok = cam.isOpened(); cam.release()
        if ok: return
        if i == 0: print("Waiting for the camera. Click Allow if macOS asks, or see System Settings > Privacy & Security > Camera", flush=True)
        time.sleep(2)
    sys.exit("could not open camera %d" % device)


class Camera:
    """Reads frames while somebody wants them. A frame is RGB, top row first."""
    def __init__(self, device, size):
        self.device = device; self.size = size
        self.lock = threading.Condition()
        self.raw = None; self.frame = None; self.number = 0; self.error = "no frame yet"
        self.wanted = 0; self.fps = 0; self.reopen = False
        self.wake = threading.Event()       # set by a request: without one the thread sleeps and costs nothing
        self.job = None; self.job_lock = threading.Lock()   # one request at a time gets frames in a row
        threading.Thread(target=self.run, daemon=True).start()

    def set_size(self, size):
        with self.lock:
            if size != self.size: self.size = size; self.reopen = True; self.raw = self.frame = None

    def run(self):
        cam = None; times = []; w = h = 0; taken = 0
        while True:
            if cam is not None and (self.reopen or time.time() - self.wanted > IDLE):
                cam.release(); cam = None
                with self.lock: self.error = "the card is closed"; self.raw = self.frame = None
            if time.time() - self.wanted > IDLE: self.wake.clear(); self.wake.wait(); continue
            if cam is None:
                self.reopen = False
                cam = cv2.VideoCapture(self.device, cv2.CAP_AVFOUNDATION if MAC else cv2.CAP_V4L2)
                if not MAC: cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"BGR3"))
                cam.set(cv2.CAP_PROP_FRAME_WIDTH, self.size[0]); cam.set(cv2.CAP_PROP_FRAME_HEIGHT, self.size[1])
                cam.set(cv2.CAP_PROP_FPS, 60)
                if not MAC: cam.set(cv2.CAP_PROP_CONVERT_RGB, 0)
                w, h = int(cam.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cam.get(cv2.CAP_PROP_FRAME_HEIGHT))
            # every frame is taken from the card, or they queue up, but only 20 a second are copied out of it
            ok = cam.grab(); now = time.time(); data = None
            if ok:
                times = [t for t in times if now - t < 1] + [now]
                job = self.job
                if job is not None and job["skip"] > 0: job["skip"] -= 1; job = None
                if job is None and self.raw is not None and now - taken < 0.05: continue
                ok, data = cam.retrieve(); taken = now
                if MAC and ok:      # comes top row first, and the size can change after the first frames
                    h, w = data.shape[:2]; data = data[::-1]
            if not ok or data is None or data.size != w * h * 3:
                cam.release(); cam = None
                with self.lock:
                    self.error = "no frame from the capture card (is another program using it?)"; self.raw = self.frame = None
                    self.lock.notify_all()
                if self.job is not None: self.job["error"] = self.error; self.job["done"].set(); self.job = None
                time.sleep(1); continue
            if job is not None:
                # a view and no copy, to keep up with the card: a sink that keeps the frame has to copy it.
                # The time is the card's own, so that a frame that was lost shows as a gap
                stamp = cam.get(cv2.CAP_PROP_POS_MSEC) / 1000.0
                try: job["sink"](data.reshape(h, w, 3)[::-1, :, ::-1], stamp if stamp > 0 else now)
                except Exception as e: job["error"] = "%s: %s" % (type(e).__name__, e); job["left"] = 1
                job["left"] -= 1
                if job["left"] <= 0: self.job = None; job["done"].set()
            with self.lock:
                if self.reopen: continue
                self.raw = (data, w, h); self.frame = None; self.number += 1; self.error = None; self.fps = len(times)
                self.lock.notify_all()

    def get(self, timeout=3.0):
        """the last frame and its number, or (None, reason)"""
        self.wanted = time.time(); self.wake.set()
        end = time.time() + timeout
        with self.lock:
            while self.raw is None and time.time() < end: self.lock.wait(0.2)
            if self.raw is None: return None, self.error or "no frame"
            if self.frame is None:      # only the frames that are asked for are turned around
                data, w, h = self.raw
                self.frame = np.ascontiguousarray(data.reshape(h, w, 3)[::-1, :, ::-1])   # rows come bottom first, as BGR
            return self.frame, self.number

    def collect(self, count, skip, sink):
        """gives sink(frame, time) the next count frames of the card, all of them, after leaving out skip.
        The frame is only good during the call. Returns None, or what went wrong"""
        with self.job_lock:
            job = {"left": count, "skip": skip, "sink": sink, "done": threading.Event(), "error": None}
            limit = (count + skip) / 20.0 + 6
            self.wanted = time.time() + limit; self.job = job; self.wake.set()
            if not job["done"].wait(limit): self.job = None; job["error"] = job["error"] or "the card gave no frames"
            self.wanted = time.time()
            return job["error"]


class Still:
    """A saved capture in place of the card"""
    fps = 0
    def __init__(self, path):
        img = cv2.imread(path)
        if img is None: sys.exit("no picture at %s" % path)
        self.frame = np.ascontiguousarray(img[..., ::-1]); self.size = (img.shape[1], img.shape[0])
    def set_size(self, size): pass
    def get(self, timeout=0): return self.frame, 1
    def collect(self, count, skip, sink):
        for i in range(count): sink(self.frame, time.time())


class Analysis:
    """Finds the pixels of the board in a frame, and compares them with the ideal picture."""
    def __init__(self, ideal):
        self.ideal = ideal                                         # 240 x 320 x 3
        self.key = (ideal[..., 0].astype(int) << 16) | (ideal[..., 1].astype(int) << 8) | ideal[..., 2]
        self.keys = np.unique(self.key)
        solid = np.zeros(self.key.shape, bool)
        solid[:, 1:-1] = (self.key[:, 1:-1] == self.key[:, :-2]) & (self.key[:, 1:-1] == self.key[:, 2:])
        self.solid = solid
        # for each colour: the pixels to learn it from, and all of its pixels, as indices
        flat = self.key.ravel(); self.learn = []
        for k in self.keys:
            sel = np.nonzero((flat == k) & solid.ravel())[0]
            every = np.nonzero(flat == k)[0]
            self.learn.append((int(k), sel if len(sel) >= 4 else every, every))
        self.lum = ideal[..., 1].astype(float)
        self.fit = None             # sx, ox, sy, oy, how well it matches
        self.W = self.H = 0         # the size of the frames
        # black and white of the board in the capture, as R, G, B: learned from the test page and kept
        self.levels_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "video_view_levels.json")
        self.levels = None; self.levels_saved = 0
        self.steady = (None, 0)     # the last grid and since when it is the same
        self.grids = {}             # "1920x1080": [sx, ox, sy, oy], the grid when the test page was last seen
        try:
            saved = json.load(open(self.levels_path)); self.grids = saved.pop("grids", {})
            if "white" in saved: self.levels = saved
        except (OSError, ValueError): pass
        self.last_wide = 0
        self.lock = threading.Lock()
        self.cache = (None, None)   # frame number, result
        self.cache_time = 0; self.fit_time = 0

    # --- the grid
    # The parts of the test page that the grid is found with. They are around the middle of the screen and
    # not in it, where the menu of a scaler is drawn: (first line, last line) of the rows that give the
    # grid along the line, and (first column, last column) of the columns that give it down the screen.
    ROW_BANDS = ((16, 32), (164, 176), (184, 208))
    COL_BANDS = ((16, 40), (248, 292))

    @staticmethod
    def search(pairs, scales, offsets, taps=3):
        """the scale and offset for which the profiles, read at the pixels of their ideals, are most like
        them. pairs: (profile of the capture, ideal values, the places of these values in board pixels).
        Pixels that are outside of the capture do not count; with under 60% inside there is no answer."""
        best = (-2, float(scales[0]), float(offsets[0]))
        for s in scales:
            total = 0
            for profile, ideal, idx in pairs:
                n = len(profile); positions = np.arange(n) + 0.5
                xs = offsets[:, None] + idx[None, :] * s
                w = ((xs - s / 2 >= 0) & (xs + s / 2 <= n)).astype(np.float32)
                count = w.sum(axis=1)
                if taps == 3:
                    # the mean over the pixel and not only its middle, or the offset is free by a capture pixel
                    v = (np.interp(xs - 0.4 * s, positions, profile) + np.interp(xs, positions, profile) +
                         np.interp(xs + 0.4 * s, positions, profile)) / 3
                else: v = np.interp(xs, positions, profile)
                safe = np.maximum(count, 1)[:, None]
                dv = (v - (v * w).sum(axis=1, keepdims=True) / safe) * w
                di = (ideal[None, :] - (ideal[None, :] * w).sum(axis=1, keepdims=True) / safe) * w
                c = (dv * di).sum(axis=1) / (np.sqrt((dv ** 2).sum(axis=1) * (di ** 2).sum(axis=1)) + 1e-9)
                total = total + np.where(count >= 0.6 * len(idx), c, -1)
            total = total / len(pairs)
            i = int(total.argmax())
            if total[i] > best[0]: best = (float(total[i]), float(s), float(offsets[i]))
        return best

    def fit_once(self, lum, start, wide=False):
        """a better grid from one that is near: within a tenth of a pixel in 320, or a few pixels if wide"""
        sx, ox, sy, oy = start
        H, W = lum.shape
        def rows(a, b):
            y0, y1 = int(oy + a * sy), int(oy + b * sy)
            return lum[y0:y1].mean(axis=0) if 0 <= y0 < y1 <= H else None
        def cols(a, b):
            x0, x1 = int(ox + a * sx), int(ox + b * sx)
            return lum[:, x0:x1].mean(axis=1) if 0 <= x0 < x1 <= W else None
        def ranges(s, o):
            if wide: return np.arange(s - 0.045, s + 0.0451, 0.003), np.arange(o - 12, o + 12.01, 0.5)
            return np.arange(s - 0.004, s + 0.0041, 0.0005), np.arange(o - 1.5, o + 1.51, 0.05)
        # down the screen, without the last line, which the capture chain of the bench does not have
        pairs = [(cols(a, b), self.lum[:239, a:b].mean(axis=1), np.arange(239) + 0.5) for a, b in self.COL_BANDS]
        pairs = [p for p in pairs if p[0] is not None]
        if not pairs: return (sx, ox, sy, oy, -1.0)
        cy, sy, oy = self.search(pairs, *ranges(sy, oy))
        pairs = [(rows(a, b), self.lum[a:b].mean(axis=0), np.arange(320) + 0.5) for a, b in self.ROW_BANDS]
        pairs = [p for p in pairs if p[0] is not None]
        if not pairs: return (sx, ox, sy, oy, -1.0)
        cx, sx, ox = self.search(pairs, *ranges(sx, ox))
        return (sx, ox, sy, oy, min(cx, cy))

    def fit_wide(self, lum):
        """the grid without knowing anything: from the whole picture, blurred, for all scales from 2 to 7"""
        H, W = lum.shape
        def blur(v, n): return np.convolve(np.pad(v, n, mode="edge"), np.ones(n) / n, mode="same")[n:-n]
        scales = np.arange(2.0, 7.001, 0.03)
        def coarse(profile, ideal, size):
            pair = (blur(profile, 12), blur(ideal, 4)[::2], np.arange(0, len(ideal), 2) + 0.5)
            return self.search([pair], scales, np.arange(-0.45 * size, 0.6 * size, 2.0), taps=1)
        cx, sx, ox = coarse(lum.mean(axis=0), self.lum.mean(axis=0), W)
        cy, sy, oy = coarse(lum.mean(axis=1), self.lum.mean(axis=1), H)
        # down the screen again, from the sides only: the menu of a scaler in the middle spoils the whole width
        parts = [(int(ox + a * sx), int(ox + b * sx), a, b) for a, b in self.COL_BANDS]
        parts = [p for p in parts if 0 <= p[0] < p[1] <= W]
        if parts:
            profile = np.mean([lum[:, x0:x1].mean(axis=1) for x0, x1, a, b in parts], axis=0)
            ideal = np.mean([self.lum[:, a:b].mean(axis=1) for x0, x1, a, b in parts], axis=0)
            side = coarse(profile, ideal, H)
            if side[0] > cy: cy, sy, oy = side
        return (sx, ox, sy, oy, min(cx, cy))

    def find_grid(self, frame):
        if frame.shape[:2] != (self.H, self.W): self.H, self.W = frame.shape[:2]; self.fit = None
        if self.fit is not None and self.fit[4] >= 0.6 and time.time() - self.fit_time < 0.5: return self.fit
        self.fit_time = time.time()
        lum = frame[..., 1].astype(np.float32)      # green alone is enough to find the grid, and faster
        if self.fit is not None:
            fit = self.fit_once(lum, self.fit[:4])
            if fit[4] >= 0.6: self.fit = fit; return fit
            # lost: the grid of before stays, and the whole range is only searched now and then, it is slow
            if time.time() - self.last_wide < 4.0:
                self.fit = self.fit[:4] + (fit[4],); return self.fit
        fit = self.fit_once(lum, self.fit_wide(lum)[:4], wide=True)
        for step in range(2): fit = self.fit_once(lum, fit[:4])
        self.last_wide = time.time()
        if fit[4] >= 0.6 or self.fit is None: self.fit = fit
        else: self.fit = self.fit[:4] + (fit[4],)
        return self.fit

    def sample_points(self):
        sx, ox, sy, oy = self.fit[:4]; W, H = self.W, self.H
        xs = np.clip(np.floor(ox + (np.arange(320) + 0.5) * sx).astype(int), 0, W - 1)
        ys = np.clip(np.floor(oy + (np.arange(240) + 0.5) * sy + 1e-6).astype(int), 0, H - 1)
        return xs, ys

    # --- all of it for one frame
    def run(self, frame, number):
        with self.lock:
            # not for every frame of the card: a result is good for a quarter of a second
            if self.cache[1] is not None and (self.cache[0] == number or time.time() - self.cache_time < 0.25):
                return self.cache[1]
            sx, ox, sy, oy, match = self.find_grid(frame); W, H = self.W, self.H
            xs, ys = self.sample_points()
            s = frame[ys][:, xs].astype(np.float32)            # one capture pixel in the middle of each
            inside = ((oy + (np.arange(240) + 1) * sy <= H)[:, None] & (ox + (np.arange(320) + 1) * sx <= W)[None, :] &
                      (oy + np.arange(240) * sy >= -0.5)[:, None] & (ox + np.arange(320) * sx >= -0.5)[None, :])
            # what each colour of the ideal picture looks like in this capture: where it is 3 wide or more
            flat = s.reshape(-1, 3); expected = np.zeros_like(flat); table = {}
            for k, sel, every in self.learn:
                value = np.median(flat[sel], axis=0)
                expected[every] = value; table[k] = value
            expected = expected.reshape(s.shape)
            err = np.abs(s - expected).max(axis=2)
            if match >= 0.9 and 0 in table and 0xf8f8f8 in table:
                levels = {"black": [round(float(v), 1) for v in table[0]], "white": [round(float(v), 1) for v in table[0xf8f8f8]]}
                if min(w - b for w, b in zip(levels["white"], levels["black"])) > 40:
                    size = "%dx%d" % (W, H); grid = [round(sx, 4), round(ox, 2), round(sy, 4), round(oy, 2)]
                    # a grid is only remembered when it stood still for 2 seconds: while the scaler locks
                    # on to the board after a reset the picture moves
                    def same(a, b): return a is not None and max(abs(x - y) for x, y in zip(a, b)) <= 0.2 and abs(a[0] - b[0]) <= 0.002
                    if not same(self.steady[0], grid): self.steady = (grid, time.time())
                    old = self.grids.get(size); moved = False
                    self.levels = levels
                    if time.time() - self.steady[1] >= 2.0:
                        moved = not same(old, grid); self.grids[size] = grid
                    if moved or (size in self.grids and time.time() - self.levels_saved > 60):
                        self.levels_saved = time.time()
                        try: json.dump(dict(levels, grids=self.grids), open(self.levels_path, "w"))
                        except OSError: pass
            result = {"sampled": s, "expected": expected, "err": err, "inside": inside, "fit": self.fit,
                      "stats": self.stats(frame, s, expected, err, inside, table)}
            self.cache = (number, result); self.cache_time = time.time()
            return result

    def stats(self, frame, s, expected, err, inside, table):
        sx, ox, sy, oy, match = self.fit; W, H = self.W, self.H
        lum = s.mean(axis=2)
        def level(rgb): return table.get((rgb[0] << 16) | (rgb[1] << 8) | rgb[2], np.zeros(3))
        def block(x0, y0, channel=None):
            """on and off levels of a 64 x 24 block of the patterns"""
            part = s[y0:y0 + 24, x0:x0 + 64]; ideal = self.ideal[y0:y0 + 24, x0:x0 + 64].astype(int)
            v = part.mean(axis=2) if channel is None else part[..., channel]
            on = (ideal.max(axis=2) > 80) if channel is None else (ideal[..., channel] > 80)
            e = err[y0:y0 + 24, x0:x0 + 64]
            return {"on": round(float(v[on].mean()), 1), "on_min": round(float(v[on].min()), 1),
                    "off": round(float(v[~on].mean()), 1), "off_max": round(float(v[~on].max()), 1),
                    "bad": int((e > 32).sum()), "error": round(float(e.mean()), 1)}
        white = float(level((248, 248, 248)).mean()); back = float(level((64, 64, 64)).mean())
        out = {
            "match": round(match, 3), "sx": round(sx, 4), "ox": round(ox, 2), "sy": round(sy, 4), "oy": round(oy, 2),
            "width": round(320 * sx, 1), "height": round(240 * sy, 1),
            "cw": W, "ch": H, "whole_x": int(round(sx)), "whole_y": int(round(sy)),
            # how far the last pixel is from where a whole scale would put it
            "drift_x": round(320 * (sx - round(sx)), 2), "drift_y": round(240 * (sy - round(sy)), 2),
            "white": round(white, 1), "background": round(back, 1),
            "patterns": {
                "1 px upright, white": block(16, 120), "1 px level, white": block(88, 120),
                "checkerboard": block(160, 120), "2 px upright, white": block(232, 120),
                "1 px upright, red": block(16, 152, 0), "1 px upright, green": block(88, 152, 1),
                "1 px upright, blue": block(160, 152, 2),
                "single upright lines": block(16, 184), "single level lines": block(88, 184),
                "single dots": block(160, 184), "2 px level, white": block(232, 184),
            },
        }
        mg = err[152:176, 232:296]
        out["patterns"]["magenta next to green"] = {"bad": int((mg > 32).sum()), "error": round(float(mg.mean()), 1)}
        # what a pixel of the upright lines looks like, in steps of a third of a pixel: 2 pixels, on then off
        if 0 <= int(oy + 121 * sy) and int(oy + 143 * sy) < H:
            row = frame[int(oy + 121 * sy):int(oy + 143 * sy)].astype(np.float32).mean(axis=(0, 2))
            # only the left 48 pixels of the block: a scaler's menu can be over the rest
            pos = ox + (16 + np.arange(0, 48, 2)[:, None] + (np.arange(6)[None, :] + 0.5) / 3) * sx
            out["profile"] = [round(float(v), 1) for v in np.interp(pos, np.arange(W) + 0.5, row).mean(axis=0)]
        out["chroma"] = self.chroma(frame)
        # the ramps: how many of the 32 levels of grey can be told from the one before
        grey = lum[88:104, 32:288].reshape(16, 32, 8)[:, :, 2:6].mean(axis=(0, 2))
        out["grey"] = [round(float(v), 1) for v in grey]
        out["grey_steps"] = int((np.diff(grey) > 1.0).sum())
        # the frame: which of red, green and blue are there on each side, from the outside
        def name(v):
            if v.max() < 60: return "-"
            return "RGB"[int(v.argmax())] if v.max() - np.median(v) > 20 else "w"
        def side(points): return "".join(name(np.median(np.array([s[y, x] for x, y in pts]), axis=0)) if all(inside[y, x] for x, y in pts) else "." for pts in points)
        ys_ = range(40, 100, 4); xs_ = range(40, 140, 6)
        out["edges"] = {"left": side([[(c, y) for y in ys_] for c in (0, 1, 2)]),
                        "right": side([[(c, y) for y in ys_] for c in (319, 318, 317)]),
                        "top": side([[(x, l) for x in xs_] for l in (0, 1, 2)]),
                        "bottom": side([[(x, l) for x in xs_] for l in (239, 238, 237)])}
        ok = inside.copy()
        out["bad"] = int(((err > 32) & ok).sum()); out["compared"] = int(ok.sum())
        out["mean_error"] = round(float(err[ok].mean()), 2) if ok.any() else 0
        return out

    def chroma(self, frame):
        """is the colour of every second column made from its neighbours (4:2:2)? From the block of magenta
        next to green, where the colour changes with every pixel"""
        sx, ox, sy, oy = self.fit[:4]
        y0, y1, x0, x1 = int(oy + 153 * sy), int(oy + 175 * sy), int(ox + 234 * sx), int(ox + 294 * sx)
        x0 += x0 & 1
        if not (0 <= y0 < y1 <= self.H and 0 <= x0 < x1 - 8 <= self.W): return {"kind": "?"}
        c = frame[y0:y1, x0:x1].astype(np.float32); r, g, b = c[..., 0], c[..., 1], c[..., 2]
        y = 0.2126 * r + 0.7152 * g + 0.0722 * b
        cc = np.stack(((b - y) / 1.8556, (r - y) / 1.5748))
        def parts(v):       # distance from the mean of the neighbours, for the even and the odd columns
            mid = np.abs(v[..., 1:-1] - (v[..., :-2] + v[..., 2:]) / 2)
            return [float(mid[..., 1::2].mean()), float(mid[..., 0::2].mean())]
        mid, lmid = parts(cc), parts(y)
        kind = "?" if max(mid) < 4 else "4:2:2" if min(mid) < 0.15 * max(mid) else "4:4:4"
        return {"kind": kind, "even": round(mid[0], 1), "odd": round(mid[1], 1), "luma_even": round(lmid[0], 1), "luma_odd": round(lmid[1], 1)}

    def board(self, frame):
        """the 320 x 240 pixels of the board in a frame, with the remembered grid. Returns (picture, grid)"""
        H, W = frame.shape[:2]; grid = self.grids.get("%dx%d" % (W, H))
        if grid is None: raise ValueError("no grid for %dx%d yet: show the video_tune page and ask for /stats.json" % (W, H))
        sx, ox, sy, oy = grid
        out = np.zeros((240, 320, 3), np.uint8)
        if sx >= 3.5 and sy >= 3.5:
            # the mean of the 2 x 2 capture pixels in the middle: the grid may then be off by a pixel
            x = np.floor(ox + (np.arange(320) + 0.5) * sx - 0.5).astype(int); y = np.floor(oy + (np.arange(240) + 0.5) * sy - 0.5 + 1e-6).astype(int)
            okx = (x >= 0) & (x + 1 < W); oky = (y >= 0) & (y + 1 < H)
            x = x[okx]; y = y[oky]
            total = (frame[np.ix_(y, x)].astype(np.uint16) + frame[np.ix_(y, x + 1)] + frame[np.ix_(y + 1, x)] + frame[np.ix_(y + 1, x + 1)] + 2) >> 2
            out[np.ix_(oky, okx)] = total.astype(np.uint8)
            return out, grid
        x = np.floor(ox + (np.arange(320) + 0.5) * sx).astype(int); y = np.floor(oy + (np.arange(240) + 0.5) * sy + 1e-6).astype(int)
        okx = (x >= 0) & (x < W); oky = (y >= 0) & (y < H)
        out[np.ix_(oky, okx)] = frame[np.ix_(y[oky], x[okx])]
        return out, grid

    def full_range(self, img):
        """the picture with the board's black at 0 and its white at 255"""
        if self.levels: black, white = self.levels["black"], self.levels["white"]
        else:       # the test page was never seen: from the picture itself
            part = img[::4, ::4].reshape(-1, 3)
            black, white = [0, 0, 0], [float(np.percentile(part.max(axis=1), 99.8))] * 3
        out = np.empty_like(img)
        for c in range(3):
            lut = np.clip((np.arange(256) - black[c]) * 255.0 / max(1.0, white[c] - black[c]) + 0.5, 0, 255).astype(np.uint8)
            out[..., c] = lut[img[..., c]]
        return out

    # --- pictures of the size of the capture
    def expand(self, small, fill=0):
        """a 240 x 320 picture on the grid of the capture"""
        sx, ox, sy, oy = self.fit[:4]; W, H = self.W, self.H
        cx = np.floor((np.arange(W) + 0.5 - ox) / sx).astype(int); cy = np.floor((np.arange(H) + 0.5 - oy) / sy).astype(int)
        okx = (cx >= 0) & (cx < 320); oky = (cy >= 0) & (cy < 240)
        out = np.full((H, W) + small.shape[2:], fill, small.dtype)
        out[np.ix_(oky, okx)] = small[np.ix_(cy[oky], cx[okx])]
        return out


class Handler(BaseHTTPRequestHandler):
    camera = None; analysis = None

    def log_message(self, *args): pass

    def send(self, body, kind="application/json", code=200, headers=()):
        if isinstance(body, (dict, list)): body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body)))
        for k, v in headers: self.send_header(k, v)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try: self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError): pass

    def png(self, img, headers=()):
        self.send(cv2.imencode(".png", img[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes(), "image/png", headers=headers)

    def shot(self, q, board):
        """a picture for a script: the frame or the board's pixels, fresh and as a mean if asked for"""
        a = self.analysis; count = max(1, min(64, int(q.get("mean", 1)))); headers = []
        grid = []
        def reduce(frame):
            if not board: return frame
            img, grid[:] = a.board(frame)
            return img
        if q.get("fresh") == "1" or count > 1:
            got = []; times = []
            def sink(frame, t): got.append(reduce(frame).astype(np.float32) if count > 1 else np.ascontiguousarray(reduce(frame))); times.append(t)
            error = self.camera.collect(count, int(q.get("skip", 2)) if q.get("fresh") == "1" else 0, sink)
            if error or not got: return self.send({"error": error or "no frame"}, code=503)
            img = np.mean(got, axis=0).round().astype(np.uint8) if count > 1 else got[0]
            headers.append(("X-Frame-Times", ",".join("%.4f" % t for t in times)))
        else:
            frame, number = self.camera.get()
            if frame is None: return self.send({"error": number}, code=503)
            img = reduce(frame)
        if board: headers.append(("X-Grid", ",".join(str(v) for v in grid)))
        if q.get("full") == "1": img = a.full_range(img)
        self.png(img, headers)

    def record(self, q, video):
        a = self.analysis; board = q.get("board") == "1"; full = q.get("full") == "1"
        skip = int(q.get("skip", 2)) if q.get("fresh") == "1" else 0
        def lost(times): return int(np.round(np.diff(times) * 60 - 1).clip(0).sum()) if len(times) > 1 else 0
        def finish(frame):
            if frame.shape[0] != 240 and not frame.flags["C_CONTIGUOUS"]: frame = np.ascontiguousarray(frame)
            return a.full_range(frame) if full else frame
        # While the card gives frames there is only time to copy them: the board's pixels, or the frame as
        # the card has it (bottom first, BGR), which is turned around afterwards.
        times = []; got = []
        def keep(frame, t):
            times.append(t); got.append(a.board(frame)[0] if board else frame[::-1, :, ::-1].copy())
        def turned(raw): return raw if board else raw[::-1, :, ::-1]
        if not video:
            count = max(1, min(1200 if board else 120, int(q.get("frames", 60))))
            error = self.camera.collect(count, skip, keep)
            if error or not got: return self.send({"error": error or "no frame"}, code=503)
            body = io.BytesIO(); np.savez_compressed(body, frames=np.array([finish(turned(f)) for f in got]), times=np.array(times))
            return self.send(body.getvalue(), "application/octet-stream", headers=[("X-Frames", str(len(times))), ("X-Lost-Frames", str(lost(times)))])
        count = int(max(1, min(60.0 if board else 10.0, float(q.get("seconds", 5)))) * 60)
        scale = max(1, min(6, int(q.get("scale", 3 if board else 1))))
        path = os.path.join(tempfile.mkdtemp(), "record.mp4"); writer = None
        error = self.camera.collect(count, skip, keep)
        if error or not got: return self.send({"error": error or "no frame"}, code=503)
        for f in got:
            f = finish(turned(f))
            if scale > 1: f = np.repeat(np.repeat(f, scale, axis=0), scale, axis=1)
            if writer is None: writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 60, (f.shape[1], f.shape[0]))
            writer.write(np.ascontiguousarray(f[..., ::-1]))
        writer.release()
        body = open(path, "rb").read(); os.remove(path); os.rmdir(os.path.dirname(path))
        self.send(body, "video/mp4", headers=[("X-Frames", str(len(times))), ("X-Lost-Frames", str(lost(times)))])

    def do_GET(self):
        url = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/": return self.send(PAGE.encode(), "text/html; charset=utf-8")
            if url.path == "/ideal.png":
                return self.send(cv2.imencode(".png", self.analysis.ideal[..., ::-1])[1].tobytes(), "image/png")
            if url.path == "/size":
                size = (int(q.get("w", 0)), int(q.get("h", 0)))
                if size not in SIZES: return self.send({"error": "sizes: " + ", ".join("%dx%d" % s for s in SIZES)}, code=400)
                self.camera.set_size(size); return self.send({"w": size[0], "h": size[1]})
            if url.path == "/board.png": return self.shot(q, True)
            if url.path == "/record.npz": return self.record(q, False)
            if url.path == "/record.mp4": return self.record(q, True)
            if url.path == "/image.png" and q.get("mode", "live") == "live" and (q.get("fresh") == "1" or int(q.get("mean", 1)) > 1):
                return self.shot(q, False)
            frame, number = self.camera.get()
            if frame is None: return self.send({"error": number}, code=503)
            if url.path == "/image.png":
                mode = q.get("mode", "live")
                if mode == "live": img = frame
                else:
                    r = self.analysis.run(frame, number)
                    if mode == "ideal": img = self.analysis.expand(np.clip(r["expected"], 0, 255).astype(np.uint8))
                    else:
                        gain = float(q.get("gain", 4))
                        d = np.abs(r["sampled"] - r["expected"]) * gain
                        img = self.analysis.expand(np.clip(d, 0, 255).astype(np.uint8))
                if q.get("full") == "1" and mode != "diff": img = self.analysis.full_range(img)
                return self.send(cv2.imencode(".png", img[..., ::-1], [cv2.IMWRITE_PNG_COMPRESSION, 1])[1].tobytes(), "image/png")
            if url.path == "/status.json":
                return self.send({"frame": number, "fps": self.camera.fps, "cw": frame.shape[1], "ch": frame.shape[0],
                                  "levels": self.analysis.levels, "grids": self.analysis.grids})
            if url.path == "/probe.json" and q.get("plain") == "1":
                x, y = int(float(q.get("x", 0))), int(float(q.get("y", 0))); H, W = frame.shape[:2]
                cells = [[{"v": frame[py, px].tolist()} if 0 <= px < W and 0 <= py < H else None
                          for px in range(x - 6, x + 7)] for py in range(y - 4, y + 5)]
                return self.send({"x0": x - 6, "y0": y - 4, "cells": cells, "frame": number})
            if url.path == "/stats.json":
                r = self.analysis.run(frame, number)
                return self.send(dict(r["stats"], frame=number, fps=self.camera.fps))
            if url.path == "/probe.json":
                r = self.analysis.run(frame, number)
                x, y = int(float(q.get("x", 0))), int(float(q.get("y", 0)))
                nx, ny = int(q.get("nx", 13)), int(q.get("ny", 9))
                sx, ox, sy, oy = r["fit"][:4]; H, W = frame.shape[:2]
                x0, y0 = x - nx // 2, y - ny // 2
                cells = []
                for j in range(ny):
                    line = []
                    for i in range(nx):
                        px, py = x0 + i, y0 + j
                        if not (0 <= px < W and 0 <= py < H): line.append(None); continue
                        c = int(np.floor((px + 0.5 - ox) / sx)); l = int(np.floor((py + 0.5 - oy) / sy))
                        on = 0 <= c < 320 and 0 <= l < 240
                        line.append({"v": frame[py, px].tolist(), "c": c, "l": l,
                                     "e": [int(round(v)) for v in r["expected"][l, c]] if on else None,
                                     "i": (self.analysis.ideal[l, c] // 8).tolist() if on else None})
                    cells.append(line)
                return self.send({"x0": x0, "y0": y0, "cells": cells, "frame": number})
            self.send({"error": "not found"}, code=404)
        except Exception as e:      # a request must not stop the server
            import traceback; traceback.print_exc()
            self.send({"error": "%s: %s" % (type(e).__name__, e)}, code=500)


PAGE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Board video</title>
<style>
  :root { --bg:#15171a; --panel:#1e2126; --line:#30353c; --text:#dde1e6; --dim:#8c949e; --good:#5fd38d; --warn:#e8b64c; --bad:#f0685f; --accent:#6aa8ff; }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text); font:13px/1.4 -apple-system,"Segoe UI",system-ui,sans-serif; height:100vh; display:flex; flex-direction:column; }
  header { display:flex; flex-wrap:wrap; gap:8px 14px; align-items:center; padding:8px 12px; background:var(--panel); border-bottom:1px solid var(--line); }
  header b { font-size:14px; margin-right:6px; }
  .group { display:flex; gap:0; }
  button { background:#2a2f36; color:var(--text); border:1px solid var(--line); padding:5px 10px; font:inherit; cursor:pointer; }
  .group button + button { border-left:none; }
  .group button:first-child { border-radius:5px 0 0 5px; } .group button:last-child { border-radius:0 5px 5px 0; }
  button.single { border-radius:5px; }
  button:disabled { opacity:.4; cursor:default; }
  button.on { background:var(--accent); color:#0b1220; border-color:var(--accent); }
  button:focus-visible, select:focus-visible { outline:2px solid var(--accent); outline-offset:1px; }
  label { color:var(--dim); display:flex; gap:6px; align-items:center; }
  select { background:#2a2f36; color:var(--text); border:1px solid var(--line); border-radius:5px; padding:4px 6px; font:inherit; }
  #status { margin-left:auto; color:var(--dim); font-variant-numeric:tabular-nums; }
  #status.err { color:var(--bad); }
  main { flex:1; display:flex; min-height:0; }
  #stage { flex:1; overflow:auto; background:#000; position:relative; }
  #view { display:block; image-rendering:pixelated; cursor:crosshair; }
  aside { width:372px; flex:none; overflow:auto; background:var(--panel); border-left:1px solid var(--line); padding:10px 12px; }
  h2 { font-size:11px; letter-spacing:.06em; text-transform:uppercase; color:var(--dim); margin:14px 0 6px; font-weight:600; }
  h2:first-child { margin-top:0; }
  table { border-collapse:collapse; width:100%; font-variant-numeric:tabular-nums; }
  td, th { padding:2px 4px; text-align:right; white-space:nowrap; }
  td:first-child, th:first-child { text-align:left; color:var(--dim); font-weight:normal; }
  th { color:var(--dim); font-weight:normal; font-size:11px; }
  .good { color:var(--good); } .warn { color:var(--warn); } .bad { color:var(--bad); }
  .big { font-size:20px; font-variant-numeric:tabular-nums; }
  .pair { display:grid; grid-template-columns:1fr 1fr; gap:8px; }
  .card { background:#262a30; border:1px solid var(--line); border-radius:6px; padding:7px 9px; }
  .card small { color:var(--dim); display:block; }
  #profile { display:flex; gap:2px; align-items:flex-end; height:60px; margin-top:4px; }
  #profile div { flex:1; background:var(--accent); min-height:1px; position:relative; }
  #profile div.off { background:#59606b; }
  #profile span { position:absolute; top:-15px; left:0; right:0; text-align:center; font-size:10px; color:var(--dim); }
  #lens { display:none; margin-top:6px; }
  #lens canvas { width:100%; image-rendering:pixelated; border:1px solid var(--line); }
  #readout { font-variant-numeric:tabular-nums; min-height:54px; }
  #readout .sw { display:inline-block; width:11px; height:11px; border:1px solid #000; vertical-align:-1px; margin-right:4px; }
  .note { color:var(--dim); font-size:12px; margin:6px 0 0; }
  @media (max-width: 900px) { main { flex-direction:column; } aside { width:auto; border-left:none; border-top:1px solid var(--line); max-height:45vh; } }
</style></head><body>
<header>
  <b>Board video</b>
  <div class="group" id="modes" role="group" aria-label="Picture">
    <button data-mode="live" class="on">Live</button><button data-mode="ideal">Ideal</button><button data-mode="diff">Difference</button><button data-mode="blink">Blink</button>
  </div>
  <label>Size <select id="zoom"><option value="fit">Fit</option><option value="0.5">0.5x</option><option value="1">1x</option><option value="2">2x</option><option value="3">3x</option><option value="4">4x</option></select></label>
  <label>Capture <select id="size"><option value="1280x720">720p</option><option value="1920x1080">1080p</option></select></label>
  <label>Rate <select id="rate"><option value="100">10 / s</option><option value="250" selected>4 / s</option><option value="1000">1 / s</option></select></label>
  <button class="single on" id="analysis" title="Find the test page in the picture and compare with it">Analysis</button>
  <button class="single" id="full" title="Show black as 0 and white as 255. The pixel values stay those of the capture.">Full range</button>
  <button class="single" id="values">Pixel values</button>
  <button class="single" id="grid">Grid</button>
  <button class="single" id="pause">Pause</button>
  <button class="single" id="save">Save PNG</button>
  <span id="status">starting</span>
</header>
<main>
  <div id="stage"><canvas id="view" width="1280" height="720"></canvas></div>
  <aside>
    <h2>Under the pointer</h2>
    <div id="readout" class="note">Move over the picture. Click to hold a pixel, click again to let go.</div>
    <div id="lens"><canvas id="lensc" width="559" height="405"></canvas>
      <p class="note">Each cell is one capture pixel with its R, G, B. Heavy lines are the edges of the board's pixels.</p></div>
    <div id="measures">
    <h2>Sampling</h2>
    <div class="pair">
      <div class="card"><small>Across, capture px per board px</small><span class="big" id="sx">-</span><small id="sxn"></small></div>
      <div class="card"><small>Down</small><span class="big" id="sy">-</span><small id="syn"></small></div>
    </div>
    <table style="margin-top:6px"><tbody id="geo"></tbody></table>
    <h2>One pixel of the upright lines</h2>
    <div id="profile"></div>
    <p class="note">Thirds of a board pixel: 3 of a lit pixel, then 3 of a dark one. Sharp sampling gives 3 high and 3 low.</p>
    <h2>Colour detail</h2>
    <div id="chroma" class="note"></div>
    <h2>Patterns</h2>
    <table><thead><tr><th></th><th>on</th><th>off</th><th>error</th><th>bad</th></tr></thead><tbody id="pat"></tbody></table>
    <p class="note">on, off: level of the lit and the dark pixels (0-255). error: mean distance from the ideal. bad: pixels more than 32 off.</p>
    <h2>Edges and levels</h2>
    <table><tbody id="edge"></tbody></table>
    </div>
    <p class="note" id="plain" style="display:none">Analysis is off: the picture is shown as it comes, nothing is measured.</p>
  </aside>
</main>
<script>
const $ = id => document.getElementById(id);
const view = $('view'), ctx = view.getContext('2d', {willReadFrequently:true});
let mode = 'live', paused = false, showValues = false, showGrid = false, stats = null, hold = null, pointer = null, blink = 0, busy = false, lastImage = null;

let analysis = localStorage.getItem('analysis') !== '0', full = localStorage.getItem('full') === '1';
function options() {
  $('analysis').classList.toggle('on', analysis); $('full').classList.toggle('on', full);
  $('measures').style.display = analysis ? '' : 'none'; $('plain').style.display = analysis ? 'none' : '';
  document.querySelectorAll('#modes button').forEach(b => b.disabled = !analysis && b.dataset.mode !== 'live');
  $('grid').disabled = !analysis;
  if (!analysis) { stats = null; if (mode !== 'live') { mode = 'live'; document.querySelectorAll('#modes button').forEach(b => b.classList.toggle('on', b.dataset.mode === 'live')); schedule(); } }
}
$('analysis').onclick = () => { analysis = !analysis; localStorage.setItem('analysis', analysis ? '1' : '0'); options(); tick(true); };
$('full').onclick = () => { full = !full; localStorage.setItem('full', full ? '1' : '0'); options(); tick(true); };
function setMode(m) { mode = m; schedule(); document.querySelectorAll('#modes button').forEach(b => b.classList.toggle('on', b.dataset.mode === m)); tick(true); }
document.querySelectorAll('#modes button').forEach(b => b.onclick = () => setMode(b.dataset.mode));
$('pause').onclick = () => { paused = !paused; $('pause').classList.toggle('on', paused); $('pause').textContent = paused ? 'Paused' : 'Pause'; };
$('values').onclick = () => { showValues = !showValues; $('values').classList.toggle('on', showValues); $('lens').style.display = showValues ? 'block' : 'none'; probe(); };
$('grid').onclick = () => { showGrid = !showGrid; $('grid').classList.toggle('on', showGrid); draw(); };
$('zoom').onchange = layout; window.onresize = layout;
$('save').onclick = () => { const a = document.createElement('a'); a.href = '/image.png?mode=' + (mode === 'blink' ? 'live' : mode) + (full ? '&full=1' : '') + '&t=' + Date.now(); a.download = 'board_' + mode + '.png'; a.click(); };

function layout() {
  const z = $('zoom').value, st = $('stage');
  const w = view.width, h = view.height;
  if (z === 'fit') { const k = Math.min(st.clientWidth / w, st.clientHeight / h); view.style.width = Math.floor(w * k) + 'px'; view.style.height = Math.floor(h * k) + 'px'; }
  else { view.style.width = w * z + 'px'; view.style.height = h * z + 'px'; }
}

function draw() {
  if (!lastImage) return;
  if (view.width !== lastImage.width || view.height !== lastImage.height) { view.width = lastImage.width; view.height = lastImage.height; hold = null; layout(); }
  ctx.drawImage(lastImage, 0, 0);
  if (showGrid && stats) {
    ctx.strokeStyle = 'rgba(255,255,255,0.35)'; ctx.lineWidth = 1; ctx.beginPath();
    for (let c = 0; c <= 320; c += 8) { const x = Math.round(stats.ox + c * stats.sx) + 0.5; ctx.moveTo(x, stats.oy); ctx.lineTo(x, stats.oy + 240 * stats.sy); }
    for (let l = 0; l <= 240; l += 8) { const y = Math.round(stats.oy + l * stats.sy) + 0.5; ctx.moveTo(stats.ox, y); ctx.lineTo(stats.ox + 320 * stats.sx, y); }
    ctx.stroke();
  }
  const p = hold || pointer;
  if (p) { ctx.strokeStyle = hold ? '#ffd24a' : '#fff'; ctx.lineWidth = 1; ctx.strokeRect(p.x - 6.5, p.y - 4.5, 13, 9); }
}

async function tick(force) {
  if (busy || ((paused || document.hidden) && !force)) return;     // a tab that is not looked at asks for nothing
  busy = true;
  try {
    let m = mode;
    if (m === 'blink') { blink ^= 1; m = blink ? 'ideal' : 'live'; }
    const r = await fetch('/image.png?mode=' + m + (full ? '&full=1' : '') + '&t=' + Date.now());
    if (!r.ok) { const e = await r.json(); throw new Error(e.error); }
    lastImage = await createImageBitmap(await r.blob());
    draw();
    $('status').className = '';
    const s = await (await fetch(analysis ? '/stats.json' : '/status.json')).json();
    if (!s.error && !analysis) { $('status').textContent = 'frame ' + s.frame + ', card ' + s.fps + ' fps'; if (Date.now() - sizeSet > 3000 && document.activeElement !== $('size')) $('size').value = s.cw + 'x' + s.ch; }
    else if (!s.error) { stats = s; showStats(); $('status').textContent = 'frame ' + s.frame + ', card ' + s.fps + ' fps' + (mode === 'blink' ? (blink ? ', showing ideal' : ', showing live') : ''); }
    probe();
  } catch (e) { $('status').textContent = e.message || 'no connection'; $('status').className = 'err'; }
  busy = false;
}
let timer = null;
function schedule() { clearInterval(timer); timer = setInterval(tick, Math.max(+$('rate').value, mode === 'blink' ? 600 : 0)); }
$('rate').onchange = schedule;
$('size').onchange = async () => { const [w, h] = $('size').value.split('x'); sizeSet = Date.now(); await fetch(`/size?w=${w}&h=${h}`); tick(true); };
let sizeSet = 0;

const cls = (v, good, warn) => v <= good ? 'good' : v <= warn ? 'warn' : 'bad';
function showStats() {
  const s = stats, found = s.match >= 0.6;
  if (Date.now() - sizeSet > 3000 && document.activeElement !== $('size')) $('size').value = s.cw + 'x' + s.ch;
  const fmt = (v, n) => v.toFixed(n);
  $('sx').textContent = found ? fmt(s.sx, 4) : '?'; $('sy').textContent = found ? fmt(s.sy, 4) : '?';
  $('sx').className = 'big ' + cls(Math.abs(s.drift_x), 0.3, 1); $('sy').className = 'big ' + cls(Math.abs(s.drift_y), 0.3, 1);
  $('sxn').textContent = found ? (s.drift_x >= 0 ? '+' : '') + fmt(s.drift_x, 2) + ' px from ' + s.whole_x + 'x over the line' : 'test page not found';
  $('syn').textContent = found ? (s.drift_y >= 0 ? '+' : '') + fmt(s.drift_y, 2) + ' px from ' + s.whole_y + 'x over the screen' : '';
  $('geo').innerHTML =
    `<tr><td>Column 0 starts at</td><td>${fmt(s.ox, 2)}</td></tr><tr><td>Line 0 starts at</td><td>${fmt(s.oy, 2)}</td></tr>` +
    `<tr><td>Picture size</td><td>${fmt(s.width, 1)} x ${fmt(s.height, 1)}</td></tr>` +
    `<tr><td>Match with the test page</td><td class="${s.match >= 0.9 ? 'good' : s.match >= 0.6 ? 'warn' : 'bad'}">${fmt(s.match, 3)}</td></tr>` +
    `<tr><td>Pixels more than 32 off</td><td>${s.bad} of ${s.compared}</td></tr><tr><td>Mean error</td><td>${fmt(s.mean_error, 2)}</td></tr>`;
  const pr = $('profile'); pr.innerHTML = '';
  (s.profile || []).forEach((v, i) => { const d = document.createElement('div'); d.style.height = Math.max(1, v / 255 * 60) + 'px'; if (i >= 3) d.className = 'off'; d.innerHTML = '<span>' + Math.round(v) + '</span>'; pr.appendChild(d); });
  const c = s.chroma || {kind: '?'};
  $('chroma').innerHTML = c.kind === '?' ? 'Cannot tell: the block of magenta next to green is not in the picture.' :
    `<span class="${c.kind === '4:4:4' ? 'good' : 'bad'}" style="font-size:15px">${c.kind}</span> &nbsp; ` +
    (c.kind === '4:4:4' ? 'every capture column has its own colour.' : 'the colour of every second capture column is made from its neighbours.') +
    `<br>Distance from the mean of the neighbours, even / odd columns: colour ${c.even} / ${c.odd}, brightness ${c.luma_even} / ${c.luma_odd}`;
  let rows = '';
  for (const [name, p] of Object.entries(s.patterns)) {
    const total = 1536;
    rows += `<tr><td>${name}</td><td>${p.on ?? ''}</td><td>${p.off ?? ''}</td><td class="${cls(p.error, 8, 20)}">${p.error}</td><td class="${cls(p.bad, 0, 150)}">${p.bad}</td></tr>`;
  }
  $('pat').innerHTML = rows;
  const e = s.edges, ok = v => `<td class="${v === 'RGB' ? 'good' : 'bad'}">${v}</td>`;
  $('edge').innerHTML =
    `<tr><td>Left, from the outside</td>${ok(e.left)}</tr><tr><td>Right</td>${ok(e.right)}</tr><tr><td>Top</td>${ok(e.top)}</tr><tr><td>Bottom</td>${ok(e.bottom)}</tr>` +
    `<tr><td>White / background</td><td>${s.white} / ${s.background}</td></tr>` +
    `<tr><td>Grey levels that can be told apart</td><td class="${s.grey_steps >= 31 ? 'good' : 'warn'}">${s.grey_steps + 1} of 32</td></tr>`;
}

function toCapture(ev) { const r = view.getBoundingClientRect(); return { x: Math.floor((ev.clientX - r.left) * view.width / r.width), y: Math.floor((ev.clientY - r.top) * view.height / r.height) }; }
view.onmousemove = ev => { pointer = toCapture(ev); if (!hold) { draw(); probeSoon(); } };
view.onmouseleave = () => { pointer = null; draw(); };
view.onclick = ev => { hold = hold ? null : toCapture(ev); draw(); probe(); };
let probeTimer = null;
function probeSoon() { if (!probeTimer) probeTimer = setTimeout(() => { probeTimer = null; probe(); }, 60); }
async function probe() {
  const p = hold || pointer; if (!p) return;
  try {
    const d = await (await fetch(`/probe.json?x=${p.x}&y=${p.y}${analysis ? '' : '&plain=1'}`)).json(); if (d.error) return;
    const c = d.cells[4][6]; if (!c) return;
    const sw = v => `<span class="sw" style="background:rgb(${v.join(',')})"></span>`;
    let h = `<b>Capture ${p.x}, ${p.y}</b>${hold ? ' (held)' : ''}<br>${sw(c.v)}captured ${c.v.join(', ')}`;
    if (c.e) h += `<br>${sw(c.e)}ideal ${c.e.join(', ')} &nbsp; off by ${Math.max(...c.v.map((v, i) => Math.abs(v - c.e[i])))}<br>Board column ${c.c}, line ${c.l}, palette level ${c.i.join(', ')}`;
    else if (analysis) h += '<br>outside of the board\'s picture';
    $('readout').innerHTML = h; $('readout').className = '';
    if (showValues) drawLens(d);
  } catch (e) {}
}
function drawLens(d) {
  const cv = $('lensc'), g = cv.getContext('2d'), cw = 43, ch = 45;
  g.fillStyle = '#000'; g.fillRect(0, 0, cv.width, cv.height); g.font = '11px ui-monospace,Menlo,monospace'; g.textAlign = 'center';
  d.cells.forEach((line, j) => line.forEach((c, i) => {
    if (!c) return;
    g.fillStyle = `rgb(${c.v.join(',')})`; g.fillRect(i * cw, j * ch, cw, ch);
    const l = 0.3 * c.v[0] + 0.6 * c.v[1] + 0.1 * c.v[2]; g.fillStyle = l > 110 ? '#000' : '#fff';
    c.v.forEach((v, k) => g.fillText(v, i * cw + cw / 2, j * ch + 13 + k * 13));
  }));
  g.strokeStyle = 'rgba(128,128,128,0.6)'; g.lineWidth = 1; g.beginPath();
  for (let i = 0; i <= 13; i++) { g.moveTo(i * cw + .5, 0); g.lineTo(i * cw + .5, 9 * ch); }
  for (let j = 0; j <= 9; j++) { g.moveTo(0, j * ch + .5); g.lineTo(13 * cw, j * ch + .5); }
  g.stroke();
  g.strokeStyle = '#ffd24a'; g.lineWidth = 2; g.beginPath();
  d.cells.forEach((line, j) => line.forEach((c, i) => {
    if (!c) return;
    const left = i > 0 && line[i - 1], up = j > 0 && d.cells[j - 1][i];
    if (left && left.c !== c.c) { g.moveTo(i * cw, j * ch); g.lineTo(i * cw, (j + 1) * ch); }
    if (up && up.l !== c.l) { g.moveTo(i * cw, j * ch); g.lineTo((i + 1) * cw, j * ch); }
  }));
  g.stroke();
  g.strokeStyle = '#fff'; g.lineWidth = 2; g.strokeRect(6 * cw + 1, 4 * ch + 1, cw - 2, ch - 2);
}
options(); layout(); schedule(); tick();
</script></body></html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--bind", default="127.0.0.1")
    ap.add_argument("--device", type=int, default=0)
    ap.add_argument("--size", default="1280x720", help="1280x720 or 1920x1080: what the scaler sends")
    ap.add_argument("--file", help="show this saved capture in place of the card")
    ap.add_argument("--ideal", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "video_tune_ideal.png"))
    args = ap.parse_args()
    ideal = cv2.imread(args.ideal)
    if ideal is None or ideal.shape != (240, 320, 3): sys.exit("no 320x240 ideal picture at %s" % args.ideal)
    size = tuple(int(v) for v in args.size.lower().split("x"))
    if size not in SIZES: sys.exit("--size: " + " or ".join("%dx%d" % s for s in SIZES))
    if MAC and not args.file: mac_permission(args.device)
    Handler.camera = Still(args.file) if args.file else Camera(args.device, size); Handler.analysis = Analysis(ideal[..., ::-1].copy())
    server = ThreadingHTTPServer((args.bind, args.port), Handler)
    print("video_view on http://%s:%d" % (args.bind, args.port), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
