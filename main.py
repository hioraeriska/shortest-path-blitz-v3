"""Shortest Path Blitz v3 - exact shortest-path queries, least CPU time.

One case arrives as /input/<id>.in (MAKEFUN_INPUT_DIR, default /input);
answers go to /output/<id>.out (MAKEFUN_OUTPUT_DIR, default /output),
one exact integer per query line, -1 when unreachable, 0 for s == t.
With no input file it reads stdin and writes stdout instead, so the
public samples can be checked by hand.

Where the time goes, and what v3 does about each part (all measured
locally against v2 before being kept):

* Process teardown is charged to the entry, and the null-entry control
  does not skip it. After the output file is written and closed, the
  program leaves through os._exit(0) instead of interpreter shutdown
  (module cleanup, GC of the whole graph). Worth several ms per test.
* Imports are charged too. Only os is imported up front (it is already
  loaded by the interpreter). _heapq is imported on first use, _json
  only for large inputs, sys only on the stdin path. A no-edge test
  imports nothing beyond os.
* Parsing: list(map(int, data.split())) builds a bytes object per
  number. For large inputs the separators are translated to commas and
  the C scanner behind the json module reads the whole case as one
  integer array - about 40% faster on the practice case, and _json
  itself imports in well under a millisecond, unlike json. Small
  inputs keep the split path, where the scanner setup would not pay.
* Adjacency is flat: adj[u] is [w0, v0, w1, v1, ...]. Building it
  avoids one tuple allocation per edge, and walking it with an
  iterator avoids tuple unpacking per relaxation.
* Queries are grouped by source as plain (target, index) lists - no
  per-source dict of lists. De-duplication happens through the target
  set of an early-exit search, or not at all for a full search, where
  repeated targets are answered from the same distance array.
* The search itself is Dijkstra over packed integer heap keys
  (distance << 15) | node (N <= 25000 < 2**15): one integer compare
  per heap step, no tuple per push. Two structural shortcuts, both
  exact: a settled node with a single out-edge is followed inline
  instead of push/pop per hop (chains), and a relaxed node with no
  out-edges is not pushed at all unless it is a wanted target (its
  distance is already recorded; nothing can leave it).
* When every weight is tiny (max <= 7) a circular Dial bucket queue
  replaces the heap: bucket index is distance mod (maxw + 1), which
  is sound because no queued distance can exceed the current one by
  more than maxw. Measured ~40% faster than the heap on w <= 3.
* Distances live in one shared list with None as the unseen sentinel.
  Each search records the nodes it touched and the caller resets
  exactly those, so a source with a tiny reach never pays an O(N)
  clear, and the relaxation test is a single identity check plus,
  when needed, one integer compare. All arithmetic is exact integer
  arithmetic; answers can pass 2**53 and no float ever appears.
"""

import os

_pop = None
_push = None


class _ScannerContext:
    """The attributes _json.make_scanner reads off its context."""

    object_hook = None
    object_pairs_hook = None
    parse_float = float
    parse_int = int
    parse_constant = float
    strict = True
    memo = {}


def parse_numbers(data):
    """Every integer of the case as one flat list."""
    if len(data) > 65536:
        try:
            from _json import make_scanner

            text = data.decode()
            if text[-1] in " \n":
                text = text[:-1]
            scan = make_scanner(_ScannerContext())
            return scan("[" + text.translate(_SEPARATORS) + "]", 0)[0]
        except Exception:
            pass
    return list(map(int, data.split()))


_SEPARATORS = str.maketrans(" \n", ",,")


def search(adj, dist, want, mark, source, remaining, maxw):
    """Dijkstra from source; fill dist, return the touched node list.

    want[t] == mark marks an early-exit target; remaining is how many
    distinct targets are still unsettled (0 means run to exhaustion).
    The caller reads answers out of dist, then resets dist[t] to None
    for every touched t. A wanted node is always pushed (even a leaf
    or a chain hop) so that settling it is observed; an unwanted leaf
    is never pushed.
    """
    global _pop, _push
    dist[source] = 0
    touched = [source]
    if maxw <= 7:
        # Dial buckets: queued distances lie in [cur, cur + maxw].
        width = maxw + 1
        buckets = [[] for _ in range(width)]
        buckets[0].append(source)
        cur = 0
        queued = 1
        while queued:
            bucket = buckets[cur % width]
            if not bucket:
                cur += 1
                continue
            u = bucket.pop()
            queued -= 1
            if dist[u] != cur:
                continue
            if remaining and want[u] == mark:
                remaining -= 1
                want[u] = 0
                if not remaining:
                    break
            it = iter(adj[u])
            for w in it:
                v = next(it)
                nd = cur + w
                dv = dist[v]
                if dv is None:
                    dist[v] = nd
                    touched.append(v)
                    if adj[v] or want[v] == mark:
                        buckets[nd % width].append(v)
                        queued += 1
                elif nd < dv:
                    dist[v] = nd
                    if adj[v] or want[v] == mark:
                        buckets[nd % width].append(v)
                        queued += 1
        return touched
    if _pop is None:
        from _heapq import heappop, heappush

        _pop = heappop
        _push = heappush
    pop = _pop
    push = _push
    heap = [source]
    while heap:
        key = pop(heap)
        d = key >> 15
        u = key & 32767
        # Follow single-out-edge hops inline: each hop's distance is
        # final-or-improvable exactly as if it had been pushed, and a
        # later better path to a hop still pushes it through the
        # ordinary relaxation below. A wanted hop is pushed instead,
        # so its settling is seen by the early-exit count.
        while d == dist[u]:
            if remaining and want[u] == mark:
                remaining -= 1
                want[u] = 0
                if not remaining:
                    return touched
            a = adj[u]
            if len(a) == 2:
                nd = d + a[0]
                v = a[1]
                dv = dist[v]
                if dv is not None and nd >= dv:
                    break
                if dv is None:
                    touched.append(v)
                dist[v] = nd
                if want[v] == mark:
                    push(heap, (nd << 15) | v)
                    break
                if not adj[v]:
                    break
                d = nd
                u = v
                continue
            it = iter(a)
            for w in it:
                v = next(it)
                nd = d + w
                dv = dist[v]
                if dv is None:
                    dist[v] = nd
                    touched.append(v)
                    if adj[v] or want[v] == mark:
                        push(heap, (nd << 15) | v)
                elif nd < dv:
                    dist[v] = nd
                    if adj[v] or want[v] == mark:
                        push(heap, (nd << 15) | v)
            break
    return touched


def solve(data):
    """Solve one case; return the answer lines as one string."""
    nums = parse_numbers(data)
    n = nums[0]
    m = nums[1]
    q = nums[2]
    answers = [-1] * q
    p = 3
    if m == 0:
        for i in range(q):
            if nums[p] == nums[p + 1]:
                answers[i] = 0
            p += 2
        return "\n".join(map(str, answers)) + "\n"
    adj = [[] for _ in range(n)]
    maxw = 0
    for _ in range(m):
        u = nums[p]
        w = nums[p + 2]
        a = adj[u]
        a.append(w)
        a.append(nums[p + 1])
        if w > maxw:
            maxw = w
        p += 3
    by_source = {}
    for i in range(q):
        s = nums[p]
        t = nums[p + 1]
        p += 2
        if s == t:
            answers[i] = 0
        else:
            lst = by_source.get(s)
            if lst is None:
                by_source[s] = [(t, i)]
            else:
                lst.append((t, i))
    del nums
    dist = [None] * n
    want = [0] * n
    # Starts at 1 so a full search before any early-exit search does
    # not mistake the zero-initialised want array for wanted nodes.
    mark = 1
    for s, lst in by_source.items():
        # Early exit only when the distinct targets are few enough
        # that settling them plausibly beats exhausting the reach.
        if len(lst) <= 512:
            targets = {t for t, _ in lst}
            if len(targets) <= 64:
                mark += 1
                for t in targets:
                    want[t] = mark
                remaining = len(targets)
            else:
                remaining = 0
        else:
            remaining = 0
        touched = search(adj, dist, want, mark, s, remaining, maxw)
        for t, i in lst:
            dv = dist[t]
            if dv is not None:
                answers[i] = dv
        for node in touched:
            dist[node] = None
    return "\n".join(map(str, answers)) + "\n"


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    try:
        names = [f for f in os.listdir(in_dir) if f.endswith(".in")]
    except OSError:
        names = []
    if names:
        name = sorted(names)[0]
        with open(in_dir + "/" + name, "rb") as f:
            data = f.read()
        text = solve(data)
        try:
            os.makedirs(out_dir, exist_ok=True)
        except OSError:
            pass
        fd = os.open(out_dir + "/" + name[:-3] + ".out",
                     os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
        view = memoryview(text.encode())
        while view:
            view = view[os.write(fd, view):]
        os.close(fd)
        # Output is on disk; skip interpreter teardown entirely.
        os._exit(0)
    import sys

    sys.stdout.write(solve(sys.stdin.buffer.read()))


if __name__ == "__main__":
    main()
