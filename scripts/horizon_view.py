"""Time maps on a shared scale and section overlays, with gaps left unpainted."""

from PIL import Image, ImageDraw
from fault_review import font
import numpy as np


def render(out, c, orig, z, a, b, review):
    values = np.r_[orig[np.isfinite(orig) & (b > 0)], z[np.isfinite(z) & (b > 0)]]
    lo, hi = c.get("display_ms", np.percentile(values, [0.5, 99.5]))
    hi = max(hi, lo + 1)
    n, m = z.shape
    i0, j0 = c["origin_LT"]
    title = c["project"] + "   /   " + c["name"]
    canvas = Image.new("RGB", (1690, 820), "white")
    dr = ImageDraw.Draw(canvas)
    dr.text((38, 20), title + "     |     L ↑   T →     |     ms", "#143553", font(27))

    def rgb(v):
        x = np.clip((v - lo) / (hi - lo), 0, 1)
        return (
            255 * np.clip(1.5 - abs(4 * x[..., None] - np.array([3, 2, 1])), 0, 1)
        ).astype("uint8")

    for k, (h, label) in enumerate(
        [(orig, "Input"), (z, "Result"), (z, "Review points")]
    ):
        x = 78 + 552 * k
        pixels = rgb(np.nan_to_num(h, nan=lo))
        pixels[~np.isfinite(h)] = [237, 239, 242]
        pixels[b == 0] = [158, 162, 167]
        if k == 2:
            pixels[:] = pixels * 0.22 + 187
            pixels[review] = [164, 12, 62]
        canvas.paste(
            Image.fromarray(pixels[::-1]).resize(
                (480, 538),
                Image.Resampling.BOX if m > 480 else Image.Resampling.NEAREST,
            ),
            (x, 118),
        )
        dr.text((x, 75), label, "#183450", font(23))
        for i in np.linspace(0, n - 1, 6, dtype=int):
            dr.text(
                (x - 5, 118 + 538 * (1 - (i + 0.5) / n)),
                f"L{i0+i}",
                anchor="rm",
                font=font(15),
                fill="black",
            )
        for j in np.linspace(0, m - 1, 6, dtype=int):
            dr.text(
                (x + 480 * (j + 0.5) / m, 669),
                f"T{j0+j}",
                anchor="ma",
                font=font(15),
                fill="black",
            )
    canvas.paste(
        Image.fromarray(rgb(np.linspace(lo, hi, 930)[None, :])).resize((930, 20)),
        (78, 715),
    )
    for k, t in enumerate(np.linspace(lo, hi, 7)):
        dr.text(
            (78 + k * 155, 745), f"{t:.1f}", fill="black", font=font(17), anchor="ma"
        )
    dr.text((1090, 710), "Gray = missing or excluded", "#45566c", font(19))
    dr.text((1090, 747), "Crimson = check section or tie", "#a40c3e", font(19))
    canvas.save(out / "maps.png")
    for section in dict.fromkeys(c.get("sections", [])):
        axis = section[0]
        line = int(section[1:])
        q = "LT".index(axis)
        k = line - c["origin_LT"][q]
        require_line = 0 <= k < z.shape[q]
        if not require_line:
            raise ValueError("Section outside survey")

        def row(v):
            return v[k] if q == 0 else v[:, k]

        mat = np.nan_to_num(row(a).T)
        v = np.clip(mat / max(1e-12, np.percentile(abs(mat), 96)), -1.0, 1.0)
        pixels = np.stack(
            [245 - 239 * np.maximum(v, 0), 245 - 239 * abs(v), 245 - 239 * abs(v)], -1
        )
        im = Image.new("RGB", (1640, 680), "white")
        dr = ImageDraw.Draw(im)
        im.paste(
            Image.fromarray(pixels.astype("uint8")).resize((1460, 484)), (110, 112)
        )
        dr.text(
            (28, 18),
            title + "     " + section + "    |    black = target peak     |    ms",
            "#143553",
            font(24),
        )

        def x(j):
            return 110 + 1460 * (j + 0.5) / v.shape[1]

        def y(t):
            return 112 + 484 * ((t - c["start"]) / c["dt_ms"] + 0.5) / v.shape[0]

        for j in np.linspace(0, v.shape[1] - 1, min(11, v.shape[1]), dtype=int):
            dr.text(
                (x(j), 95),
                "LT"[1 - q] + str(c["origin_LT"][1 - q] + j),
                "black",
                font(17),
                anchor="ms",
            )
        for i in np.linspace(0, v.shape[0] - 1, 9, dtype=int):
            t = c["start"] + i * c["dt_ms"]
            dr.text((98, y(t)), f"{t:g}", "black", font(16), anchor="rm")
        for idx, (h, color, label) in enumerate(
            [(orig, "#00ccff", "Input"), (z, "#20ff54", "Result")]
        ):
            dr.text(
                (110 + idx * 260, 616),
                label,
                color,
                font(23),
                stroke_width=1,
                stroke_fill="#16304d",
            )
            for j, t in enumerate(row(h)):
                if row(b)[j] and np.isfinite(t) and 112 <= y(t) < 596:
                    dr.line((x(j) - 1.3, y(t), x(j) + 1.3, y(t)), color, width=3)
        im.save(out / f"{axis}{line}.png")
