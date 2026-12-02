"""Create inspectable skill and plugin archives from the current source."""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    skill = ROOT / "skills/token-goblin/SKILL.md"
    text = skill.read_text(encoding="utf-8")
    assert text.startswith("---\nname: token-goblin\ndescription:")
    (ROOT / "SKILL.md").write_text(text, encoding="utf-8")
    with zipfile.ZipFile(ROOT / "skill.skill", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted((ROOT / "skills/token-goblin").rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT / "skills"))
    manifest = json.loads((ROOT / "plugin.json").read_text())
    assert manifest["$schema"] == "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
    with zipfile.ZipFile(ROOT / "token-goblin-plugin.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.write(ROOT / "plugin.json", "plugin.json")
        for path in sorted((ROOT / "skills").rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(ROOT))
    for name in ("skill.skill", "token-goblin-plugin.zip"):
        with zipfile.ZipFile(ROOT / name) as archive:
            assert archive.testzip() is None
            assert all("API" not in path and "__pycache__" not in path for path in archive.namelist())
    print("Validated skill.skill and token-goblin-plugin.zip")


if __name__ == "__main__":
    main()
