"""One-pass seam scoring and two-decoder, bounded-memory optical transitions."""
from collections import deque
from contextlib import contextmanager
import heapq
import subprocess as sp

from media import ROOT, FF, H264, emit, input_args, output, probe, process, rate, raw_input, size


def signature(tile):
    # 8x8 horizontal gradients and mean light. Keep only a short rolling history.
    bits = 0
    for y in range(0, 72, 9):
        for x in range(y, y+8):
            bits = bits*2 + (tile[x+1] > tile[x])
    return bits, sum(tile)//72


def rank(tiles, target, margin, count):
    # Compare multiple durations. Previous-frame comparisons reward matches in motion.
    tolerance = min(12, target//8)
    history = deque(maxlen=target+tolerance+2)
    best = []
    pending = deque()
    for index, tile in enumerate(tiles):
        bits, tone = signature(tile)
        # A start at margin already has a preceding frame for motion scoring.
        if index >= target-tolerance+margin:
            choices = []
            for span in range(target-tolerance, min(index-margin, target+tolerance)+1):
                prior, luma = history[-span]
                prev = history[-span-1][0]
                score = (bits ^ prior).bit_count() + abs(tone-luma)/8
                score += .5*(history[-1][0] ^ prev).bit_count() + .25*abs(span-target)
                choices.append((score, index-span, index))
            score, start, end = min(choices)
            # Delay insertion until the right edge also has enough context.
            pending.append((score, start, end))
            if len(pending) >= margin:
                candidate = tuple(-n for n in pending.popleft())
                if len(best) < count:
                    heapq.heappush(best, candidate)
                else:
                    heapq.heappushpop(best, candidate)
        history.append((bits, tone))
    return [dict(start=-a, end=-b, score=-cost) for cost,a,b in sorted(best, reverse=True)]


def suggest(args, fps):
    target = round(fps*args.duration)
    if not 3 <= target <= 36000 or not 1 <= args.count <= 100:
        raise ValueError('request a duration of 3–36000 frames and 1–100 candidates')
    margin = args.window or min(40, max(1,target//6))
    if 2*margin > target-target//8:
        raise ValueError('window too wide for requested duration')
    cmd = FF + input_args(args.source) + ['-map', '0:v:0', '-vf', 'scale=9:8:flags=area',
          '-fps_mode', 'passthrough', '-pix_fmt', 'gray', '-f', 'rawvideo', 'pipe:1']
    with process(cmd, stdout=sp.PIPE) as decoder:
        result = rank(iter(lambda: decoder.stdout.read(72), b''), target, margin, args.count)
    if not result:
        raise ValueError('clip too short for requested duration and seam window')
    return result


@contextmanager
def frames(path, w, h, start, count):
    cmd = FF + input_args(path) + ['-map', '0:v:0', '-vf',
        f'trim=start_frame={start}:end_frame={start+count},scale={w}:{h},setsar=1',
        '-fps_mode','passthrough','-pix_fmt','rgb24', '-f','rawvideo','pipe:1']
    with process(cmd, stdout=sp.PIPE) as proc:
        yield proc.stdout


def read_frame(stream, amount):
    data = stream.read(amount)
    if len(data) != amount:
        raise ValueError('missing transition frames; check range and --window')
    return data


def render(args, info, fps, start, end):
    w,h = size(f"{info['width']}x{info['height']}")
    length = end-start
    window = args.window or min(40, max(1,length//6), start)
    if window < 1 or start < window or length < 2*window:
        raise ValueError('need start >= window and end-start >= 2*window')
    n = 2*window
    stride = 3*w*h
    with output(args, ('.mp4',), sources=[args.source]) as (path, details):
        details.update(start=start, end=end, window=window, expected_frames=length, fps=str(fps))
        encoder = FF + raw_input(w,h,fps,'rgb24') + H264 + [str(path)]
        helper = [ROOT/'build/vs-flow', str(w),str(h),str(n),args.method]
        with process(encoder, stdin=sp.PIPE) as enc, \
             frames(args.source,w,h,start-window,length) as head, \
             frames(args.source,w,h,end-window,n) as tail:
            # Put the transition first. The last raw frame now touches its natural successor.
            with process(helper, stdin=sp.PIPE, stdout=sp.PIPE) as flow:
                for _ in range(n):
                    flow.stdin.write(read_frame(tail, stride))
                    flow.stdin.write(read_frame(head, stride))
                    flow.stdin.flush()
                    enc.stdin.write(read_frame(flow.stdout, stride))
            for _ in range(length-n):
                enc.stdin.write(read_frame(head, stride))


def run(args):
    info = probe(args.source)
    fps = rate(info)
    if args.window is not None and not 1 <= args.window <= 2048:
        raise ValueError('window must be 1–2048 frames')
    if args.action == 'render':
        return render(args, info, fps, args.start, args.end)
    suggestions = suggest(args, fps)
    if args.action == 'suggest':
        return emit(suggestions, args.format, ('start','end'))
    best = suggestions[0]
    args.window = args.window or min(40,max(1,round(fps*args.duration)//6))
    render(args, info, fps, best['start'], best['end'])
