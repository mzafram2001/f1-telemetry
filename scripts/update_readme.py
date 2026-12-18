import json
import re
from datetime import datetime
from pathlib import Path, PurePosixPath

from meta_utils import ASSETS_BASE_URL

DATA_DIR = Path("data")
README_PATH = Path("README.md")

COMPOUND_SHORT = {
    "SOFT": "S",
    "MEDIUM": "M",
    "HARD": "H",
    "INTERMEDIATE": "INT",
    "WET": "WET",
}


def format_lap_time(seconds):
    if seconds is None:
        return "—"
    mins = int(seconds // 60)
    rem = seconds % 60
    return f"{mins}:{rem:06.3f}" if mins > 0 else f"{rem:.3f}s"


def format_strategy(stints):
    if not stints:
        return "—"
    valid = [
        s for s in stints
        if s.get("Compound")
        and (
            s.get("Lap_Start") is None
            or s.get("Lap_End") is None
            or s["Lap_End"] >= s["Lap_Start"]
        )
    ]
    labels = [COMPOUND_SHORT.get(s["Compound"].upper(), s["Compound"]) for s in valid]
    return " → ".join(labels) if labels else "—"


def format_position(driver, winner_laps=0):
    pos = driver.get("Finish_Position")
    pos_str = f"P{pos}" if pos is not None else "—"
    status_low = (driver.get("Status") or "").strip().lower()

    if not status_low or status_low in ("finished", "unknown"):
        return pos_str

    if status_low == "lapped" or status_low.startswith("+"):
        laps_done = driver.get("Laps_Completed")
        if winner_laps and laps_done is not None and winner_laps > laps_done:
            return f"{pos_str} *(+{winner_laps - laps_done}L)*"
        match = re.search(r"\+(\d+)", status_low)
        if match:
            return f"{pos_str} *(+{match.group(1)}L)*"
        return pos_str

    if (
        any(k in status_low for k in ("did not start", "withdrew", "injured", "illness"))
        or status_low in ("dns", "wd")
    ):
        return f"{pos_str} *(DNS)*" if pos is not None else "*(DNS)*"

    if "disqualified" in status_low or status_low == "dsq":
        return f"{pos_str} *(DSQ)*" if pos is not None else "*(DSQ)*"
    if "did not qualify" in status_low or status_low == "dnq":
        return f"{pos_str} *(DNQ)*" if pos is not None else "*(DNQ)*"
    if "not classified" in status_low or status_low == "nc":
        return f"{pos_str} *(NC)*" if pos is not None else "*(NC)*"

    return f"{pos_str} *(DNF)*" if pos is not None else "*(DNF)*"


def build_circuit_img(circuit_svg, width=56, height=40):
    """Genera el HTML del circuito adaptado a modo claro/oscuro usando ASSETS_BASE_URL."""
    if not circuit_svg:
        return ""

    norm_path = PurePosixPath(circuit_svg.replace("\\", "/").lstrip("/"))
    filename = norm_path.name
    parent = norm_path.parent

    # Si Svg_Path ya incluye black-outline o white-outline, subimos un nivel
    if parent.name in ("black-outline", "white-outline"):
        base_dir = parent.parent
    else:
        base_dir = parent

    base_url = ASSETS_BASE_URL.rstrip("/")
    black_rel = (base_dir / "black-outline" / filename).as_posix()
    white_rel = (base_dir / "white-outline" / filename).as_posix()

    black_url = f"{base_url}/{black_rel}"
    white_url = f"{base_url}/{white_rel}"

    return (
        f" <picture>"
        f"<source media='(prefers-color-scheme: dark)' srcset='{white_url}'>"
        f"<source media='(prefers-color-scheme: light)' srcset='{black_url}'>"
        f"<img src='{black_url}' width='{width}' height='{height}' align='center'>"
        f"</picture>"
    )


def get_latest_race_file():
    """Devuelve la ruta al race.json más reciente de todo el repositorio."""
    seasons = sorted(
        [d for d in DATA_DIR.iterdir() if d.is_dir() and d.name.isdigit()],
        key=lambda p: int(p.name),
        reverse=True,
    )
    for season_dir in seasons:
        rounds = sorted(
            [d for d in season_dir.iterdir() if d.is_dir() and d.name.startswith("round_")],
            reverse=True,
        )
        for r_dir in rounds:
            race_file = r_dir / "race.json"
            if race_file.exists():
                return race_file
    return None


def generate_race_markdown(race_json_path):
    with race_json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data.get("Meta", {})
    weather = data.get("Weather", {})
    drivers = data.get("Drivers", [])
    season = meta.get("Season", "N/A")
    race_id = meta.get("Race_Id", 0)
    event_name = meta.get("Event_Name") or ""
    circuit = meta.get("Circuit") or {}
    circuit_svg = circuit.get("Svg_Path")

    winner_laps = max((d.get("Laps_Completed") or 0 for d in drivers), default=0)

    event_suffix = f" · {event_name}" if event_name else ""
    circuit_img = build_circuit_img(circuit_svg, width=56, height=40)

    # Línea de meteorología
    weather_parts = []
    if weather.get("Air_Temp_Avg") is not None:
        weather_parts.append(f"🌡️ Air {weather['Air_Temp_Avg']:.1f}°C")
    if weather.get("Track_Temp_Avg") is not None:
        weather_parts.append(f"🛣️ Track {weather['Track_Temp_Avg']:.1f}°C")
    if weather.get("Humidity_Avg") is not None:
        weather_parts.append(f"💧 {weather['Humidity_Avg']:.0f}%")
    if weather.get("Rainfall") is not None:
        weather_parts.append("🌧️ Wet" if weather["Rainfall"] else "☀️ Dry")
    weather_line = f"> {' · '.join(weather_parts)}" if weather_parts else ""

    md = [
        "<details open>",
        f"<summary><b>🏎️ {season} Season — Round {race_id:02d}{event_suffix} (Race)</b>{circuit_img}</summary>",
        "",
    ]

    if weather_line:
        md.extend([weather_line, ""])

    md.extend([
        "#### 👤 Race Telemetry — Drivers",
        "",
        "| Pos | Driver | Fastest lap | Avg pace | Top speed | Stops | Strategy |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
    ])

    for d in drivers:
        pos_str = format_position(d, winner_laps)

        d_code = (d.get("Driver_Code") or "unk").lower()
        t_code = (d.get("Team_Code") or "unk").lower()
        driver_url = f"{ASSETS_BASE_URL}/src/drivers/{d_code}-{t_code}-{season}.svg"
        img_driver = f"<img src='{driver_url}' width='44' height='32' align='center'>"

        fl = format_lap_time(d.get("Fastest_Lap_Sec"))
        pace = format_lap_time(d.get("Avg_Pace_Sec"))
        speed = f"{d['Top_Speed_Kmh']} km/h" if d.get("Top_Speed_Kmh") is not None else "—"
        stops = d.get("Pit_Stops", 0)
        strat = format_strategy(d.get("Stints", []))

        md.append(f"| {pos_str} | {img_driver} | {fl} | {pace} | {speed} | {stops} | {strat} |")

    md.extend([
        "",
        "#### 🏢 Race Telemetry — Constructors",
        "",
        "| Team | Avg pace | Top speed | Avg pit lane | Laps |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ])

    for t in data.get("Teams", []):
        t_code = (t.get("Team_Code") or "unk").lower()
        team_url = f"{ASSETS_BASE_URL}/src/constructors/{t_code}-{season}.svg"
        img_team = f"<img src='{team_url}' width='44' height='32' align='center'>"

        pace = format_lap_time(t.get("Avg_Pace_Sec"))
        speed = f"{t['Top_Speed_Kmh']} km/h" if t.get("Top_Speed_Kmh") is not None else "—"
        pit_lane = f"{t['Avg_Pit_Lane_Sec']:.2f}s" if t.get("Avg_Pit_Lane_Sec") is not None else "—"
        laps = t.get("Total_Laps_Completed", 0)

        md.append(f"| {img_team} | {pace} | {speed} | {pit_lane} | {laps} |")

    md.extend(["", "</details>", ""])
    return "\n".join(md)


def update_readme():
    if not DATA_DIR.exists():
        print(f"Directory '{DATA_DIR}' not found.")
        return

    latest_race_file = get_latest_race_file()
    if not latest_race_file:
        print("No race.json files found in data/.")
        return

    if not README_PATH.exists():
        print(f"'{README_PATH}' not found.")
        return

    readme_content = README_PATH.read_text(encoding="utf-8")
    latest_summary_md = generate_race_markdown(latest_race_file)

    summary_pattern = r"(<!-- SEASONS_SUMMARY_START -->)(.*?)(<!-- SEASONS_SUMMARY_END -->)"
    if re.search(summary_pattern, readme_content, flags=re.DOTALL):
        readme_content = re.sub(
            summary_pattern, f"\\1\n{latest_summary_md}\n\\3", readme_content, flags=re.DOTALL
        )

    today_str = datetime.now().strftime("%Y-%m-%d")
    checked_pattern = r"(<!-- LAST_CHECKED_START -->)(.*?)(<!-- LAST_CHECKED_END -->)"
    if re.search(checked_pattern, readme_content, flags=re.DOTALL):
        readme_content = re.sub(
            checked_pattern, f"\\1Last checked: {today_str}\\3", readme_content, flags=re.DOTALL
        )

    README_PATH.write_text(readme_content, encoding="utf-8")
    print(f"README.md updated successfully with {latest_race_file}!")


if __name__ == "__main__":
    update_readme()
