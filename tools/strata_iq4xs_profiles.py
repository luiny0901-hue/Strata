#!/usr/bin/env python3
"""Render and validate portable Strata UD-IQ4_XS runtime profiles."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any


MODEL_KEY = "qwen3.8-flash-next-unsloth-ud-iq4_xs"
PROFILE_STEM = "strata-unsloth-ud-iq4_xs-nvfp4fork-uncensored"
FORK_RELATIVE = Path(
    "forks/sergqwer-strata-nvfp4-v0.1.44.1-nvfp4.2/strata-nvfp4"
)
MODEL_REVISION = "084c631ac221016019d6e0a863afe92d90edd3b0"
SHARD_NAMES = (
    "Qwen3.8-Flash-Next-UD-IQ4_XS-00001-of-00004.gguf",
    "Qwen3.8-Flash-Next-UD-IQ4_XS-00002-of-00004.gguf",
    "Qwen3.8-Flash-Next-UD-IQ4_XS-00003-of-00004.gguf",
    "Qwen3.8-Flash-Next-UD-IQ4_XS-00004-of-00004.gguf",
)
PLE_SHARD_NAME = SHARD_NAMES[3]
DEFAULT_MANIFEST = "docs/iq4xs-v31-artifact-manifest.json"
CONTEXT_SIZES = (262144, 1048576)

# Model variants the shared templates can render. Templates hard-code the IQ4_XS file
# names and model id; other variants are produced by literal replacement, which keeps
# validate-templates and every existing IQ4_XS launcher byte-identical by default.
MODEL_VARIANTS = {
    "iq4_xs": {
        "model_key": MODEL_KEY,
        "profile_stem": PROFILE_STEM,
        "model_dir": ("models", "unsloth-UD-IQ4_XS"),
        "pack_dir": ("packs", "unsloth-ud-iq4_xs"),
        "shard_native": SHARD_NAMES[0],
        "shard_ple": PLE_SHARD_NAME,
    },
    # Same base model and revision as IQ4_XS (HF Dynamic v3.1 re-shard, 111 GB on disk).
    # Benchmarks q4kxl-ab-20261110 and buildtask-20261110 ran this exact combination on
    # the fork with the IQ4-trained expert profile retained (the serve boot gate needs it).
    "q4_k_xl": {
        "model_key": "qwen3.8-flash-next-unsloth-ud-q4_k_xl",
        "profile_stem": "strata-unsloth-ud-q4_k_xl-nvfp4fork-uncensored",
        "model_dir": ("models", "unsloth-UD-Q4_K_XL"),
        "pack_dir": ("packs", "unsloth-ud-q4_k_xl"),
        "shard_native": "Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00004.gguf",
        "shard_ple": "Qwen3.8-Flash-Next-UD-Q4_K_XL-00004-of-00004.gguf",
    },
}


def _template_path(repository_root: Path, mode: str) -> Path:
    return repository_root / "profiles" / f"{PROFILE_STEM}-{mode}.json.template"


def _replace_tokens(value: Any, replacements: dict[str, str]) -> Any:
    if isinstance(value, dict):
        return {key: _replace_tokens(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_replace_tokens(item, replacements) for item in value]
    if isinstance(value, str):
        for token, replacement in replacements.items():
            value = value.replace(token, replacement)
        return value
    return value


def render_profile(
    repository_root: Path,
    mode: str,
    strata_root: Path,
    data_root: Path,
    output_path: Path,
    context: int = 262144,
    gpus: str | None = None,
    model: str = "iq4_xs",
) -> Path:
    if mode not in ("on", "off"):
        raise ValueError("mode must be 'on' or 'off'")
    if type(context) is not int or context not in CONTEXT_SIZES:
        raise ValueError("context must be 262144 or 1048576")
    variant = MODEL_VARIANTS.get(model)
    if variant is None:
        raise ValueError("model must be one of: " + ", ".join(sorted(MODEL_VARIANTS)))
    repository_root = repository_root.resolve()
    strata_root = strata_root.resolve()
    data_root = data_root.resolve()
    if __package__:
        from .strata_fork_update import selected_fork
    else:
        from strata_fork_update import selected_fork
    fork_root = selected_fork(strata_root).resolve()
    model_root = data_root.joinpath(*variant["model_dir"])
    pack_root = data_root.joinpath(*variant["pack_dir"])
    replacements = {
        "@FORK_ROOT@": str(fork_root),
        "@MODEL_ROOT@": str(model_root),
        "@PACK_ROOT@": str(pack_root),
        "@STRATA_DATA_ROOT@": str(data_root),
        "@STRATA_ROOT@": str(strata_root),
    }
    if model != "iq4_xs":
        base = MODEL_VARIANTS["iq4_xs"]
        # The templates are IQ4_XS literals; swap the file names, log stem and model id in one pass.
        replacements[base["shard_native"]] = variant["shard_native"]
        replacements[base["shard_ple"]] = variant["shard_ple"]
        replacements[base["model_key"]] = variant["model_key"]
        replacements[PROFILE_STEM] = variant["profile_stem"]
    template = json.loads(_template_path(repository_root, mode).read_text(encoding="utf-8"))
    profile = _replace_tokens(template, replacements)
    name_suffix = ""
    if context != 262144:
        args = profile["args"]
        args[args.index("--max-context") + 1] = str(context)
        # Keep trained rotations for short dialogs and extend only when needed.
        args.extend(["--rope-scaling", "dynamic", "--rope-scale", "4"])
        profile["rope_auto"] = True
        name_suffix += "-1m"
    if gpus:
        parts = [part.strip() for part in str(gpus).split(",")]
        if len(parts) != 2 or any(not part.isdigit() for part in parts) or parts[0] == parts[1]:
            raise ValueError("gpus must be two different GPU numbers, for example 1,0")
        # Layer split (--layer-split): both cards run model layers. The engine stages the
        # list in order and keeps the head, the draft and the verify on the LAST
        # card (docs/MULTI_GPU.md: the last card is Main), so the quiet card goes
        # last and the card driving the display only runs its share of the layers.
        # Control vectors work across a split (MULTI_GPU.md "Limits").
        profile["gpu"] = [int(parts[0]), int(parts[1])]
        profile["gpu_order"] = "as_given"
        profile["args"] += ["--layer-split", "auto"]
        # Measured 2026-11-13 on the 2x RTX 3090 Ti rig (IQ4_XS 1M split, engine 0.1.44.1 fork):
        # decode at a filled ~241K context went 48.3 -> 52.7 tok/s (+9%), warm reuse unchanged,
        # one cold 241K fill cost 1.6% (inside the run-to-run band); per-card VRAM fell about
        # 160 MiB as documented. The mechanism (overlapped verify windows) is context-size
        # independent and docs/MULTI_GPU.md shows the same gain at 4K~32K prompts, so all
        # dual profiles get it, 262K included (user decision, applied for consistency).
        profile["args"] += ["--pipeline-windows", "2"]
        name_suffix += "-2gpu"
    if name_suffix:
        profile["log"] = str(Path(profile["log"]).with_name(Path(profile["log"]).stem + name_suffix + ".log"))
    gpu_override = os.environ.get("STRATA_SERVER_GPU")
    if gpu_override is not None and not gpus:
        gpu = int(gpu_override)
        if gpu < 0:
            raise ValueError("STRATA_SERVER_GPU must be a nonnegative GPU index")
        profile["gpu"] = gpu
    # A/B knob for engine flags the launchers do not render yet, for example
    # STRATA_PROFILE_EXTRA_ARGS="--pipeline-windows 2". A helper BAT sets it and calls
    # the normal launcher; a supervisor relaunch without the env reverts the profile.
    extra_args = os.environ.get("STRATA_PROFILE_EXTRA_ARGS")
    if extra_args:
        profile["args"] += extra_args.split()
    serialized = json.dumps(profile, ensure_ascii=False, indent=2) + "\n"
    unresolved = (
        "@FORK_ROOT@",
        "@MODEL_ROOT@",
        "@PACK_ROOT@",
        "@STRATA_DATA_ROOT@",
        "@STRATA_ROOT@",
    )
    if any(token in serialized for token in unresolved):
        raise ValueError("profile still contains an unresolved path token")
    output_path = output_path.expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(serialized, encoding="utf-8")
    os.replace(temporary, output_path)
    return output_path


def validate_templates(repository_root: Path) -> list[str]:
    results: list[str] = []
    for mode, expected in (("on", True), ("off", False)):
        profile = json.loads(_template_path(repository_root, mode).read_text(encoding="utf-8"))
        args = profile.get("args", [])
        assert profile.get("uncensored") is expected, f"{mode}: incorrect uncensored default"
        assert bool(profile.get("ban_cjk_tokens")) is True, f"{mode}: wrong CJK ban default"
        assert profile.get("model_name") == MODEL_KEY, f"{mode}: wrong model id"
        assert profile.get("port") == 8080 and profile.get("gpu") == 1, f"{mode}: wrong endpoint/GPU"
        assert profile.get("sampling") == {"temperature": 1.0, "top_p": 0.95, "top_k": 20,
                                           "frequency_penalty": 0.3}
        assert profile.get("reasoning_budget_tokens") == 8192
        assert "--max-context" in args, f"{mode}: missing context limit"
        assert args[args.index("--max-context") + 1] == "262144", f"{mode}: wrong context limit"
        assert "--ple-gguf" in args, f"{mode}: missing IQ4_XS PLE shard"
        assert args[args.index("--native") + 1].endswith(SHARD_NAMES[0])
        assert args[args.index("--ple-gguf") + 1].endswith(PLE_SHARD_NAME)
        assert args[args.index("--pack") + 1] == "@PACK_ROOT@"
        assert args[args.index("--spec") + 1] == "4", f"{mode}: wrong MTP depth"
        assert args[args.index("--spec-min-p") + 1] == "0.5", f"{mode}: wrong MTP threshold"
        # On the 3090 Ti box 448 left 357 MiB of VRAM free at load and prefill died
        # of an illegal memory access under WDDM paging (#2065). Free at load equals
        # 357 + (reserve - 448); a 2026-11-01 sweep crashed at 549 MiB free and
        # passed at 679. A 2026-11-07 paired pass measured auto:16384 at +10.8% on
        # a 146,798-token cold read, and the read rate was the same at every reserve
        # from 512 to 1216, so the 16384 chunk returns with the margin at 1216
        # (1,123 MiB free at load; the engine's below-1024 note can still show when
        # the desktop grows - expected, like the 768 note in the 2026-11-01 record).
        # Measured details: docs/STRATA_1M_CONTEXT_KO.md.
        assert args[args.index("--vram-reserve-mib") + 1] == "1216"
        assert args[args.index("--prefill") + 1] == "auto:16384"
        # Measured 2026-11-20 on the 2x RTX 3090 / 128 GiB rig (bench q4-ccache-long-20261120, arms
        # C8192-base and C16384, both production-equivalent engine argv). A parked conversation costs
        # 15.4 MiB per 1,000 tokens (943,472 tokens = 15,274,536,192 B = 14,566 MiB). At 8,192 such a
        # conversation cannot be parked at all - the engine logs "skip parking (snapshot 14566 MiB
        # exceeds available budget)" and the resume is a full re-read: 255.80 s against its own 256.89 s
        # cold read. At 16,384 the same switch-away parks in 6.85 s and the resume takes 5.93 s
        # (restored 943,467 tokens in 3.19 s), so 250 s come back per return to a long conversation,
        # x43.3. The cap costs nothing until something is actually parked, and the min-free guard below
        # is what stops it when RAM is short (free RAM 11.62 GiB after that park, against the 8,192 MiB
        # floor): the refusal is a skipped park and a cold read, never a stall. 16,384 reaches about
        # 1,041,700 tokens; a maximal 1,048,576-token conversation needs ~16.5 GiB and is still refused.
        # Two long conversations at once need ~29.2 GiB parked plus the guard - out of reach here, so
        # slots 2 still holds one long conversation in practice.
        # Floor lowered 8,192 -> 4,096 on 2026-11-26: the live 1M log showed a 467K conversation
        # (snapshot ~7.4 GiB) permanently refused parking against the old floor with only ~15 GiB
        # free, so every turn cold-read ~460K tokens (~190 s); at 4,096 admission passes again.
        # The engine default is 2,560; this floor only gates parks and session files, never decode.
        # Lowered again to 2,048 on 2026-11-27: at a 926K conversation (snapshot ~14.3 GiB) the
        # 4,096 floor missed admission by about 200 MiB twice while free RAM swung between ~5 and
        # ~18 GiB; a refusal is only a cold read, so the smaller guard wins on this 128 GiB box.
        # Both templates carry the whole cache block identically since 2026-11-26: the one intended
        # difference between the launchers is the uncensoring itself (user rule), checked below.
        for option, expected_cache in (
            ("--conversation-cache-mib", "16384"),
            ("--conversation-cache-slots", "2"),
            ("--conversation-cache-min-free-mib", "2048"),
            ("--conversation-cache-min-tokens", "16384"),
        ):
            assert args.count(option) == 1 and args[args.index(option) + 1] == expected_cache, f"{mode}: wrong {option}"
        assert "--control-vector-scaled" in args, f"{mode}: missing control vector"
        assert args[args.index("--control-vector-layer-range") + 1 :][:2] == ["8", "33"]
        assert profile.get("vision", {}).get("gpu") is False, f"{mode}: vision should use CPU"
        assert profile.get("vision", {}).get("model", "").startswith("@MODEL_ROOT@")
        serialized = json.dumps(profile)
        for token in ("@STRATA_ROOT@", "@STRATA_DATA_ROOT@", "@FORK_ROOT@", "@MODEL_ROOT@", "@PACK_ROOT@"):
            assert token in serialized, f"{mode}: expected token missing: {token}"
        results.append(f"PASS template={mode} uncensored={str(expected).lower()} context=262144")
    on_profile = json.loads(_template_path(repository_root, "on").read_text(encoding="utf-8"))
    off_profile = json.loads(_template_path(repository_root, "off").read_text(encoding="utf-8"))
    differing = {key for key in set(on_profile) | set(off_profile) if on_profile.get(key) != off_profile.get(key)}
    assert differing == {"uncensored", "log"}, f"on/off templates differ beyond the uncensoring: {sorted(differing)}"
    assert on_profile["log"].replace("-on.log", "-off.log") == off_profile["log"], "on/off log names must mirror each other"
    return results


def verify_assets(
    repository_root: Path,
    data_root: Path,
    fork_root: Path,
) -> tuple[bool, list[str]]:
    manifest_path = repository_root / DEFAULT_MANIFEST
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("model", {}).get("revision") != MODEL_REVISION:
        raise ValueError("artifact manifest does not match the pinned UD-IQ4_XS revision")
    roots = {
        "data": data_root,
        "model": data_root / "models" / "unsloth-UD-IQ4_XS",
        "pack": data_root / "packs" / "unsloth-ud-iq4_xs",
        "fork": fork_root,
        "strata": repository_root,
    }
    results: list[str] = []
    passed = True
    for artifact in manifest["files"]:
        base = roots[artifact["root"]]
        path = base / Path(artifact["path"])
        if not path.is_file():
            results.append(f"FAIL missing {artifact['root']}/{artifact['path']}")
            passed = False
            continue
        size = path.stat().st_size
        if size != artifact["size"]:
            results.append(
                f"FAIL size {artifact['root']}/{artifact['path']} "
                f"expected={artifact['size']} actual={size}"
            )
            passed = False
            continue
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
                digest.update(block)
        actual_hash = digest.hexdigest()
        if actual_hash != artifact["sha256"]:
            results.append(
                f"FAIL sha256 {artifact['root']}/{artifact['path']} "
                f"expected={artifact['sha256']} actual={actual_hash}"
            )
            passed = False
        else:
            results.append(f"PASS {artifact['root']}/{artifact['path']} sha256={actual_hash}")
    return passed, results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    selected = commands.add_parser("fork-root", help="resolve the shared active NVFP4 bundle")
    selected.add_argument("--strata-root", type=Path, required=True)

    render = commands.add_parser("render-profile", help="render one ON/OFF runtime profile")
    render.add_argument("--mode", choices=("on", "off"), required=True)
    render.add_argument("--strata-root", type=Path, required=True)
    render.add_argument("--data-root", type=Path, default=Path.home() / "Strata-data")
    render.add_argument("--output", type=Path, required=True)
    render.add_argument("--context", type=int, choices=CONTEXT_SIZES, default=262144)
    render.add_argument("--model", choices=tuple(sorted(MODEL_VARIANTS)), default="iq4_xs",
                        help="model variant (default: the existing IQ4_XS contract)")
    render.add_argument("--gpus", help="two nvidia-smi cards, for example 0,1: both run model layers "
                                       "(layer split); the last one runs the head, the draft and the verify")

    validate = commands.add_parser("validate-templates", help="check the portable ON/OFF templates")
    validate.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[1])

    verify = commands.add_parser("verify-assets", help="hash-check model, pack, and fork files")
    verify.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[1])
    verify.add_argument("--data-root", type=Path, default=Path.home() / "Strata-data")
    verify.add_argument(
        "--fork-root",
        type=Path,
        default=Path(__file__).resolve().parents[1] / FORK_RELATIVE,
    )

    args = parser.parse_args(argv)
    try:
        if args.command == "fork-root":
            if __package__:
                from .strata_fork_update import selected_fork
            else:
                from strata_fork_update import selected_fork
            print(selected_fork(args.strata_root.resolve()))
        elif args.command == "render-profile":
            path = render_profile(
                args.strata_root.resolve(),
                args.mode,
                args.strata_root,
                args.data_root,
                args.output,
                args.context,
                args.gpus,
                args.model,
            )
            print(path)
        elif args.command == "validate-templates":
            for result in validate_templates(args.repository_root.resolve()):
                print(result)
        else:
            passed, results = verify_assets(
                args.repository_root.resolve(),
                args.data_root.resolve(),
                args.fork_root.resolve(),
            )
            for result in results:
                print(result)
            if not passed:
                return 1
    except (OSError, ValueError, AssertionError, json.JSONDecodeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
