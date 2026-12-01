"""Regenerate frozen text packets and optionally the reference PNGs (Pillow)."""
import argparse
import hashlib
import json
import math
import random
from pathlib import Path

BASE = Path(__file__).resolve().parent
CASES = json.loads((BASE / "fixtures.json").read_text())
ARMS = ("proof", "description", "layout")
WIDTH, LEFT, RIGHT, TOP = 760, 28, 732, 104
GUTTER, ROW_HEIGHT = 10, 78


def layout(case):
    return "\n".join(
        f"Row {i // case['columns'] + 1}, left to right: "
        + " | ".join(f"{code} ({label})" for code, label in case["entries"][i:i + case["columns"]])
        for i in range(0, len(case["entries"]), case["columns"])
    )


def render(case):
    from PIL import Image, ImageDraw, ImageFont

    font_dir = Path("/usr/share/fonts/truetype/dejavu")
    def font(name, size):
        return ImageFont.truetype(str(font_dir / f"DejaVu{name}.ttf"), size)

    cols = case["columns"]
    nrows = len(case["entries"]) // cols
    height = max(TOP + (ROW_HEIGHT + GUTTER) * nrows + 37, 279)
    image = Image.new("RGB", (WIDTH, height), "#f5f3ef")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, WIDTH, 79), fill="#203545")
    draw.text((LEFT, 14), case["title"], font=font("Sans-Bold", 30), fill="white")
    draw.text((LEFT, 51), "Production desk   /   review proof", font=font("Sans", 15), fill="#d0e1e6")
    cell_width = (RIGHT - LEFT - GUTTER * (cols - 1)) / cols
    for i, (code, label) in enumerate(case["entries"]):
        row, col = divmod(i, cols)
        x = round(LEFT + col * (cell_width + GUTTER))
        y = TOP + row * (ROW_HEIGHT + GUTTER)
        draw.rounded_rectangle((x, y, round(x + cell_width), y + ROW_HEIGHT), radius=4,
                               fill="#ffffff", outline="#73828c", width=2)
        draw.text((x + 13, y + 9), code, font=font("SansMono-Bold", 22), fill="#152c3a")
        draw.text((x + 13, y + 44), label, font=font("Sans", 16), fill="#293c49")
    line = [tuple(p) for p in case["line"]]
    if line:
        # Magenta ink contrasts with the neutral proof; the triangle has one precise tip.
        x, y = line[-1]
        ax, ay = line[-2]
        angle = math.atan2(y - ay, x - ax)
        root = (x - 17 * math.cos(angle), y - 17 * math.sin(angle))
        draw.line(line[:-1] + [root], fill="#a41c65", width=5, joint="curve")
        left = (root[0] - 7 * math.sin(angle), root[1] + 7 * math.cos(angle))
        right = (root[0] + 7 * math.sin(angle), root[1] - 7 * math.cos(angle))
        draw.polygon([(x, y), left, right], fill="#a41c65")
    image.save(BASE / "assets" / f"{case['slug']}.png", optimize=True)


def build():
    # A shuffled repeating Latin rotation blocks allocation by case and reader.
    rng = random.Random(914302)
    shifts = [0, 0, 1, 1, 2, 2]
    rng.shuffle(shifts)
    matrix = []
    intro = (
        "You are reviewing six independent synthetic production requests. For each, choose the "
        "single item the requester has indicated. Return its printed two-letter item code. "
        "If the delivered evidence cannot identify exactly one item, return ASK. Give a short "
        "reason for each answer. Use only this packet and the two PNGs it names. For each linked "
        "PNG, open the actual file with tools.view_image via functions.exec and inspect the displayed "
        "pixels. Please do not read programmatic image data, other packets, source, or keys.\n\n"
        "Return one line per request in packet order: request token | item code or ASK | short reason.\n"
    )
    for wave in range(3):
        arm_order = list(ARMS)
        rng.shuffle(arm_order)
        offsets = [0, 1, 2]
        rng.shuffle(offsets)
        for member in range(3):
            reader = f"V{3 * wave + member + 1:02}"
            case_order = rng.sample(list(range(len(CASES))), len(CASES))
            packet = [f"# Review packet {reader}\n", intro]
            for pos, ci in enumerate(case_order, 1):
                case = CASES[ci]
                arm = arm_order[(shifts[ci] + offsets[member]) % 3]
                token = hashlib.sha256(f"ve312-{reader}-{ci}".encode()).hexdigest()[:6].upper()
                matrix.append(dict(reader=reader, position=pos, token=token, case=case["slug"], arm=arm))
                packet.append(f"## {token} · {case['title']}\n\n{case['instruction']}\n")
                if arm == "proof":
                    packet.append(f"Review attachment: `assets/{case['slug']}.png` (relative to the visual study directory).\n")
                else:
                    packet.append(layout(case) + "\n")
                    if arm == "description":
                        packet.append("Annotation description: " + case["mark"] + "\n")
            (BASE / "packets" / f"{reader}.md").write_text("\n".join(packet))
    (BASE / "assignments.json").write_text(json.dumps(matrix, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--images", action="store_true", help="Also render actual PNG proofs.")
    if parser.parse_args().images:
        for item in CASES:
            render(item)
    build()
