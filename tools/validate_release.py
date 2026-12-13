"""Validate reviewed Retail release metadata, source data, and package."""
import argparse, hashlib, json, os, posixpath, re, shutil, subprocess, tempfile
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
TOC = "scenemachine/scenemachine.toc"
DATA = "scenemachine/res/data/"
NAMES = {"data.lua", "animdata.lua", "creature.lua", "creature2display.lua", "lightdata.lua"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def lf(blob):
    return blob.replace(b"\r\n", b"\n")


def validate(read, marker, ref):
    content = lf(read(TOC)).decode("utf-8-sig")
    values = {}
    for key in ("Interface", "Version", "X-Curse-Project-ID"):
        fields = re.findall(r"^## " + key + r":[ \t]*([^\n]+)$", content, re.M)
        require(len(fields) == 1, f"Expected exactly one {key} in TOC")
        values[key] = fields[0].strip()
    target = re.fullmatch(r"(\d+)\.(\d{1,2})\.(\d{1,2})\.(\d+)", marker["retail_build"])
    require(target, f"Invalid generated Retail build: {marker['retail_build']}")
    major, minor, patch, _ = map(int, target.groups())
    require(values["Interface"] == str(major*10000 + minor*100 + patch), "TOC and generated Retail build disagree")
    require(values["X-Curse-Project-ID"] == "967740", "Wrong CurseForge project")
    require(re.fullmatch(r"\d+\.\d+\.\d+", values["Version"]), "Invalid TOC release version")
    tag = re.fullmatch(r"refs/tags/(?:v|Beta-)((?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*))", ref)
    if tag:
        require(tag[1] == values["Version"], "Release tag and TOC version disagree")
    hashes = marker["sha256_lf"]
    require(set(hashes) == NAMES, "Generated data manifest must list all five files")
    require(re.fullmatch(r"\d{12}", marker["community_listfile_tag"]), "Missing listfile release")
    for n in sorted(NAMES):
        require(hashlib.sha256(lf(read(DATA + n))).hexdigest() == hashes[n], f"{n} does not match the generated data manifest")
    return tag is not None


def verify_paths_and_lua(items, read):
    compiler = shutil.which("luac5.4") or shutil.which("luac")
    require(compiler, "Lua 5.4 compiler not found")
    folded = {n.casefold(): n for n in items}
    require(len(folded) == len(items), "ZIP has case-colliding paths")
    seen = set()

    def visit(path):
        if path in seen:
            return
        seen.add(path)
        root = ET.fromstring(read(path))
        for el in root.iter():
            if "file" not in el.attrib:
                continue
            relative = el.attrib["file"].replace("\\", "/")
            child = posixpath.normpath(posixpath.join(posixpath.dirname(path), relative))
            require(child.casefold() in folded, f"{path} references missing {relative}")
            target = folded[child.casefold()]
            if target.lower().endswith(".xml"):
                visit(target)

    visit("scenemachine/src/code.xml")
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work) / "check.lua"
        lua_count = 0
        for n in sorted(items):
            if n.lower().endswith(".lua"):
                tmp.write_bytes(read(n))
                proc = subprocess.run([compiler, "-p", str(tmp)], capture_output=True, text=True)
                require(proc.returncode == 0, f"{n}: {proc.stderr}")
                lua_count += 1
        print(f"Checked {lua_count} Lua sources and {len(seen)} linked XML files")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="")
    parser.add_argument("--zip-dir", type=Path)
    args = parser.parse_args()
    manifest = json.loads((ROOT / "docs/retail-data.json").read_text())
    target = os.getenv('SCENEMACHINE_RELEASE_BUILD')
    if target:
        require(manifest['retail_build'] == target, f'Expected Retail build {target}')
    candidate = validate(lambda n: (ROOT / n).read_bytes(), manifest, args.ref)
    if args.zip_dir:
        archives = list(args.zip_dir.glob("*.zip"))
        require(len(archives) == 1, f"Expected one release ZIP, got {len(archives)}")
        expected = set(subprocess.check_output(
            ["git", "-C", str(ROOT), "ls-files", "-z", "--", "scenemachine/"]
        ).decode().rstrip("\0").split("\0"))
        # Packager excludes hidden project metadata (e.g. .vscode and nested .pkgmeta).
        expected = {n for n in expected if not any(part.startswith('.') for part in PurePosixPath(n).parts)}
        # Vendor folders ship loadable code/manifests and license notices, not developer material.
        expected = {
            n for n in expected
            if not n.startswith('scenemachine/src/Libraries/')
            or (
                not {'docs', 'tests', 'examples'} & set(PurePosixPath(n).parts)
                and PurePosixPath(n).name not in {'tests.lua', '[]WoWInterface.lua'}
                and (
                    PurePosixPath(n).suffix.lower() in {'.lua', '.xml'}
                    or PurePosixPath(n).name.upper().startswith(('LICENSE', 'COPYING', 'NOTICE'))
                )
            )
        }
        expected.add('scenemachine/LICENSE')
        with zipfile.ZipFile(archives[0]) as z:
            require(z.testzip() is None, "ZIP CRC check failed")
            items = [i.filename for i in z.infolist() if not i.is_dir()]
            require(all(n.startswith("scenemachine/") and "\\" not in n
                        and not {"..", "."} & set(PurePosixPath(n).parts) for n in items),
                    "ZIP has unsafe paths or content outside the add-on")
            require(len(items) == len(set(items)), "Duplicate ZIP entries")
            missing, extra = expected - set(items), set(items) - expected
            require(not missing and not extra, f"ZIP layout mismatch: missing {sorted(missing)}, extra {sorted(extra)}")
            require(lf(z.read('scenemachine/LICENSE')) == lf((ROOT / 'LICENSE').read_bytes()),
                    'Packaged MIT license differs from the repository')
            validate(z.read, manifest, args.ref)
            verify_paths_and_lua(items, z.read)
            print(f"Verified {archives[0]} ({len(items)} files) for Retail {manifest['retail_build']}")
    elif os.getenv("GITHUB_OUTPUT"):
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="utf-8") as out:
            print(f"curseforge={'true' if candidate else 'false'}", file=out)
    print(f"CurseForge eligible tag: {candidate}")


if __name__ == "__main__":
    main()
