"""CPU-only tests for the portable UD-IQ4_XS setup helpers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.strata_iq4xs_profiles import (
    MODEL_KEY,
    MODEL_REVISION,
    SHARD_NAMES,
    render_profile,
    validate_templates,
    verify_assets,
)


class LauncherImageBudgetTests(unittest.TestCase):
    @unittest.skipUnless(os.name == 'nt', 'Windows CMD wrapper contract')
    def test_1m_wrappers_forward_context_and_owned_mode_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix='strata 1m ') as temporary:
            root = Path(temporary)
            for mode in ('on', 'off'):
                stem = f'run-unsloth-ud-iq4_xs-nvfp4-fork-uncensored-{mode}'
                (root/(stem+'-1m.bat')).write_bytes((ROOT/(stem+'-1m.bat')).read_bytes())
                (root/(stem+'.bat')).write_bytes(b'@echo off\r\necho CONTEXT=%STRATA_IQ4XS_CONTEXT% MODE=%1\r\nexit /b 7\r\n')
                result = subprocess.run(['cmd.exe','/d','/c',str(root/(stem+'-1m.bat'))],
                                        capture_output=True,timeout=10)
                self.assertEqual(result.returncode,7)
                self.assertIn(b'CONTEXT=1048576 MODE=--managed',result.stdout)

    @unittest.skipUnless(os.name == 'nt', 'Windows CMD wrapper contract')
    def test_2gpu_wrappers_forward_context_and_dual_mode_with_spaces(self):
        with tempfile.TemporaryDirectory(prefix='strata 2gpu ') as temporary:
            root = Path(temporary)
            for mode in ('on', 'off'):
                stem = f'run-unsloth-ud-iq4_xs-nvfp4-fork-uncensored-{mode}'
                for suffix, expected in (('-2gpu', b'CONTEXT= DUAL=1 MODE=--managed'),
                                         ('-1m-2gpu', b'CONTEXT=1048576 DUAL=1 MODE=--managed')):
                    filename = stem + suffix + '.bat'
                    (root / filename).write_bytes((ROOT / filename).read_bytes())
                    (root / (stem + '.bat')).write_bytes(b'@echo off\r\n'
                        b'echo CONTEXT=%STRATA_IQ4XS_CONTEXT% DUAL=%STRATA_IQ4XS_DUAL% MODE=%1\r\n'
                        b'exit /b 7\r\n')
                    # inside the supervisor's child the dual launcher delegates to its base launcher
                    env = {**os.environ, 'STRATA_SUPERVISOR_CHILD': '1'}
                    result = subprocess.run(['cmd.exe','/d','/c',str(root / filename)],
                                            capture_output=True,timeout=10,env=env)
                    self.assertEqual(result.returncode,7)
                    self.assertIn(expected,result.stdout)

    @unittest.skipUnless(os.name == 'nt', 'Windows CMD wrapper contract')
    def test_q4kxl_2gpu_wrappers_forward_context_dual_and_arena_pin(self):
        with tempfile.TemporaryDirectory(prefix='strata q4 2gpu ') as temporary:
            root = Path(temporary)
            for mode in ('on', 'off'):
                stem = f'run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-{mode}'
                for suffix, expected in (('-2gpu', b'CONTEXT= DUAL=1 ARENA=20 MODE=--managed'),
                                         ('-1m-2gpu', b'CONTEXT=1048576 DUAL=1 ARENA=20 MODE=--managed')):
                    filename = stem + suffix + '.bat'
                    (root / filename).write_bytes((ROOT / filename).read_bytes())
                    (root / (stem + '.bat')).write_bytes(b'@echo off\r\n'
                        b'echo CONTEXT=%STRATA_Q4KXL_CONTEXT% DUAL=%STRATA_Q4KXL_DUAL% '
                        b'ARENA=%STRATA_ARENA_PIN_GIB% MODE=%1\r\nexit /b 7\r\n')
                    # inside the supervisor's child the dual launcher delegates to its base launcher
                    env = {**os.environ, 'STRATA_SUPERVISOR_CHILD': '1'}
                    env.pop('STRATA_Q4KXL_CONTEXT', None)
                    env.pop('STRATA_Q4KXL_DUAL', None)
                    result = subprocess.run(['cmd.exe','/d','/c',str(root / filename)],
                                            capture_output=True,timeout=10,env=env)
                    self.assertEqual(result.returncode,7)
                    self.assertIn(expected,result.stdout)

    def test_both_uncensored_modes_use_the_1024_image_token_budget(self) -> None:
        for mode in ("off", "on"):
            with self.subTest(mode=mode):
                launcher = (
                    ROOT / f"run-unsloth-ud-iq4_xs-nvfp4-fork-uncensored-{mode}.bat"
                )
                contents = launcher.read_text(encoding="utf-8")
                self.assertEqual(contents.count("--image-max-tokens 1024"), 1)
                self.assertEqual(contents.count("--image-max-tokens"), 1)
                self.assertIn(f"render-profile --mode {mode}", contents)
                self.assertIn("Vision encoding uses CPU.", contents)
                self.assertIn("check_strata_lan_firewall.ps1", contents)
                self.assertIn("exit /b 25", contents)
                self.assertIn("tools\\patch_nvfp4_vision_source_cache.py", contents)
                self.assertIn("exit /b 28", contents)
                self.assertIn(
                    "The comparison sent no image.",
                    contents,
                )


class ProfileTemplateTests(unittest.TestCase):
    def test_1m_is_a_separate_scaled_profile_and_default_is_unchanged(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for mode in ('on', 'off'):
                normal, extended = base/(mode+'.json'), base/(mode+'-1m.json')
                render_profile(ROOT, mode, ROOT, base, normal)
                before = normal.read_bytes()
                render_profile(ROOT, mode, ROOT, base, extended, 1048576)
                self.assertEqual(normal.read_bytes(), before)
                profile = json.loads(extended.read_text(encoding='utf-8'))
                args = profile['args']
                for flag, expected in [('--max-context', '1048576'), ('--rope-scaling', 'dynamic'),
                                       ('--rope-scale', '4'), ('--vram-reserve-mib', '1216')]:
                    self.assertEqual(args.count(flag), 1)
                    self.assertEqual(args[args.index(flag)+1], expected)
                self.assertEqual(profile['model_name'], MODEL_KEY)
                self.assertEqual(profile['gpu'], 1)
                self.assertEqual(profile['uncensored'], mode == 'on')
                self.assertFalse(profile.get('anthropic_response_guard', False))
                self.assertFalse(json.loads(normal.read_text(encoding='utf-8')).get('anthropic_response_guard', False))
                if mode == 'on':
                    ladder = {'low': 3072, 'medium': 4096, 'high': 8192, 'xhigh': 16384, 'max': 32768}
                    self.assertEqual(profile['anthropic_effort_budgets'], ladder)
                    self.assertEqual(json.loads(normal.read_text(encoding='utf-8'))['anthropic_effort_budgets'], ladder)
                self.assertTrue(profile['log'].endswith('-1m.log'))
                self.assertIs(profile['rope_auto'], True)
                with self.assertRaises(ValueError):
                    render_profile(ROOT, mode, ROOT, base, normal, 1000000)
                self.assertEqual(normal.read_bytes(), before)

    def test_2gpu_renders_the_layer_split_without_the_peer_tier(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for mode in ("on", "off"):
                plain, dual = base / (mode + ".json"), base / (mode + "-2gpu.json")
                render_profile(ROOT, mode, ROOT, base, plain)
                render_profile(ROOT, mode, ROOT, base, dual, gpus="0,1")
                before = plain.read_bytes()
                profile = json.loads(dual.read_text(encoding="utf-8"))
                self.assertEqual(profile["gpu"], [0, 1])
                self.assertEqual(profile["gpu_order"], "as_given")
                args = profile["args"]
                self.assertEqual(args.count("--layer-split"), 1)
                self.assertEqual(args[args.index("--layer-split") + 1], "auto")
                self.assertNotIn("--peer-device", args)
                self.assertNotIn("--layer-split", json.loads(plain.read_text(encoding="utf-8"))["args"])
                self.assertTrue(profile["log"].endswith("-2gpu.log"))
                self.assertEqual(plain.read_bytes(), before)

    def test_q4kxl_variant_swaps_paths_shards_ids_and_log_stem(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for mode in ("on", "off"):
                iq4, q4 = base / (mode + ".json"), base / (mode + "-q4.json")
                render_profile(ROOT, mode, ROOT, base, iq4)
                render_profile(ROOT, mode, ROOT, base, q4, model="q4_k_xl")
                p = json.loads(q4.read_text(encoding="utf-8"))
                args = p["args"]
                self.assertEqual(p["model_name"], "qwen3.8-flash-next-unsloth-ud-q4_k_xl")
                self.assertTrue(args[args.index("--native") + 1].endswith("Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf"))
                self.assertTrue(args[args.index("--ple-gguf") + 1].endswith("Qwen3.8-Flash-Next-UD-Q4_K_XL-00004-of-00004.gguf"))
                self.assertEqual(Path(args[args.index("--pack") + 1]).name, "unsloth-ud-q4_k_xl")
                self.assertTrue(p["vision"]["model"].endswith("Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf"))
                self.assertTrue(Path(p["log"]).name.startswith("strata-unsloth-ud-q4_k_xl-nvfp4fork-uncensored-" + mode))
                self.assertNotIn("iq4", json.dumps(p).lower())
                self.assertEqual(json.loads(iq4.read_text(encoding="utf-8"))["model_name"], MODEL_KEY)
                self.assertNotIn("q4_k_xl", json.dumps(json.loads(iq4.read_text(encoding="utf-8"))))

    def test_q4kxl_dual_render_adds_layer_split_and_2gpu_suffix(self):
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            for mode in ("on", "off"):
                out = base / (mode + "-q4-2gpu.json")
                render_profile(ROOT, mode, ROOT, base, out, model="q4_k_xl", gpus="0,1")
                p = json.loads(out.read_text(encoding="utf-8"))
                self.assertEqual(p["model_name"], "qwen3.8-flash-next-unsloth-ud-q4_k_xl")
                self.assertEqual(p["gpu"], [0, 1])
                self.assertEqual(p["args"][p["args"].index("--layer-split") + 1], "auto")
                self.assertNotIn("--peer-device", p["args"])
                self.assertTrue(Path(p["log"]).name.endswith("uncensored-" + mode + "-2gpu.log"))
                self.assertTrue(p["args"][p["args"].index("--native") + 1].endswith("-00001-of-00004.gguf"))

    def test_dual_profiles_enable_pipeline_windows_and_env_knobs_add_args(self):
        import os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            cases = [("iq4-2gpu", {}), ("iq4-2gpu-1m", {"context": 1048576}),
                     ("q4-2gpu", {"model": "q4_k_xl"}), ("q4-2gpu-1m", {"model": "q4_k_xl", "context": 1048576})]
            for name, kwargs in cases:
                out = base / (name + ".json")
                render_profile(ROOT, "on", ROOT, base, out, gpus="0,1", **kwargs)
                args = json.loads(out.read_text(encoding="utf-8"))["args"]
                self.assertEqual(args.count("--pipeline-windows"), 1, name)
                self.assertEqual(args[args.index("--pipeline-windows") + 1], "2", name)
            plain = base / "env-off.json"
            render_profile(ROOT, "on", ROOT, base, plain)
            before = plain.read_bytes()
            knob = base / "env-on.json"
            with patch.dict(os.environ, {"STRATA_PROFILE_EXTRA_ARGS": "--pipeline-windows 2"}):
                render_profile(ROOT, "on", ROOT, base, knob)
            knob_args = json.loads(knob.read_text(encoding="utf-8"))["args"]
            self.assertEqual(knob_args[knob_args.index("--pipeline-windows") + 1], "2")
            self.assertNotIn("--pipeline-windows", json.loads(before.decode("utf-8"))["args"])

    def test_invalid_gpu_lists_keep_the_stored_profile(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "profile.json"
            render_profile(ROOT, "on", ROOT, Path(temporary), path)
            before = path.read_bytes()
            for value in ("1", "1,1", "x,0", "1,0,2", ",1"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    render_profile(ROOT, "on", ROOT, Path(temporary), path, gpus=value)
                self.assertEqual(path.read_bytes(), before)

    def test_installer_gpu_override_is_local_and_invalid_values_do_not_replace_profiles(self):
        import os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/"profile.json"
            with patch.dict(os.environ, {"STRATA_SERVER_GPU": "0"}):
                render_profile(ROOT, "on", ROOT, Path(temporary), path)
            profile = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(profile["gpu"], 0)
            self.assertEqual(profile["model_name"], MODEL_KEY)
            before = path.read_bytes()
            for value in ("-1", "invalid"):
                with self.subTest(value=value), patch.dict(os.environ, {"STRATA_SERVER_GPU": value}):
                    with self.assertRaises(ValueError):
                        render_profile(ROOT, "off", ROOT, Path(temporary), path)
                    self.assertEqual(path.read_bytes(), before)

    def test_templates_declare_matching_on_and_off_contracts(self) -> None:
        self.assertEqual(
            validate_templates(ROOT),
            [
                "PASS template=on uncensored=true context=262144",
                "PASS template=off uncensored=false context=262144",
            ],
        )

    def test_rendered_profiles_use_requested_roots_and_resolve_all_tokens(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            base = Path(temporary)
            strata_root = base / "Strata Root"
            data_root = base / "Strata Data"
            for mode, expected in (("on", True), ("off", False)):
                output = base / f"{mode}.json"
                render_profile(ROOT, mode, strata_root, data_root, output)
                profile = json.loads(output.read_text(encoding="utf-8"))
                self.assertIs(profile["uncensored"], expected)
                self.assertEqual(profile["port"], 8080)
                self.assertEqual(profile["gpu"], 1)
                self.assertEqual(profile["model_name"], MODEL_KEY)
                self.assertEqual(profile["effort_position"], "end")
                self.assertEqual(
                    profile["args"][profile["args"].index("--pack") + 1],
                    str(data_root / "packs" / "unsloth-ud-iq4_xs"),
                )
                self.assertEqual(profile["args"][profile["args"].index("--max-context") + 1], "262144")
                self.assertEqual(profile["args"][profile["args"].index("--vram-reserve-mib") + 1], "1216")
                self.assertEqual(profile["args"][profile["args"].index("--prefill") + 1], "auto:16384")
                for option, value in (("--conversation-cache-mib", "16384"),
                                      ("--conversation-cache-slots", "2"),
                                      ("--conversation-cache-min-free-mib", "4096"),
                                      ("--conversation-cache-min-tokens", "16384")):
                    if mode == "on":
                        self.assertEqual(profile["args"].count(option), 1)
                        self.assertEqual(profile["args"][profile["args"].index(option) + 1], value)
                    else:
                        self.assertNotIn(option, profile["args"])
                self.assertIn("--ple-gguf", profile["args"])
                self.assertTrue(profile["args"][profile["args"].index("--native") + 1].endswith("-00001-of-00004.gguf"))
                self.assertTrue(profile["args"][profile["args"].index("--ple-gguf") + 1].endswith("-00004-of-00004.gguf"))
                self.assertEqual(profile["vision"]["gpu"], False)
                self.assertIn(str(strata_root), profile["exe"])
                self.assertIn(str(data_root), profile["args"][1])
                self.assertNotIn("@", output.read_text(encoding="utf-8"))

    def test_cache_limits_and_duplicates_are_checked_before_adoption(self) -> None:
        for invalid in ("budget", "duplicate", "threshold"):
            with self.subTest(invalid=invalid), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                (root / "profiles").mkdir()
                for mode in ("on", "off"):
                    name = f"strata-unsloth-ud-iq4_xs-nvfp4fork-uncensored-{mode}.json.template"
                    profile = json.loads((ROOT / "profiles" / name).read_text(encoding="utf-8"))
                    if mode == "on":
                        if invalid == "budget":
                            profile["args"][profile["args"].index("--conversation-cache-mib") + 1] = "0"
                        elif invalid == "threshold":
                            profile["args"][profile["args"].index("--conversation-cache-min-tokens") + 1] = "32768"
                        else:
                            profile["args"].extend(["--conversation-cache-mib", "8192"])
                    (root / "profiles" / name).write_text(json.dumps(profile), encoding="utf-8")
                with self.assertRaises(AssertionError):
                    validate_templates(root)


class AssetManifestTests(unittest.TestCase):
    def test_manifest_hashes_are_well_formed_and_reference_known_roots(self) -> None:
        manifest = json.loads(
            (ROOT / "docs/iq4xs-v31-artifact-manifest.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(
            manifest["model"]["revision"],
            MODEL_REVISION,
        )
        self.assertEqual(len(manifest["files"]), 4)
        model_shards = {
            artifact["path"] for artifact in manifest["files"] if artifact["root"] == "model"
        }
        self.assertEqual(model_shards, set(SHARD_NAMES))
        for artifact in manifest["files"]:
            self.assertIn(artifact["root"], ("data", "model", "pack", "fork", "strata"))
            self.assertGreater(artifact["size"], 0)
            self.assertRegex(artifact["sha256"], r"^[0-9a-f]{64}$")

    def test_verify_assets_reports_missing_files_without_network_or_gpu(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            passed, results = verify_assets(ROOT, temp_root / "data", temp_root / "fork")
            self.assertFalse(passed)
            self.assertTrue(results)
            self.assertTrue(any(line.startswith("FAIL missing ") for line in results))
            self.assertTrue(all(line.startswith(("FAIL missing ", "PASS ")) for line in results))

    def test_verify_assets_accepts_matching_fixture_hashes(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            pack_root = temp_root / "data" / "packs" / "unsloth-ud-iq4_xs"
            pack_root.mkdir(parents=True)
            content = b"isolated iq4xs verification fixture"
            artifact = pack_root / "fixture.bin"
            artifact.write_bytes(content)
            manifest_dir = temp_root / "docs"
            manifest_dir.mkdir(parents=True)
            manifest = {
                "model": {"revision": MODEL_REVISION},
                "files": [
                    {
                        "root": "pack",
                        "path": "fixture.bin",
                        "size": len(content),
                        "sha256": hashlib.sha256(content).hexdigest(),
                    }
                ]
            }
            (manifest_dir / "iq4xs-v31-artifact-manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            passed, results = verify_assets(
                temp_root,
                temp_root / "data",
                temp_root / "fork",
            )
            self.assertTrue(passed)
            self.assertEqual(len(results), 1)
            self.assertTrue(results[0].startswith("PASS pack/fixture.bin"))

    def test_verify_assets_rejects_a_wrong_hash(self) -> None:
        import hashlib

        with tempfile.TemporaryDirectory() as temporary:
            temp_root = Path(temporary)
            pack_root = temp_root / "data" / "packs" / "unsloth-ud-iq4_xs"
            pack_root.mkdir(parents=True)
            artifact = pack_root / "fixture.bin"
            artifact.write_bytes(b"changed after manifest")
            manifest_dir = temp_root / "docs"
            manifest_dir.mkdir(parents=True)
            manifest = {
                "model": {"revision": MODEL_REVISION},
                "files": [
                    {
                        "root": "pack",
                        "path": "fixture.bin",
                        "size": artifact.stat().st_size,
                        "sha256": hashlib.sha256(b"original file").hexdigest(),
                    }
                ],
            }
            (manifest_dir / "iq4xs-v31-artifact-manifest.json").write_text(
                json.dumps(manifest), encoding="utf-8"
            )
            passed, results = verify_assets(
                temp_root,
                temp_root / "data",
                temp_root / "fork",
            )
            self.assertFalse(passed)
            self.assertTrue(results[0].startswith("FAIL sha256 pack/fixture.bin"))

    def test_launchers_bind_iq4xs_and_the_requested_uncensor_mode(self) -> None:
        for mode, enabled in (("on", "true"), ("off", "false")):
            path = ROOT / f"run-unsloth-ud-iq4_xs-nvfp4-fork-uncensored-{mode}.bat"
            content = path.read_text(encoding="utf-8-sig").lower()
            self.assertIn("unsloth-ud-iq4_xs", content)
            self.assertIn(f"--mode {mode}", content)
            self.assertIn(f"uncensored mode is {mode.upper()}".lower(), content)
            self.assertIn("qwen-nvfp4-gptq-uncensored.gguf", content)
            self.assertIn("port 8080 is occupied", content)
            self.assertIn("no process was stopped", content)
            self.assertNotRegex(content, r"taskkill|stop-process")
            self.assertNotIn("q4_k_xl", content)
            self.assertIn("check_strata_lan_firewall.ps1", content)
            self.assertIn("exit /b 25", content)
            template = ROOT / f"profiles/strata-unsloth-ud-iq4_xs-nvfp4fork-uncensored-{mode}.json.template"
            profile = json.loads(template.read_text(encoding="utf-8"))
            self.assertIs(profile["uncensored"], mode == "on")

    def test_q4kxl_launchers_use_managed_client_sync_and_context_wrappers(self) -> None:
        for mode in ("on", "off"):
            path = ROOT / f"run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-{mode}.bat"
            content = path.read_text(encoding="utf-8-sig").lower()
            self.assertIn("--model q4_k_xl", content)
            self.assertIn("--managed", content)
            self.assertIn("managed-launchers.enabled", content)
            self.assertIn("strata_server_supervisor.py", content)
            self.assertIn("--sync-client-context", content)
            self.assertIn("strata-unsloth-ud-q4_k_xl", content)
            self.assertIn(f"uncensored mode is {mode}".lower(), content)
            self.assertIn("exit /b 25", content)
            self.assertIn("no process was stopped", content)
            self.assertNotRegex(content, r"taskkill|stop-process")
            wrapper = ROOT / f"run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-{mode}-1m.bat"
            wrapper_text = wrapper.read_text(encoding="utf-8-sig").lower()
            self.assertIn("strata_q4kxl_context=1048576", wrapper_text)
            self.assertIn(f"run-unsloth-ud-q4_k_xl-nvfp4-fork-uncensored-{mode}.bat", wrapper_text)

    def test_profile_switcher_gives_managed_launchers_the_tools_path(self) -> None:
        # A managed launcher runs serve/server.py from the fork root; without this line the
        # patched server cannot import strata_anthropic_effort and the switch stalls until timeout.
        text = (ROOT / "tools" / "strata_profile_switch.ps1").read_text(encoding="utf-8")
        self.assertIn("$toolsPath = Join-Path ([string]$script:supervisor.working_directory) 'tools'", text)
        self.assertIn('set "PYTHONPATH=', text)
        self.assertIn("$toolsPath + ';%PYTHONPATH%\"", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
