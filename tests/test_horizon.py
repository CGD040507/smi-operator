"""Regression for the installed SMI horizon module. Usage: python -B test_horizon.py PATH_TO_SKILL"""

import sys, subprocess, json, tempfile
from pathlib import Path
import numpy as np

home = Path(sys.argv[1]).resolve()
config = json.loads(
    (home / "references/horizon-example.json").read_text(encoding="utf-8-sig")
)
with tempfile.TemporaryDirectory() as tmp:
    parent = Path(tmp)
    data = parent / "data"
    data.mkdir()

    def run(mode, name, err=None):
        path = parent / name
        cfg = parent / "run.json"
        cfg.write_text(json.dumps(config), encoding="utf8")
        s = subprocess.run(
            [
                sys.executable,
                "-B",
                home / "scripts/horizon_track.py",
                mode,
                "--config",
                cfg,
                "--root",
                data,
                "--out",
                path,
            ],
            capture_output=True,
            text=True,
            encoding="utf8",
        )
        if err:
            assert s.returncode and err in s.stderr, s.stderr
            return
        assert s.returncode == 0, s.stderr
        return np.load(path / "horizon_ms.npy"), json.loads(
            (path / "summary.json").read_text()
        )

    i, j = np.indices((33, 41))
    blocks = np.where(j < 22, 1, 2).astype("u1")
    blocks[24, 28] = 0
    truth = 680 + 20 * (j >= 22) + 0.125 * i + 0.25 * j
    x = 600 + np.arange(101) * 2 - truth[..., None]
    a = np.exp(-0.5 * (x / 2.4) ** 2) + 0.85 * np.exp(-0.5 * ((x - 12) / 2.4) ** 2)
    a[16, 32] = 0
    lock = np.zeros_like(blocks)
    lock[16, 4] = 1
    mask = (i % 4 == 0) | (j % 4 == 0)
    z = np.where(mask, truth, -9999)
    z[16, 12] += 12
    z[16, 4] += 12
    z[16, 32] += 12
    z[24, 28] += 12
    z[12, 20] = -9999

    def save(name, v):
        np.save(data / (name + ".npy"), v)

    save("amplitude", a.astype("<f4"))
    save("blocks", blocks)
    save("locked", lock)
    save("picks", z.astype("<f4"))
    v, report = run("audit", "audit")
    assert report["ties"]["method"] == "leave_one_out" and report["changed"] == 0
    assert report["ties"]["total"] == 99 and report["ties"]["missing"] > 0
    r, res = run("repair", "repair")
    assert abs(r[16, 12] - truth[16, 12]) < 0.1 and np.isnan(r[12, 20])
    assert all(r[t] == z[t] for t in [(16, 4), (16, 32), (24, 28)])
    assert np.nanmax(abs(r[:, 21:24] - truth[:, 21:24])) < 0.1
    assert np.array_equal(np.isnan(r), z == -9999)
    print(
        "PASS: audit, missed-cycle repair, locked seeds, excluded traces, dead traces, fault throw"
    )
    init = np.where(j % 4 == 0, truth, -9999)
    save("picks", init.astype("<f4"))
    v, res = run("track", "track")
    assert res["added"] > 200 and np.isnan(v[1, 1]) and np.isnan(v[16, 21])
    assert np.nanmax(abs(v - truth)) < 0.1
    print(
        "PASS: 4x4 with T controls, no extrapolation across fault. Added", res["added"]
    )
    u = np.where(i % 4 == 0, truth, -9999)
    u[12, 16] += 6
    for key, arr in [("L_picks", u), ("T_picks", init)]:
        save(key, arr.astype("<f4"))
        config[key] = {"path": key + ".npy", "dtype": "<f4"}
    config["black_sign"] = -1
    save("amplitude", -a.astype("<f4"))
    v, res = run("track", "independent")
    assert (
        res["ties"]["method"] == "separate_picks"
        and res["ties"]["over_limit"] == 1
        and res["ties"]["max_abs_ms"] == 6
    )
    assert res["added"] > 200 and res["ties"]["excluded"] == 1
    print(
        "PASS: inverted black polarity, independent crossing discrepancy 6 ms detected"
    )
    run("audit", "audit", "NEW output")
    run("audit", "data/out", "NEW output")
    save("L_picks", init.astype("<f4"))
    run("track", "same", "identical grids")
    del config["T_picks"], config["L_picks"], config["blocks"]
    run("track", "no_blocks", "Supply block IDs")
    print(
        "PASS: existing output, source directory, duplicate grids and missing block controls rejected"
    )
