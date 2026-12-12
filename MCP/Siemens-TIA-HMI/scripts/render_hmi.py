"""Draw a static layout preview from one or two classic WinCC exports."""
import argparse
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from screen_xml import geometry, read_screen


def color(value, alternate):
    try:
        components = tuple(int(piece) for piece in value.split(","))
        if len(components) == 3 and all(0 <= c <= 255 for c in components):
            return components
    except (AttributeError, ValueError):
        pass
    return alternate


def preview(output, screen, template):
    props, objects = read_screen(screen)
    if template:
        _, behind = read_screen(template)
        objects = behind + objects
    width, height = int(props.get("Width", 800)), int(props.get("Height", 480))
    if not (16 <= width <= 8192 and 16 <= height <= 8192):
        raise ValueError("Screen dimensions are outside the preview range.")
    image = Image.new("RGB", (width, height), color(props.get("BackColor"), (240, 244, 248)))
    draw = ImageDraw.Draw(image)
    for item in objects:
        control = item["properties"]
        left, top, w, h = geometry(control)
        if w <= 0 or h <= 0:
            continue
        bounds = (left, top, left + w, top + h)
        fill = color(control.get("BackColor"), (219, 231, 239))
        edge = color(control.get("BorderColor"), (95, 112, 125))
        if item["kind"] in ("Circle", "Ellipse"):
            draw.ellipse(bounds, fill=fill, outline=edge)
        elif item["kind"] == "Line":
            draw.line(bounds, fill=edge)
        elif control.get("BackFillStyle") != "Transparent":
            draw.rectangle(bounds, fill=fill, outline=edge)
        for label in item["text"][:1]:
            size = min(32, max(12, h // 3))
            try:
                font = ImageFont.truetype("msyh.ttc", size)
            except OSError:
                font = ImageFont.load_default()
            draw.text((left+5, top+(h-size)//2), label[:max(1,w//(size//2))],
                      fill=color(control.get("ForeColor"),(24,40,58)), font=font)
    with Path(output).open("xb") as stream:
        image.save(stream, format="PNG")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output")
    parser.add_argument("screen")
    parser.add_argument("template", nargs="?")
    args = parser.parse_args()
    preview(args.output,args.screen,args.template)
