#!/usr/bin/env python3
"""Build or register the WhiteSur Rice Plymouth themes on Ubuntu."""

import argparse
from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


SOURCE = Path(__file__).resolve().parent
THEME_ROOT = Path("/usr/share/plymouth/themes")
ALTERNATIVE = "default.plymouth"
LOCK_FILE = Path("/run/whitesur-rice-plymouth.lock")
THEMES = {
    "revolve": ("whitesur-rice-revolve", "WhiteSur Rice Revolve Glitch"),
    "mainframe": ("whitesur-rice-mainframe", "WhiteSur Rice Mainframe"),
}
DEFAULT_THEME = "revolve"
MATRIX_MESSAGES = (
    "hacker inn i mainframe",
    "PCen er nå din Marius",
    "velkommmen Mester",
)


def run(*args):
    subprocess.run(args, check=True)


def read_alternatives():
    output = subprocess.check_output(
        ["update-alternatives", "--query", ALTERNATIVE], text=True
    )
    fields = {}
    for line in output.splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            fields.setdefault(key, []).append(value)
    return fields["Value"][0], fields["Status"][0], set(fields.get("Alternative", ()))


def matrix_script_data():
    lines = ["matrix_messages = [];", f"matrix_message_count = {len(MATRIX_MESSAGES)};"]
    for index, text in enumerate(MATRIX_MESSAGES):
        # Plymouth's SubString expects byte offsets, including for UTF-8 letters.
        offsets = [len(text[:end].encode("utf-8")) for end in range(len(text) + 1)]
        lines.extend((
            f"matrix_messages[{index}].text = {json.dumps(text, ensure_ascii=False)};",
            f"matrix_messages[{index}].length = {len(text)};",
            f"matrix_messages[{index}].offsets = {json.dumps(offsets)};",
        ))
    return "\n".join(lines) + "\n"


def stage_themes(destination):
    destination.mkdir(parents=True, exist_ok=True)
    for theme_id, _ in THEMES.values():
        if (destination / theme_id).exists() or (destination / theme_id).is_symlink():
            raise ValueError(f"Theme already exists in the build directory: {theme_id}")

    shared_script = (SOURCE / "display.script").read_text(encoding="utf-8")
    for variant, (theme_id, name) in THEMES.items():
        stage_dir = destination / theme_id
        installed_dir = THEME_ROOT / theme_id
        stage_dir.mkdir()
        config = (
            "[Plymouth Theme]\n"
            f"Name={name}\n"
            "ModuleName=script\n\n"
            "[script]\n"
            f"ImageDir={installed_dir}\n"
            f"ScriptFile={installed_dir / (theme_id + '.script')}\n"
        )
        (stage_dir / f"{theme_id}.plymouth").write_text(config, encoding="utf-8")
        script = (SOURCE / f"{variant}.script").read_text(encoding="utf-8")
        parts = [shared_script]
        if variant == "mainframe":
            parts.append(matrix_script_data())
        parts.append(script)
        (stage_dir / f"{theme_id}.script").write_text("\n".join(parts), encoding="utf-8")
        for asset_group in ("shared", variant):
            for asset in (SOURCE / "assets" / asset_group).iterdir():
                shutil.copy2(asset, stage_dir / asset.name)
        (stage_dir / ".whitesur-rice").touch()


def theme_files(directory):
    """Compare actual content, including added/deleted assets, without following links."""
    if directory.is_symlink() or not directory.is_dir():
        return None
    paths = list(directory.rglob("*"))
    if any(path.is_symlink() for path in paths):
        return None
    return {path.relative_to(directory): path.read_bytes() for path in paths if path.is_file()}


def installation_matches(staged, selection, alternatives):
    previous, mode, registered = alternatives
    for variant, (theme_id, _) in THEMES.items():
        path = str(THEME_ROOT / theme_id / f"{theme_id}.plymouth")
        if path not in registered or theme_files(staged / theme_id) != theme_files(THEME_ROOT / theme_id):
            return False
        if variant == selection and (previous != path or mode != "manual"):
            return False
    return True


def is_current(selection=DEFAULT_THEME):
    with tempfile.TemporaryDirectory(prefix="rice-plymouth-check-") as temporary:
        staged = Path(temporary) / "themes"
        stage_themes(staged)
        return installation_matches(staged, selection, read_alternatives())


def restore_theme_directory(backup, target):
    if target.exists():
        shutil.rmtree(target)
    if backup.exists():
        backup.rename(target)


def restore_alternatives(previous, mode, added):
    for path in added:
        run("update-alternatives", "--remove", ALTERNATIVE, path)
    if mode == "auto":
        run("update-alternatives", "--auto", ALTERNATIVE)
    else:
        run("update-alternatives", "--set", ALTERNATIVE, previous)


def install_themes(selection=DEFAULT_THEME):
    if os.geteuid() != 0:
        raise PermissionError("Run the installer with sudo, or use --stage to build without root.")
    plugin_dir = subprocess.check_output(["plymouth", "--get-splash-plugin-path"], text=True).strip()
    if not (Path(plugin_dir) / "script.so").is_file():
        raise ValueError("Plymouth's script plugin is required.")

    with LOCK_FILE.open("a", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        previous, mode, known_alternatives = read_alternatives()
        with tempfile.TemporaryDirectory(prefix=".whitesur-rice-", dir=THEME_ROOT) as temporary:
            working_dir = Path(temporary)
            stage_themes(working_dir / "new")
            if installation_matches(working_dir / "new", selection, (previous, mode, known_alternatives)):
                print(f"Plymouth themes are already up to date. Selected: {previous}")
                return
            with ExitStack() as rollback:
                for theme_id, _ in THEMES.values():
                    target = THEME_ROOT / theme_id
                    backup = working_dir / theme_id
                    if target.is_symlink() or (target.exists() and not (target / ".whitesur-rice").is_file()):
                        raise ValueError(f"Refusing to replace an unmanaged theme: {target}")
                    if target.exists():
                        target.rename(backup)
                    rollback.callback(restore_theme_directory, backup, target)
                    (working_dir / "new" / theme_id).rename(target)

                added = []
                rollback.callback(restore_alternatives, previous, mode, added)
                paths = {}
                for variant, (theme_id, _) in THEMES.items():
                    path = str(THEME_ROOT / theme_id / f"{theme_id}.plymouth")
                    paths[variant] = path
                    run("update-alternatives", "--install", str(THEME_ROOT / ALTERNATIVE), ALTERNATIVE, path, "50")
                    if path not in known_alternatives:
                        added.append(path)

                selected = paths[selection] if selection else previous
                if selection or read_alternatives()[0] != previous:
                    run("update-alternatives", "--set", ALTERNATIVE, selected)
                if selection or selected in paths.values():
                    run("update-initramfs", "-u")
                rollback.pop_all()

    print(f"Registered both WhiteSur Rice themes. Selected: {selected}")
    print(f"Previous theme: {previous}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--stage", type=Path, metavar="DIRECTORY", help="build the theme directories without installing them")
    action.add_argument("--check", action="store_true", help="check installed files and selection without sudo; exit 1 if an update is needed")
    action.add_argument("--register-only", action="store_true", help="register both themes without changing the selected theme")
    parser.add_argument("--activate", choices=THEMES, default=DEFAULT_THEME,
                        help="theme for the next boot (default: revolve)")
    args = parser.parse_args()
    try:
        if args.stage:
            stage_themes(args.stage)
            print(f"Built both Plymouth themes in {args.stage.resolve()}")
        elif args.check:
            if not is_current(args.activate):
                parser.exit(1, "Plymouth themes or the selected default need updating.\n")
            print(f"Plymouth is up to date: {THEMES[args.activate][1]}")
        else:
            install_themes(None if args.register_only else args.activate)
    except (KeyError, OSError, subprocess.CalledProcessError, ValueError) as error:
        parser.exit(1, f"Plymouth themes: {error}\n")


if __name__ == "__main__":
    main()
