"""Build an Android APK with the project's FTS5 SQLite and pypdf recipes."""

import importlib.metadata
import os
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SQLITE_RECIPE = ROOT / "recipes" / "sqlite3" / "__init__.py"
PYPDF_RECIPE_TEMPLATE = """\
from pythonforandroid.recipe import PyProjectRecipe


class PyPDFRecipe(PyProjectRecipe):
    version = {version!r}
    url = "https://files.pythonhosted.org/packages/source/p/pypdf/pypdf-{{version}}.tar.gz"


recipe = PyPDFRecipe()
"""

INJECT_RECIPES_MARKER = "        config.recipe_dir = config.find_recipe_dir()"
INITIALIZE_MARKER = "        Buildozer.initialize(pysidedeploy_config=config)"


def fail(message):
    raise RuntimeError(f"[android-build] {message}")


def replace_once(source, old, new, description):
    count = source.count(old)
    if count != 1:
        fail(f"Cannot safely adapt PySide6: expected one {description}, found {count}.")
    return source.replace(old, new, 1)


def main():
    try:
        pypdf_version = importlib.metadata.version("pypdf")
    except importlib.metadata.PackageNotFoundError:
        fail("Install the project's requirements first; pypdf is not installed.")

    wheels = list(Path.cwd().glob("*.whl"))
    pyside_wheels = [p for p in wheels if p.name.lower().startswith("pyside6-")]
    shiboken_wheels = [p for p in wheels if p.name.lower().startswith("shiboken6-")]
    if len(pyside_wheels) != 1 or len(shiboken_wheels) != 1:
        fail("Expected one downloaded Android PySide6 wheel and one shiboken6 wheel.")

    try:
        from PySide6.scripts import pyside_tool
    except ImportError as exc:
        fail(f"Cannot locate the installed PySide6 deployment tools: {exc}")

    tool_dir = Path(pyside_tool.__file__).resolve().parent
    android_deploy = tool_dir / "android_deploy.py"
    buildozer_module = tool_dir / "deploy_lib" / "android" / "buildozer.py"
    for path in (android_deploy, buildozer_module):
        if not path.is_file():
            fail(f"Expected PySide6 deployment source was not found: {path}")

    originals = {
        android_deploy: android_deploy.read_text(encoding="utf-8"),
        buildozer_module: buildozer_module.read_text(encoding="utf-8"),
    }

    recipe_injection = f"""\
{INJECT_RECIPES_MARKER}
        if config.recipe_dir is None:
            raise RuntimeError("[android-build] PySide6 did not generate local Android recipes.")
        _android_recipe_dir = Path(config.recipe_dir)
        _sqlite_source = Path({str(SQLITE_RECIPE)!r})
        if (
            not _sqlite_source.is_file()
            or "--enable-fts5" not in _sqlite_source.read_text(encoding="utf-8")
        ):
            raise RuntimeError("[android-build] SQLite FTS5 recipe is missing or invalid.")
        if (
            not (_android_recipe_dir / "PySide6" / "__init__.py").is_file()
            or not (_android_recipe_dir / "shiboken6" / "__init__.py").is_file()
        ):
            raise RuntimeError("[android-build] PySide6 generated recipes are missing.")
        (_android_recipe_dir / "sqlite3").mkdir(parents=True, exist_ok=True)
        shutil.copy2(_sqlite_source, _android_recipe_dir / "sqlite3" / "__init__.py")
        (_android_recipe_dir / "pypdf").mkdir(parents=True, exist_ok=True)
        (_android_recipe_dir / "pypdf" / "__init__.py").write_text(
            {PYPDF_RECIPE_TEMPLATE.format(version=pypdf_version)!r}, encoding="utf-8"
        )
        print("[android-build] Injected SQLite FTS5 and pypdf Android recipes.")
"""

    spec_verification = f"""\
{INITIALIZE_MARKER}
        import re
        _android_spec_path = config.project_dir / "buildozer.spec"
        _android_spec = _android_spec_path.read_text(encoding="utf-8")
        _android_spec, _app_section_count = re.subn(
            r"(?m)^\\[app\\]\\s*$",
            "[app]\\nandroid.skip_update = True",
            _android_spec,
            count=1,
        )
        if _app_section_count != 1:
            raise RuntimeError("[android-build] Could not locate the [app] section in buildozer.spec.")
        _android_spec_path.write_text(_android_spec, encoding="utf-8")
        _android_app_section = re.search(
            r"(?ms)^\\[app\\]\\s*\\n(.*?)(?=^\\[|\\Z)", _android_spec
        )
        if not _android_app_section or not re.search(
            r"(?m)^\\s*android\\.skip_update\\s*=\\s*True\\s*$",
            _android_app_section.group(1),
        ):
            raise RuntimeError("[android-build] android.skip_update is missing from [app].")
        _android_requirements = re.search(
            r"(?m)^\\s*requirements\\s*=\\s*([^\\r\\n]+)", _android_spec
        )
        _android_local_recipes = re.search(
            r"(?m)^\\s*p4a\\.local_recipes\\s*=\\s*([^\\r\\n]+)", _android_spec
        )
        if not _android_requirements:
            raise RuntimeError("[android-build] Android requirements are missing.")
        _android_requirement_names = [
            item.strip().lower() for item in _android_requirements.group(1).split(",")
        ]
        if "pypdf" not in _android_requirement_names:
            raise RuntimeError("[android-build] pypdf is missing from Android requirements.")
        if not _android_local_recipes:
            raise RuntimeError("[android-build] Local Android recipes are missing.")
        if (
            Path(_android_local_recipes.group(1).strip()).resolve()
            != Path(config.recipe_dir).resolve()
        ):
            raise RuntimeError("[android-build] buildozer.spec does not use the local Android recipes.")
        for _name in ("sqlite3", "pypdf"):
            if not (Path(config.recipe_dir) / _name / "__init__.py").is_file():
                raise RuntimeError(f"[android-build] The {{_name}} Android recipe is missing.")
        print("[android-build] Verified pypdf and local FTS5 recipes in buildozer.spec.")
"""

    patched_android_deploy = replace_once(
        originals[android_deploy],
        INJECT_RECIPES_MARKER,
        recipe_injection.rstrip(),
        "local-recipe setup point",
    )
    patched_android_deploy = replace_once(
        patched_android_deploy,
        INITIALIZE_MARKER,
        spec_verification.rstrip(),
        "buildozer initialization point",
    )
    patched_buildozer = replace_once(
        originals[buildozer_module],
        '"python3,shiboken6,PySide6"',
        '"python3,shiboken6,PySide6,pypdf"',
        "Android requirements declaration",
    )

    try:
        android_deploy.write_text(patched_android_deploy, encoding="utf-8")
        buildozer_module.write_text(patched_buildozer, encoding="utf-8")
        sys.argv = [
            "pyside6-android-deploy",
            "--name",
            "BuscadorDocumentos",
            "--wheel-pyside",
            str(pyside_wheels[0].resolve()),
            "--wheel-shiboken",
            str(shiboken_wheels[0].resolve()),
            "--sdk-path",
            os.environ["ANDROID_SDK_ROOT"],
            "--ndk-path",
            os.environ["ANDROID_SDK_ROOT"] + "/ndk/28.2.13676358",
            "--verbose",
            "--force",
        ]
        pyside_tool.android_deploy()
    finally:
        for path, content in originals.items():
            path.write_text(content, encoding="utf-8")


if __name__ == "__main__":
    main()
