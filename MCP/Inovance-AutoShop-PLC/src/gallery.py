"""Render the source screen geometry into InoTouchPad user-library BMPs."""

import json
import os
from pathlib import Path

from . import core as c
from .h5u import inputs
from .migration import directory, dump, write


def gallery(folder):
    from PIL import Image, ImageDraw, ImageFont

    get = inputs(folder)
    screens = json.loads(get("03-screens.json"))
    c.need(0 < len(screens) <= 12, "SCREEN_COUNT")
    token, out = directory()
    data = []
    for i, s in enumerate(screens, 1):
        w, h = int(s["width"]), int(s["height"])
        c.need(320 <= w <= 1920 and 200 <= h <= 1200, "RESOLUTION")
        img = Image.new("RGB", (w, h), "#e6edf3")
        draw = ImageDraw.Draw(img)

        def label(rect, t, size, color):
            for k in range(size, 8, -1):
                f = ImageFont.truetype(
                    str(Path(os.environ["SystemRoot"]) / "Fonts" / "msyh.ttc"), k
                )
                if draw.textlength(t, font=f) <= rect[2] - rect[0] - 6:
                    break
            draw.text(
                ((rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2),
                t,
                fill=color,
                font=f,
                anchor="mm",
            )

        label(
            (0, 0, w, 52),
            "湿度工装  /  " + s["name"] + "     ·     离线组态图",
            22,
            "#14324e",
        )
        rects = []
        for v in s["items"]:
            p = v["properties"]
            x, y, dx, dy = [
                int(p.get(k, 0)) for k in ("Left", "Top", "Width", "Height")
            ]
            rect = (x, y, x + dx - 1, y + dy - 1)
            title = next(iter(v["texts"]), v["name"])
            if v["kind"] == "Circle":
                draw.ellipse(rect, fill="#7a8692", outline="white", width=3)
            else:
                btn = v["kind"] == "Button"
                if btn or v["kind"] == "IOField":
                    bg = (
                        "#b43e37"
                        if "停止" in title
                        else "#116b68"
                        if title in ("首页", "上下料模式", "点动模式")
                        else "#274761"
                    )
                    draw.rounded_rectangle(
                        rect,
                        radius=min(9, dx // 4, dy // 4),
                        fill=bg if btn else "white",
                        outline="#9db0bf",
                    )
                if v["kind"] == "IOField":
                    title = "—"
                label(
                    rect,
                    title,
                    min(26, max(10, dy // 2)),
                    "white" if btn else "#12334d",
                )
            rects.append(
                dict(
                    id=v["id"],
                    kind=v["kind"],
                    label=title,
                    xywh=[x, y, dx, dy],
                    events=v["actions"],
                    links=v["links"],
                )
            )
        file = f"{i:02d}_{w}x{h}.bmp"
        img.save(out / file)
        with Image.open(out / file) as test:
            c.need(test.size == (w, h) and test.format == "BMP", "BMP_VERIFY")
        data.append(
            dict(
                file=file,
                screen=s["name"],
                source=s["source"],
                widgets=rects,
                sha256=c.digest((out / file).read_bytes()),
            )
        )
    write(out / "controls.json", dump(data))
    return dict(
        directory=token,
        status="STATIC_GALLERY",
        screens=len(data),
        controls=sum(len(x["widgets"]) for x in data),
        native_project=False,
    )
