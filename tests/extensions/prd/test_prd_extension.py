import json
import os
from pathlib import Path
import shutil
import subprocess

from specify_cli.extensions import CommandRegistrar, ExtensionManifest


ROOT = Path(__file__).resolve().parents[3]
EXTENSION = ROOT / "extensions" / "prd"


def test_manifest_and_artifact_boundary():
    manifest = ExtensionManifest(EXTENSION / "extension.yml")
    assert manifest.id == "prd"
    assert {command["name"] for command in manifest.commands} == {
        "speckit.prd.refine",
        "speckit.prd.validate",
    }
    assert manifest.hooks["before_specify"]["optional"] is False

    refine = (EXTENSION / "commands/speckit.prd.refine.md").read_text()
    assert "`gpt-5.6-terra` at Medium effort" in refine
    assert "`gpt-5.6-sol` at High effort" in refine
    assert "only `prd.md`" in refine
    for artifact in ("spec.md", "plan.md", "tasks.md"):
        assert artifact in refine


def test_template_requires_exact_sol_validation():
    template = (EXTENSION / "templates/prd-template.md").read_text()
    assert "**Final Validation**: `PENDING`" in template
    assert "Sol High validation verdict is `PASS`" in template
    assert "**Readiness**: `NOT READY`" in template


def test_validation_hands_core_specify_the_active_directory():
    validation = (EXTENSION / "commands/speckit.prd.validate.md").read_text()
    assert "PRD_NOT_READY" in validation
    assert "PRD_READY" in validation
    assert "SPECIFY_FEATURE_DIRECTORY=" in validation
    assert "never modify `prd.md`" in validation


def test_helper_creates_only_prd_and_active_feature(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    scripts = tmp_path / ".specify/scripts/bash"
    extension = tmp_path / ".specify/extensions/prd"
    scripts.mkdir(parents=True)
    (extension / "templates").mkdir(parents=True)
    for name in ("common.sh", "create-new-feature.sh"):
        shutil.copy2(ROOT / "scripts/bash" / name, scripts / name)
    (scripts / "create-new-feature.sh").chmod(0o755)
    shutil.copy2(
        EXTENSION / "templates/prd-template.md",
        extension / "templates/prd-template.md",
    )
    (tmp_path / ".specify/init-options.json").write_text(
        json.dumps({"feature_numbering": "sequential"})
    )

    env = os.environ.copy()
    env["SPECIFY_INIT_DIR"] = str(tmp_path)
    result = subprocess.run(
        [
            str(EXTENSION / "scripts/bash/create-prd.sh"),
            "--json",
            "--short-name",
            "reviewed-prd",
            "--",
            "Create a reviewed PRD",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    feature = tmp_path / "specs/001-reviewed-prd"
    assert Path(payload["PRD_FILE"]) == feature / "prd.md"
    assert (feature / "prd.md").is_file()
    assert not (feature / "spec.md").exists()
    active = json.loads((tmp_path / ".specify/feature.json").read_text())
    assert active["feature_directory"] == "specs/001-reviewed-prd"


def test_commands_render_for_every_supported_agent(tmp_path, monkeypatch):
    """The shared PRD command source must render for every integration format."""
    home = tmp_path / "home"
    monkeypatch.setattr(Path, "home", staticmethod(lambda: home))
    manifest = ExtensionManifest(EXTENSION / "extension.yml")
    registrar = CommandRegistrar()
    expected = {"speckit.prd.refine", "speckit.prd.validate"}

    for agent_name in registrar.AGENT_CONFIGS:
        registered = registrar.register_commands_for_agent(
            agent_name,
            manifest,
            EXTENSION,
            tmp_path,
        )
        assert set(registered) == expected, agent_name
