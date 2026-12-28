"""Track a time horizon on an L/T line grid. Sources are read only."""

import argparse, csv, json
from pathlib import Path
import numpy as np
from fault_track import source, require, digest


def lines(c, shape):
    grids = []
    for k, key in enumerate(("extra_L", "extra_T")):
        start = c["grid_start_LT"][k] - c["origin_LT"][k]
        step = c["step_LT"][k]
        require(
            isinstance(step, int) and step > 0 and 0 <= start < shape[k],
            "Check first line/step",
        )
        a = np.union1d(
            np.arange(start, shape[k], step),
            np.asarray(c.get(key, []), int) - c["origin_LT"][k],
        )
        require(len(a) > 0 and a.min() >= 0 and a.max() < shape[k], "Check extra lines")
        grids.append(a)
    return grids


def estimate(z, blocks, axis, c):
    """Leave the centre trace out. Never interpolate across a block boundary."""
    b, z = blocks.swapaxes(0, axis), z.swapaxes(0, axis)

    def prior(z, b):
        ids = np.arange(len(z))[:, None]
        last = np.maximum.accumulate(
            np.where(np.isfinite(z) & (b > 0), ids, -1), axis=0
        )
        last = np.roll(last, 1, axis=0)
        last[0] = -1
        edge = np.maximum.accumulate(
            np.where(b != np.roll(b, 1, axis=0), ids, 0), axis=0
        )
        gap = ids - last
        v = np.take_along_axis(z, last, axis=0)
        return (
            np.where((last >= edge) & (gap <= c["max_gap"]) & (b > 0), v, np.nan),
            gap,
        )

    l, x = prior(z, b)
    r, y = [v[::-1] for v in prior(z[::-1], b[::-1])]
    pred = (l * y + r * x) / (x + y)
    pred[np.abs(l - r) > c["step_ms"] * (x + y)] = np.nan
    return pred.swapaxes(0, axis)


def sample(a, z, c):
    u = np.where(np.isfinite(z), (z - c["start"]) / c["dt_ms"], 0.0)
    k = np.clip(np.floor(u).astype(int), 0, a.shape[2] - 2)
    i, j = np.indices(z.shape)
    return np.where(
        (u >= 0) & (u <= a.shape[2] - 1) & np.isfinite(z),
        a[i, j, k] * (1 - (u - k)) + a[i, j, k + 1] * (u - k),
        np.nan,
    )


def inspect(z, a, b, c):
    valid = np.isfinite(z) & (b > 0)
    amp = sample(a, z, c)
    good = (
        valid
        & (amp > c["peak_floor"])
        & (amp >= sample(a, z - c["dt_ms"], c))
        & (amp >= sample(a, z + c["dt_ms"], c))
    )
    step, bend = np.zeros_like(valid), np.zeros_like(valid)
    counts = []
    for ax in (1, 0):
        v = z.swapaxes(ax, 0)
        u = b.swapaxes(ax, 0)
        same = (u[:-1] == u[1:]) & (u[1:] > 0)
        d = (np.abs(np.diff(v, axis=0)) > c["step_ms"]) & same
        m = step.swapaxes(ax, 0)
        m[1:] |= d
        m[:-1] |= d
        e = (
            (np.abs(v[1:-1] - (v[2:] + v[:-2]) * 0.5) > c["bend_ms"])
            & same[1:]
            & same[:-1]
        )
        bend.swapaxes(ax, 0)[1:-1] |= e
        counts.append(dict(jump_pairs=int(d.sum()), bends=int(e.sum())))
    flags = dict(
        valid=int(valid.sum()),
        black_peak=int(good.sum()),
        off_peak=int((valid & ~good).sum()),
        L_profiles=counts[0],
        T_profiles=counts[1],
    )
    return good, step, bend, flags


def snap(a, p, c):
    """Positive local maximum closest to a supported event, parabolic sub-sample time."""
    dt = c["dt_ms"]
    y, x = np.where(np.isfinite(p))
    result = np.full_like(p, np.nan)
    k = np.rint((p[y, x] - c["start"]) / dt).astype(int)
    best = np.full(len(k), np.inf)
    radius = int(np.ceil(c["search_ms"] / dt))
    for d in range(-radius, radius + 1):
        q = np.clip(k + d, 1, a.shape[2] - 2)
        l, h, r = [a[y, x, q + offset].astype(float) for offset in (-1, 0, 1)]
        valid = (h > c["peak_floor"]) & (h >= l) & (h > r)
        t = c["start"] + dt * (q + 0.5 * (l - r) / np.minimum(l + r - 2 * h, -1e-20))
        dist = abs(t - p[y, x])
        use = valid & (dist < best) & (dist <= c["search_ms"])
        best[use] = dist[use]
        result[y[use], x[use]] = t[use]
    return result


def propose(z, a, b, c, target, lock, mode):
    good, step, bend, _ = inspect(z, a, b, c)
    pl, pt = [estimate(z, b, k, c) for k in (1, 0)]
    paired = np.isfinite(pl) & np.isfinite(pt)
    conflict = paired & (np.abs(pl - pt) > c["tie_ms"])
    guide = np.where(paired, 0.5 * (pl + pt), np.where(np.isfinite(pl), pl, pt))
    missing = ~np.isfinite(z)
    eligible = target & (b > 0) & ~lock & ~conflict
    # A correction requires two independent spatial supports. Do not drag a continuous event.
    repair = (
        paired & (bend | step | ~good) & (abs(z - guide) > c.get("min_change_ms", 0.25))
    )
    need = eligible & ((missing & (mode == "track")) | repair)
    p = snap(a, np.where(need, guide, np.nan), c)
    ok = need & np.isfinite(p) & (abs(p - guide) <= c["search_ms"])
    ok &= missing | (
        (abs(p - guide) < abs(z - guide)) & (abs(p - z) <= c.get("max_repair_ms", 15))
    )
    out = np.where(ok, p, z)
    on_peak, new_step, _, _ = inspect(out, a, b, c)
    # Keep the original pick when snapping would create a new abrupt step.
    return np.where(ok & on_peak & ~(new_step & ~step), p, z), conflict


def finite(x):
    return round(float(x), 5) if np.isfinite(x) else ""


def write_csv(path, head, rows):
    with path.open("x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(head.split())
        w.writerows(rows)


def qc(out, orig, z, a, b, lock, target, c, grid, independent, conflict):
    y, x = grid
    i0, j0 = c["origin_LT"]
    results = {}
    for title, v in [("before", orig), ("after", z)]:
        grid_alert = np.zeros_like(target)
        good, step, bend, stats = inspect(v, a, b, c)
        stats["grid_missing"] = int((target & ~np.isfinite(v) & (b > 0)).sum())
        stats["grid_excluded"] = int((target & (b == 0)).sum())
        stats["grid_jump_pairs_LT"] = []
        for ax, ids in enumerate(grid):
            r = v[np.ix_(y, x)].swapaxes(0, ax)
            blocks = b[np.ix_(y, x)].swapaxes(0, ax)
            # Include all intervening traces in the barrier test.
            whole = b[:, x] if ax == 0 else b[y, :].T
            cuts = np.cumsum(
                np.vstack([np.zeros(whole.shape[1]), whole[1:] != whole[:-1]]), axis=0
            )[ids]
            jump = (
                (abs(np.diff(r, axis=0)) > c["grid_jump_ms"])
                & (blocks[1:] > 0)
                & (np.diff(cuts, axis=0) == 0)
            )
            stats["grid_jump_pairs_LT"].append(int(jump.sum()))
            hit = np.zeros_like(r, bool)
            hit[1:] |= jump
            hit[:-1] |= jump
            grid_alert[np.ix_(y, x)] |= hit.swapaxes(0, ax)
        results[title] = stats
    changed = np.isfinite(z) & (~np.isfinite(orig) | (orig != z))
    results.update(
        changed=int(changed.sum()), added=int((changed & ~np.isfinite(orig)).sum())
    )
    # An independent comparison is possible only with two separately sourced interpretations.
    pl, pt = [estimate(z, b, k, c) for k in (1, 0)]
    method = "separate_picks" if independent is not None else "leave_one_out"
    if independent is not None:
        pl, pt = independent
    ix = np.ix_(y, x)
    error = abs(pl - pt)
    bad = (error > c["tie_ms"]) & (b > 0)
    pair = np.isfinite(error[ix]) & (b[ix] > 0)
    results["ties"] = dict(
        method=method,
        total=int(pair.size),
        paired=int(pair.sum()),
        missing=int((~pair & (b[ix] > 0)).sum()),
        excluded=int((b[ix] == 0).sum()),
        over_limit=int(bad[ix].sum()),
        max_abs_ms=float(error[ix][pair].max()) if pair.any() else None,
    )

    def status(i, j):
        if not b[i, j]:
            return "排除区"
        if not np.isfinite(error[i, j]):
            return "缺少双向支持"
        if bad[i, j]:
            return "超限"
        return "两向拾取差在限内" if independent is not None else "邻道预测差在限内"

    write_csv(
        out / "ties.csv",
        "主测线 联络线 方法 L方向ms T方向ms 绝对差ms 结果 层位ms",
        (
            [
                i + i0,
                j + j0,
                method,
                finite(pl[i, j]),
                finite(pt[i, j]),
                finite(error[i, j]),
                status(i, j),
                finite(z[i, j]),
            ]
            for i in y
            for j in x
        ),
    )
    cross = np.zeros_like(target)
    cross[ix] = True
    write_csv(
        out / "ties_review.csv",
        "主测线 联络线 方法 L方向ms T方向ms 绝对差ms 结果 层位ms",
        (
            [
                i + i0,
                j + j0,
                method,
                finite(pl[i, j]),
                finite(pt[i, j]),
                finite(error[i, j]),
                status(i, j),
                finite(z[i, j]),
            ]
            for i, j in sorted(
                zip(*np.where(cross & (b > 0) & (bad | ~np.isfinite(error)))),
                key=lambda q: -error[q] if np.isfinite(error[q]) else np.inf,
            )
        ),
    )
    flags = {
        "网格突变": grid_alert,
        "缺层位": target & ~np.isfinite(z),
        "偏离黑峰": np.isfinite(z) & ~good,
        "相邻突变": step,
        "局部反转": bend,
        "两向预测冲突": conflict & target,
        "交点超限": cross & bad,
        "交点缺证": cross & ~np.isfinite(error),
    }
    review = (b > 0) & np.logical_or.reduce(list(flags.values()))
    results["review_points"] = int(review.sum())
    write_csv(
        out / "review.csv",
        "主测线 联络线 原值ms 结果ms 锁定 复核原因",
        (
            [
                i + i0,
                j + j0,
                finite(orig[i, j]),
                finite(z[i, j]),
                int(lock[i, j]),
                "|".join(n for n, v in flags.items() if v[i, j]),
            ]
            for i, j in zip(*np.where(review))
        ),
    )
    write_csv(
        out / "changes.csv",
        "主测线 联络线 原值ms 结果ms 变化ms",
        (
            [
                i + i0,
                j + j0,
                finite(orig[i, j]),
                finite(z[i, j]),
                finite(z[i, j] - orig[i, j]),
            ]
            for i, j in zip(*np.where(changed))
        ),
    )
    return results, review


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("audit", "track", "repair"))
    for arg in ("config", "root", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    opt = p.parse_args()
    root = opt.root.resolve(strict=True)
    out = opt.out.resolve()
    require(
        not out.exists() and not out.is_relative_to(root),
        "Use a NEW output folder outside the survey",
    )
    c = json.loads(opt.config.read_text(encoding="utf-8-sig"))
    mode = opt.mode
    shape = tuple(c["shape"])
    require(len(shape) == 3 and min(shape) > 2, "Expected L, T, samples")
    lo, hi = c["samples"]
    require(0 <= lo < hi <= shape[2] and hi - lo >= 5, "Check sample window")
    require(c["black_sign"] in (1, -1) and c["peak_floor"] >= 0, "Check polarity")
    require(
        all(
            np.isfinite(c[k]) and c[k] > 0
            for k in (
                "dt_ms",
                "step_ms",
                "bend_ms",
                "grid_jump_ms",
                "max_gap",
                "search_ms",
            )
        )
        and c["tie_ms"] >= 0,
        "Invalid tolerances",
    )
    c["start"] = c["t0_ms"] + lo * c["dt_ms"]
    volume = source(root, c["amplitude"], shape)
    a = volume[:, :, lo:hi].astype("f") * c["black_sign"]
    grid = lines(c, shape)
    target = np.zeros(shape[:2], bool)
    target[grid[0], :] = True
    target[:, grid[1]] = True

    def array(key):
        return source(root, c[key], shape[:2])

    def field(key):
        h = array(key).astype(float)
        h[h == c[key].get("null", -9999)] = np.nan
        require(not np.isinf(h).any(), "Invalid horizon value")
        return h

    b = array("blocks") if "blocks" in c else np.ones(shape[:2], int)
    require(b.dtype.kind in "ui" and b.min() >= 0, "Use integer fault block IDs")
    require(
        (b > 0).any() and np.isfinite(a[b > 0]).all(), "Mask invalid amplitudes first"
    )
    lock = array("locked") != 0 if "locked" in c else np.zeros_like(target)
    independent = None
    conflict = np.zeros_like(target)
    if "L_picks" in c or "T_picks" in c:
        independent = (field("L_picks"), field("T_picks"))
        u, v = independent
        require(
            not np.array_equal(u, v, equal_nan=True),
            "Two identical grids cannot establish independent closure",
        )
        require(
            np.isfinite(u).any() and np.isfinite(v).any(), "Empty independent picks"
        )
        conflict = np.isfinite(u) & np.isfinite(v) & (abs(u - v) > c["tie_ms"])
        lock = lock | conflict
    out.mkdir(parents=True, exist_ok=False)
    orig = field("horizon")
    require(np.isfinite(orig[b > 0]).any(), "No usable controls")
    z = orig.copy()
    if mode != "audit":
        require(
            "blocks" in c or c.get("single_block_verified") is True,
            "Supply block IDs or verify a single block",
        )
        z, pred_conflict = propose(orig, a, b, c, target, lock, mode)
        conflict |= pred_conflict
        untouched = lock | ~target | (b == 0)
        require(
            np.array_equal(orig[untouched], z[untouched], equal_nan=True),
            "Protected values changed",
        )
    np.save(out / "horizon_ms.npy", z)
    read = np.load(out / "horizon_ms.npy", allow_pickle=False)
    require(np.array_equal(read, z, equal_nan=True), "Output readback failed")
    result, review = qc(
        out, orig, read, a, b, lock, target, c, grid, independent, conflict
    )
    result.update(
        project=c["project"],
        horizon=c["name"],
        mode=mode,
        line_counts_LT=list(map(len, grid)),
        step_LT=c["step_LT"],
        tie_ms=c["tie_ms"],
        config_sha256=digest(opt.config),
    )
    from horizon_view import render

    render(out, c, orig, z, a, b, review)
    (out / "summary.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf8",
    )
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
