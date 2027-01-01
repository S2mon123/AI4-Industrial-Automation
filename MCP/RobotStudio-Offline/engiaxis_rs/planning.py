"""Editable single-line vector strokes. No ABB simulation is performed here."""

import math
import re
from pathlib import Path

GLYPHS = {
    "E": [[(0.7, 1), (0, 1), (0, 0), (0.7, 0)], [(0, 0.5), (0.55, 0.5)]],
    "n": [[(0, 0), (0, 0.65), (0, 0.45), (0.2, 0.65), (0.4, 0.65), (0.55, 0.45), (0.55, 0)]],
    "g": [
        [
            (0.55, 0.55),
            (0.4, 0.65),
            (0.15, 0.65),
            (0, 0.45),
            (0, 0.15),
            (0.15, 0),
            (0.4, 0),
            (0.55, 0.2),
        ],
        [(0.55, 0.65), (0.55, -0.2), (0.4, -0.35), (0.1, -0.35)],
    ],
    "i": [[(0.2, 0), (0.2, 0.65)], [(0.15, 0.9), (0.25, 0.9)]],
    "A": [[(0, 0), (0.35, 1), (0.7, 0)], [(0.16, 0.45), (0.54, 0.45)]],
    "x": [[(0, 0.65), (0.55, 0)], [(0, 0), (0.55, 0.65)]],
    "s": [
        [
            (0.55, 0.55),
            (0.4, 0.65),
            (0.15, 0.65),
            (0, 0.5),
            (0.15, 0.35),
            (0.4, 0.3),
            (0.55, 0.15),
            (0.4, 0),
            (0.15, 0),
            (0, 0.1),
        ]
    ],
}


def finite(value, name, lower, upper):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or not lower <= value <= upper
    ):
        raise ValueError(f"{name} must be finite in [{lower}, {upper}]")
    return float(value)


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,30}", value):
        raise ValueError(
            "RAPID identifier must contain 1-31 ASCII letters/digits/underscore and begin with a letter"
        )
    return value


def validate(plan):
    if not isinstance(plan, dict):
        raise ValueError("plan must be an object")
    identifier(plan["name"])
    points = plan["points"]
    if not isinstance(points, list) or not 2 <= len(points) <= 5000:
        raise ValueError("2-5000 points required")
    q = plan["quaternion_wxyz"]
    if not isinstance(q, list) or len(q) != 4:
        raise ValueError("quaternion_wxyz must have four components")
    for x in q:
        finite(x, "quaternion", -1, 1)
    if abs(sum(x * x for x in q) - 1) > 1e-6:
        raise ValueError("quaternion must be normalized")
    for point in points:
        if set(point) != {"xyz_mm", "pen_down", "motion"}:
            raise ValueError("each point requires xyz_mm, pen_down and motion")
        if not isinstance(point["xyz_mm"], list) or len(point["xyz_mm"]) != 3:
            raise ValueError("xyz_mm must have three coordinates")
        for x in point["xyz_mm"]:
            finite(x, "xyz_mm", -10000, 10000)
        if not isinstance(point["pen_down"], bool) or point["motion"] not in ("MoveL", "MoveJ"):
            raise ValueError("invalid pen_down/motion")
    finite(plan["speed_mm_s"], "speed_mm_s", 1, 500)
    return plan


def text_plan(
    text="EngiAxis", height_mm=60, lift_mm=20, spacing_mm=18, speed_mm_s=50, name="EAWrite"
):
    identifier(name)
    finite(height_mm, "height_mm", 5, 300)
    finite(lift_mm, "lift_mm", 2, 200)
    finite(spacing_mm, "spacing_mm", 1, 200)
    finite(speed_mm_s, "speed_mm_s", 1, 500)
    if not isinstance(text, str) or not 1 <= len(text) <= 40 or any(c not in GLYPHS for c in text):
        raise ValueError("Unsupported glyph; supported characters: E n g i A x s")
    points = []
    strokes = []
    cursor = 0
    for character in text:
        for stroke in GLYPHS[character]:
            xy = [[round(cursor + x * height_mm, 6), round(y * height_mm, 6)] for x, y in stroke]
            strokes.append(dict(character=character, xy_mm=xy))
            points.append(dict(xyz_mm=xy[0] + [lift_mm], pen_down=False, motion="MoveL"))
            points.append(dict(xyz_mm=xy[0] + [0.0], pen_down=False, motion="MoveL"))
            points.extend(dict(xyz_mm=p + [0.0], pen_down=True, motion="MoveL") for p in xy[1:])
            points.append(dict(xyz_mm=xy[-1] + [lift_mm], pen_down=False, motion="MoveL"))
        width = max(p[0] for stroke in GLYPHS[character] for p in stroke)
        cursor += width * height_mm + spacing_mm
    points.append(dict(xyz_mm=points[0]["xyz_mm"][:], pen_down=False, motion="MoveL"))
    points[0]["motion"] = "MoveJ"
    return validate(
        dict(
            schema_version=1,
            name=name,
            text=text,
            units="mm",
            frame="workobject",
            quaternion_wxyz=[0, 1, 0, 0],
            speed_mm_s=speed_mm_s,
            points=points,
            strokes=strokes,
            validation=dict(
                geometric_only=True, abb_compiled=False, reachability="NOT RUN", collision="NOT RUN"
            ),
        )
    )


def rapid_draft(plan, tool="EAPen", workobject="EABoard"):
    validate(plan)
    identifier(tool)
    identifier(workobject)
    name = plan["name"]
    q = ",".join(format(v, ".9g") for v in plan["quaternion_wxyz"])
    speed = format(plan["speed_mm_s"], ".9g")
    lines = [
        f"MODULE {name}",
        "! OFFLINE DRAFT: not compiled, not synchronized, not collision verified.",
        "! Tool/workobject declarations and robot configurations must be verified in RobotStudio.",
        f"CONST speeddata EASpeed := [{speed},100,100,100];",
    ]
    for i, point in enumerate(plan["points"]):
        xyz = ",".join(format(v, ".9g") for v in point["xyz_mm"])
        lines.append(
            f"CONST robtarget eaP{i:04d} := [[{xyz}],[{q}],[0,0,0,0],[9E9,9E9,9E9,9E9,9E9,9E9]];"
        )
    lines.append("PROC WritePath()")
    for i, point in enumerate(plan["points"]):
        lines.extend(
            [
                f"! segment={'write' if point['pen_down'] else 'travel'}",
                f"{point['motion']} eaP{i:04d},EASpeed,fine,{tool}\\WObj:={workobject};",
            ]
        )
    lines.extend(["ENDPROC", "ENDMODULE"])
    return "\n".join(lines) + "\n"


def inside(workspace, relative):
    if (
        not isinstance(relative, str)
        or not relative
        or ":" in relative
        or Path(relative).is_absolute()
    ):
        raise ValueError("Path must be relative to the workspace")
    root = Path(workspace).resolve()
    path = (root / relative).resolve()
    if path == root or root not in path.parents:
        raise ValueError("Path escapes workspace")
    return path
