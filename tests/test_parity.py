"""Cross-layer parity tests: Python registry/schemas vs Dart models/logic & fallback script."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from publisher import agent_api
from publisher.metadata import BOOL_KEYS, LIST_KEYS, STRING_KEYS
from publisher.platforms import DEFAULT_PLATFORMS, PLATFORM_ORDER, PLATFORMS

ROOT = Path(__file__).resolve().parent.parent


def _extract_balanced(text: str, open_idx: int, open_ch: str, close_ch: str) -> str:
    depth = 0
    in_str = None
    escape = False
    for i in range(open_idx, len(text)):
        ch = text[i]
        if in_str:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"'):
            in_str = ch
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i]
    raise AssertionError(f"Unbalanced {open_ch}{close_ch} at {open_idx}")


def _split_top_level(body: str) -> list[str]:
    parts, buf = [], []
    depth_paren = depth_brack = depth_brace = 0
    in_str = None
    escape = False
    for ch in body:
        if in_str:
            buf.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == in_str:
                in_str = None
            continue
        if ch in ("'", '"'):
            in_str = ch
            buf.append(ch)
        elif ch == "(":
            depth_paren += 1; buf.append(ch)
        elif ch == ")":
            depth_paren -= 1; buf.append(ch)
        elif ch == "[":
            depth_brack += 1; buf.append(ch)
        elif ch == "]":
            depth_brack -= 1; buf.append(ch)
        elif ch == "{":
            depth_brace += 1; buf.append(ch)
        elif ch == "}":
            depth_brace -= 1; buf.append(ch)
        elif ch == "," and depth_paren == depth_brack == depth_brace == 0:
            s = "".join(buf).strip()
            if s:
                parts.append(s)
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_dart_platforms():
    src = (ROOT / "app" / "lib" / "src" / "models.dart").read_text(encoding="utf-8")
    m_list = re.search(r"final\s+List<PlatformDef>\s+platforms\s*=\s*\[", src)
    assert m_list
    list_body = _extract_balanced(src, m_list.end() - 1, "[", "]")
    plats = []
    pos = 0
    while True:
        m = re.search(r"PlatformDef\s*\(", list_body[pos:])
        if not m:
            break
        start = pos + m.end() - 1
        block = _extract_balanced(list_body, start, "(", ")")
        pos = start + len(block) + 2
        pid = re.search(r"id:\s*'([^']+)'", block).group(1)
        group = re.search(r"group:\s*'([^']+)'", block).group(1)
        url = re.search(r"uploadUrl:\s*'([^']+)'", block).group(1)
        t_lim = re.search(r"titleLimit:\s*(\d+)", block)
        b_lim = re.search(r"bodyLimit:\s*(\d+)", block)
        cov_m = re.search(r"covers:\s*\[([^\]]*)\]", block)
        strict_m = re.search(r"coverStrict:\s*(true|false)", block)
        def_m = re.search(r"isDefault:\s*(true|false)", block)
        covers = re.findall(r"'([^']+)'", cov_m.group(1)) if cov_m else []
        plats.append({
            "id": pid,
            "group": group,
            "upload_url": url,
            "title_limit": int(t_lim.group(1)) if t_lim else 0,
            "body_limit": int(b_lim.group(1)) if b_lim else 0,
            "covers": covers,
            "cover_strict": (strict_m.group(1) == "true") if strict_m else True,
            "default": (def_m.group(1) == "true") if def_m else False,
        })

    m_fields = re.search(r"final\s+Map<String,\s*List<FieldDef>>\s+platformFields\s*=\s*\{", src)
    assert m_fields
    fields_body = _extract_balanced(src, m_fields.end() - 1, "{", "}")
    field_keys = {}
    for entry in _split_top_level(fields_body):
        m_key = re.match(r"'([^']+)'\s*:\s*\[", entry)
        if not m_key:
            continue
        pid = m_key.group(1)
        inner = _extract_balanced(entry, m_key.end() - 1, "[", "]")
        keys = set()
        for call in _split_top_level(inner):
            fn_m = re.match(r"([_a-zA-Z0-9]+)\s*\(", call)
            assert fn_m, f"Unexpected field call: {call}"
            fn = fn_m.group(1)
            args = _split_top_level(_extract_balanced(call, fn_m.end() - 1, "(", ")"))
            if fn in ("_t", "_ta", "_chips", "_sel", "_tog", "_allow"):
                keys.add(args[0].strip("'\""))
            elif fn in ("_cover", "_thumb"):
                keys.add("cover")
            elif fn == "_sched":
                keys.add("schedule")
            elif fn == "_decl":
                keys.add("declaration")
            elif fn == "_collection":
                keys.add("collection")
            elif fn == "_location":
                keys.add("location")
            elif fn == "_playlist":
                keys.add("playlist")
            elif fn == "_subtitles":
                keys.add("subtitles")
            else:
                raise AssertionError(f"Unknown helper {fn} in models.dart")
        field_keys[pid] = keys
    return plats, field_keys


class TestCrossLayerParity(unittest.TestCase):
    def test_dart_and_python_platform_registry_match(self):
        dart_plats, dart_fields = _parse_dart_platforms()
        self.assertEqual([p["id"] for p in dart_plats], PLATFORM_ORDER)
        group_map = {"cn": "国内", "intl": "海外"}
        for dp in dart_plats:
            pid = dp["id"]
            pp = PLATFORMS[pid]
            self.assertEqual(group_map[dp["group"]], pp.group, pid)
            self.assertEqual(dp["upload_url"], pp.upload_url, pid)
            self.assertEqual(dp["title_limit"], pp.title_limit, pid)
            self.assertEqual(dp["body_limit"], pp.body_limit, pid)
            self.assertEqual(dp["covers"], list(pp.covers), pid)
            self.assertEqual(dp["cover_strict"], pp.cover_strict, pid)
            self.assertEqual(dp["default"], pid in DEFAULT_PLATFORMS, pid)
            py_keys = {f.key for f in pp.fields}
            self.assertEqual(dart_fields[pid], py_keys, pid)

    def test_metadata_keys_match_schema_and_dart_logic(self):
        schema = json.loads(
            (ROOT / "docs" / "schemas" / "publish.schema.json").read_text(encoding="utf-8"))
        schema_props = set(schema["properties"].keys())
        py_all = set(STRING_KEYS) | set(LIST_KEYS) | set(BOOL_KEYS) | {
            "schedule", "x_char_limit", "declarations", "platforms"}
        self.assertEqual(schema_props, py_all)

        logic_src = (ROOT / "app" / "lib" / "src" / "logic.dart").read_text(encoding="utf-8")
        for const_name, py_tuple in (
            ("stringMetaKeys", STRING_KEYS),
            ("listMetaKeys", LIST_KEYS),
            ("boolMetaKeys", BOOL_KEYS),
        ):
            m = re.search(rf"const\s+{const_name}\s*=\s*\[", logic_src)
            self.assertIsNotNone(m, const_name)
            body = _extract_balanced(logic_src, m.end() - 1, "[", "]")
            dart_keys = re.findall(r"'([^']+)'", body)
            self.assertEqual(set(dart_keys), set(py_tuple), const_name)

    def test_error_codes_match_envelope_schema(self):
        schema = json.loads(
            (ROOT / "docs" / "schemas" / "envelope.schema.json").read_text(encoding="utf-8"))
        enum_codes = set(
            schema["properties"]["error"]["properties"]["code"]["enum"])
        py_codes = {
            agent_api.ERR_ROOT_MISSING,
            agent_api.ERR_EPISODE_NOT_FOUND,
            agent_api.ERR_UNKNOWN_PLATFORM,
            agent_api.ERR_INVALID_ARGUMENT,
            agent_api.ERR_FILL_FAILED,
            agent_api.ERR_DUPLICATE,
            agent_api.ERR_ALREADY_EXISTS,
            agent_api.ERR_RISK_NOT_ACCEPTED,
            agent_api.ERR_INSTALL_FAILED,
        }
        self.assertEqual(enum_codes, py_codes)

    def test_mcp_tool_count_and_envelope_defs(self):
        from publisher import mcp_server
        self.assertEqual(len(mcp_server.TOOLS), 25)
        self.assertEqual(
            set(mcp_server._TOOL_TO_OPERATION.values()),
            set(agent_api.OPERATIONS.keys()),
        )
        schema = json.loads(
            (ROOT / "docs" / "schemas" / "envelope.schema.json").read_text(encoding="utf-8"))
        defs = schema.get("$defs") or {}
        self.assertIn("needs_human", defs["platform_status_key"]["enum"])
        self.assertIn("challenge", defs)
        self.assertIn("browser_settings", defs)
        self.assertIn("browser_status", defs)
        self.assertIn("auto_resume", defs["browser_settings"]["properties"])

    def test_versions_consistent_across_repo(self):
        from publisher import __version__, mcp_server
        self.assertEqual(mcp_server.SERVER_VERSION, __version__)

        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn(f'version = "{__version__}"', pyproject)

        base_ver = __version__.split("-", 1)[0]
        pubspec = (ROOT / "app" / "pubspec.yaml").read_text(encoding="utf-8")
        self.assertRegex(pubspec, rf"(?m)^version:\s*{re.escape(base_ver)}\+")
        store_src = (ROOT / "app" / "lib" / "src" / "store.dart").read_text(encoding="utf-8")
        self.assertIn(f"const appVersion = '{__version__}';", store_src)

        iss = (ROOT / "packaging" / "windows" / "installer.iss").read_text(encoding="utf-8")
        self.assertIn(f'#define AppVersion "{__version__}"', iss)

        dmg_sh = (ROOT / "packaging" / "macos" / "make-dmg.sh").read_text(encoding="utf-8")
        self.assertIn(f'VERSION="${{1:-{__version__}}}"', dmg_sh)

        tar_sh = (ROOT / "packaging" / "linux" / "make-tarball.sh").read_text(encoding="utf-8")
        self.assertIn(f'VERSION="${{1:-{__version__}}}"', tar_sh)

        skill = (ROOT / "skills" / "fama" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn(f'version: "{__version__}"', skill)

    def test_fallback_skill_script_smoke(self):
        wrapper = ROOT / "skills" / "fama" / "scripts" / "fama.py"
        with tempfile.TemporaryDirectory() as td:
            ep = Path(td) / "ep01"
            p = subprocess.run(
                [sys.executable, str(wrapper), "platforms"],
                capture_output=True, text=True, encoding="utf-8", check=True)
            data = json.loads(p.stdout)
            self.assertEqual(len(data["platforms"]), 13)

            p = subprocess.run(
                [sys.executable, str(wrapper), "init", str(ep), "--title", "Hello"],
                capture_output=True, text=True, encoding="utf-8", check=True)
            self.assertTrue((ep / "publish.json").is_file())

            p = subprocess.run(
                [sys.executable, str(wrapper), "scan", td],
                capture_output=True, text=True, encoding="utf-8", check=True)
            scanned = json.loads(p.stdout)
            self.assertEqual(len(scanned["episodes"]), 1)

            p = subprocess.run(
                [sys.executable, str(wrapper), "links", str(ep),
                 "bilibili=https://example.com/v"],
                capture_output=True, text=True, encoding="utf-8", check=True)
            links = json.loads(p.stdout)
            self.assertEqual(
                links["links"]["bilibili"]["url"], "https://example.com/v")


if __name__ == "__main__":
    unittest.main()
