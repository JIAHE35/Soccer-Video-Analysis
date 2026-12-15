"""Export the public V1.0 benchmark artifacts without video or coaching data."""

import argparse
import csv
import hashlib
import json
from math import dist
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def positions(folder):
    with (folder / "positions.csv").open(newline="") as stream:
        return list(csv.DictReader(stream))


def compare_shot(base, destination):
    checks = read(ROOT / "config/v10_spot_checks.json")
    results = read(ROOT / "config/v10_comparison.json")["replacement"]
    start = checks["shot_start"]
    reference = dict(enumerate(checks["shot"], start))
    current = positions(base / "replacement")
    previous = positions(base / "control/replacement/v09")
    rows = []
    for version, records in (("v09", previous), ("v10", current)):
        balls = {int(r["frame"]): r for r in records if r["role"] == "ball"}
        counts = dict(checked=len(reference), detected_hits=0, predicted_hits=0, off_target=0, missing=0)
        for frame, point in reference.items():
            row = balls.get(frame)
            check = dict(
                frame=frame,
                seconds=round(frame / 30, 4),
                version=version,
                reference_x=point[0],
                reference_y=point[1],
                state="missing",
                x="",
                y="",
                error_px="",
                result="missing",
            )
            if row:
                center = [float(row[k]) for k in ("anchor_x", "anchor_y")]
                error = dist(point, center)
                state = row["ball_state"]
                outcome = state + "_hits" if error <= checks["tolerance_px"] else "off_target"
                check.update(
                    state=state, x=center[0], y=center[1], error_px=round(error, 2), result=outcome
                )
            counts[check["result"]] += 1
            rows.append(check)
        if counts != results[version]["shot"]:
            raise ValueError(f"Shot check differs from published results for {version}")
    with (destination / "shot-check.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    draw_review(destination, rows, current, results, checks["tolerance_px"])


def draw_review(destination, rows, current, results, tolerance):
    """Illustrate the published 20-frame interval and the board at 6.0 seconds."""
    colors = {
        "missing": "#384860",
        "detected_hits": "#48dfbd",
        "predicted_hits": "#ffc95f",
        "off_target": "#ff817d",
    }
    old, new = (results[k]["shot"] for k in ("v09", "v10"))
    n = new["checked"]
    if n != 20 or old["checked"] != n or rows[0]["frame"] != 168:
        raise ValueError("The published graphic covers frames 168 to 187")
    hits = new["detected_hits"] + new["predicted_hits"]
    svg = [
        f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 466" width="1200" height="466"
 role="img" aria-labelledby="title desc">
<title id="title">PitchInsight | Right-wing cutback</title>
<desc id="desc">Team positions and the ball at six seconds. V0.9 missed {old["missing"]} of {n} frames. V1.0 had {new["detected_hits"]} direct hits, {new["predicted_hits"]} estimated hits and {new["off_target"]} outside tolerance.</desc>
<rect width="1200" height="466" rx="20" fill="#0d1a30"/>
<g font-family="Arial, Helvetica, sans-serif" fill="#f6f9ff">
<text x="36" y="46" font-size="17" font-weight="bold" letter-spacing="2.3" fill="#83baff">PITCHINSIGHT    /    V1.0</text>
<text x="36" y="91" font-size="34" font-weight="bold">Right-wing cutback</text>
<text x="566" y="87" text-anchor="end" font-size="20" fill="#d5def1">6.00 s</text>
<g transform="translate(36 119) scale(.89)">
<rect width="600" height="336" rx="14" fill="#095549"/>
<path stroke="#0c6252" stroke-width="75" d="M112.5 0v336 M262.5 0v336 M412.5 0v336 M562.5 0v336"/>
<path fill="none" stroke="#aed9cd" stroke-width="2" d="M0 36H600 M17.76 36V267H582.24V36 M171.76 36V113H428.24V36 M248.76 36V10H351.24V36 M197.62 267A128.1 128.1 0 0 0 402.38 267"/>
<circle cx="300" cy="190" r="3.5" fill="#cbe9d9"/>"""
    ]
    palette = {"team_a": "#ff6467", "team_b": "#56d6ff", "ball": "#ffdf63"}
    for row in current:
        if row["frame"] != "180" or row["homography_valid"] != "true" or row["role"] not in palette:
            continue
        x = 300 + (float(row["pitch_y"]) - 34) * 14
        y = 36 + (105 - float(row["pitch_x"])) * 14
        radius = 8 if row["role"] == "ball" else 10
        color = palette[row["role"]]
        svg.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{radius}" fill="{color}" stroke="white" stroke-width="2"/>'
        )
    svg.append(f"""</g>
<g font-size="17" fill="#cbd8ed">
<circle cx="45" cy="440" r="7" fill="#ff6467"/><text x="61" y="446">Team A</text>
<circle cx="168" cy="440" r="7" fill="#56d6ff"/><text x="184" y="446">Team B</text>
<circle cx="290" cy="440" r="7" fill="#ffdf63"/><text x="306" y="446">Ball</text>
<text x="570" y="446" text-anchor="end">Ground projection</text>
</g>
<path stroke="#32415b" d="M600 32V434"/>
<text x="634" y="46" font-size="17" letter-spacing="2" font-weight="bold" fill="#83baff">SHOT REVIEW    /    5.60–6.23 s</text>
<text x="634" y="120" font-size="62" font-weight="bold">{hits} / {n}</text>
<text x="634" y="155" font-size="21" fill="#cbd8ed">frames within {tolerance} px of the marked ball center</text>
<g font-size="19" font-weight="bold">
<text x="634" y="219">V0.9</text><text x="634" y="279">V1.0</text>
</g>""")
    for index, row in enumerate(rows):
        x, y = 704 + (index % n) * 23, 194 + (index // n) * 60
        color = colors[row["result"]]
        svg.append(f'<rect x="{x}" y="{y}" width="19" height="36" rx="4" fill="{color}"/>')
    for i, (key, label) in enumerate(
        (
            ("detected_hits", f"{new['detected_hits']} direct hits"),
            ("predicted_hits", f"{new['predicted_hits']} estimated hits"),
            ("off_target", f"{new['off_target']} outside tolerance"),
            ("missing", "No output"),
        )
    ):
        x, y = 634 + (i % 2) * 276, 346 + (i // 2) * 35
        svg.append(
            f'<rect x="{x}" y="{y - 14}" width="15" height="15" rx="3" fill="{colors[key]}"/>'
            f'<text x="{x + 25}" y="{y}" font-size="19">{label}</text>'
        )
    svg.append("""<text x="634" y="442" font-size="17" fill="#b7c6df">One mark per frame. Sample from one development clip.</text>
</g></svg>""")
    (destination / "shot-review.svg").write_text("\n".join(svg) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT / "outputs/v10")
    parser.add_argument("--destination", type=Path, default=ROOT / "docs/results/v1.0")
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=True)
    for name, label in (("original", "free-kick"), ("replacement", "cutback")):
        source = args.root / name
        expected = read(ROOT / f"config/v10_{name}.json")["sha256"]
        for key in ("calibration.json", "positions.csv"):
            if hashlib.sha256((source / key).read_bytes()).hexdigest() != expected[key]:
                raise ValueError(f"Changed input for {name}: {key}")
        shutil.copyfile(source / "calibration.json", args.destination / f"{label}-calibration.json")
        shutil.copyfile(source / "v07_team_heatmaps.png", args.destination / f"{label}-heatmaps.png")
    compare_shot(args.root, args.destination)


if __name__ == "__main__":
    main()
