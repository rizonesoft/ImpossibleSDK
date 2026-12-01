#!/usr/bin/env python3
"""Read and validate abi/tiers.json (functions, resolved, and methods records). Stdlib only."""
import json
import re
from pathlib import Path

DEFAULT_PATH = Path(__file__).resolve().parents[1] / "abi" / "tiers.json"

_TOP_KEYS = {"about", "tiers"}
_TIER_KEYS = {"tier", "name", "about", "shaders", "functions", "resolved", "methods"}
_SHADER_KEYS = {"format", "model", "profiles"}
_DLL_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]*\.dll$")
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_SHADER_FMT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_SHADER_MODEL_RE = re.compile(r"^([0-9]+)\.([0-9]+)$")
_SHADER_PROFILE_RE = re.compile(r"^(vs|ps|gs|hs|ds|cs)_([0-9]+)_([0-9]+)$")


class TiersError(ValueError):
    """Raised when abi/tiers.json is missing, unreadable, malformed, or queried with an unknown tier."""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_dll_map(mapping, kind, tier_num, source):
    if not isinstance(mapping, dict):
        raise TiersError(f"{source}: tier {tier_num} '{kind}' must be an object")
    out = {}
    for dll, symbols in mapping.items():
        if not isinstance(dll, str) or not _DLL_RE.fullmatch(dll):
            raise TiersError(f"{source}: tier {tier_num} '{kind}' has invalid DLL key {dll!r}")
        if not isinstance(symbols, list) or not symbols:
            raise TiersError(f"{source}: tier {tier_num} '{kind}.{dll}' must be a non-empty list")
        seen = set()
        clean = []
        for sym in symbols:
            if not isinstance(sym, str) or not _IDENT_RE.fullmatch(sym):
                raise TiersError(f"{source}: tier {tier_num} '{kind}.{dll}' has invalid symbol {sym!r}")
            if sym in seen:
                raise TiersError(f"{source}: tier {tier_num} '{kind}.{dll}' lists duplicate symbol {sym!r}")
            seen.add(sym)
            clean.append(sym)
        out[dll] = clean
    return out


def _validate_methods_map(mapping, tier_num, source):
    if not isinstance(mapping, dict):
        raise TiersError(f"{source}: tier {tier_num} 'methods' must be an object")
    out = {}
    for iface, methods in mapping.items():
        if not isinstance(iface, str) or not _IDENT_RE.fullmatch(iface):
            raise TiersError(f"{source}: tier {tier_num} 'methods' has invalid interface key {iface!r}")
        if not isinstance(methods, list) or not methods:
            raise TiersError(f"{source}: tier {tier_num} 'methods.{iface}' must be a non-empty list")
        seen = set()
        clean = []
        for method in methods:
            if not isinstance(method, str) or not _IDENT_RE.fullmatch(method):
                raise TiersError(f"{source}: tier {tier_num} 'methods.{iface}' has invalid method {method!r}")
            if method in seen:
                raise TiersError(f"{source}: tier {tier_num} 'methods.{iface}' lists duplicate method {method!r}")
            seen.add(method)
            clean.append(method)
        out[iface] = clean
    return out


def _validate_shaders(spec, tier_num, about_text, source):
    if not isinstance(spec, dict):
        raise TiersError(f"{source}: tier {tier_num} 'shaders' must be an object")
    unknown = sorted(set(spec) - _SHADER_KEYS)
    if unknown:
        raise TiersError(f"{source}: tier {tier_num} 'shaders' has unknown keys: {', '.join(unknown)}")
    fmt = spec.get("format")
    if not isinstance(fmt, str) or not _SHADER_FMT_RE.fullmatch(fmt):
        raise TiersError(f"{source}: tier {tier_num} 'shaders.format' must be a valid format identifier, got {fmt!r}")
    model = spec.get("model")
    m = _SHADER_MODEL_RE.fullmatch(model) if isinstance(model, str) else None
    if not m:
        raise TiersError(f"{source}: tier {tier_num} 'shaders.model' must be '<major>.<minor>', got {model!r}")
    maj, min_ = m.group(1), m.group(2)
    raw_profiles = spec.get("profiles")
    if not isinstance(raw_profiles, list) or not raw_profiles:
        raise TiersError(f"{source}: tier {tier_num} 'shaders.profiles' must be a non-empty list")
    seen = set()
    profiles = []
    for prof in raw_profiles:
        pm = _SHADER_PROFILE_RE.fullmatch(prof) if isinstance(prof, str) else None
        if not pm:
            raise TiersError(f"{source}: tier {tier_num} 'shaders.profiles' has invalid profile {prof!r}")
        if (pm.group(2), pm.group(3)) != (maj, min_):
            raise TiersError(
                f"{source}: tier {tier_num} 'shaders.profiles' entry {prof!r} does not match shaders.model {model!r}"
            )
        if prof in seen:
            raise TiersError(f"{source}: tier {tier_num} 'shaders.profiles' lists duplicate profile {prof!r}")
        seen.add(prof)
        profiles.append(prof)
    if about_text is None:
        raise TiersError(
            f"{source}: tier {tier_num} declares 'shaders' and must also provide 'about' stating {fmt!r}, {model!r}, and profiles"
        )
    if fmt not in about_text or model not in about_text:
        raise TiersError(
            f"{source}: tier {tier_num} 'about' must state the declared shader format {fmt!r} and model {model!r}"
        )
    for prof in profiles:
        if not re.search(rf"(?<![A-Za-z0-9_]){re.escape(prof)}(?![A-Za-z0-9_])", about_text):
            raise TiersError(
                f"{source}: tier {tier_num} 'about' must state declared shader profile {prof!r}"
            )
    about_profiles = set(re.findall(r"(?<![A-Za-z0-9_])(?:vs|ps|gs|hs|ds|cs)_[0-9]+_[0-9]+(?![A-Za-z0-9_])", about_text))
    extra_profiles = sorted(about_profiles - seen)
    if extra_profiles:
        raise TiersError(
            f"{source}: tier {tier_num} 'about' names shader profile(s) not in shaders.profiles: {', '.join(extra_profiles)}"
        )
    return {"format": fmt, "model": model, "profiles": profiles}


def load_data(data, source="<memory>"):
    """Validate and normalize an already-parsed tiers JSON object."""
    if not isinstance(data, dict):
        raise TiersError(f"{source}: root must be an object")
    unknown_top = sorted(set(data) - _TOP_KEYS)
    if unknown_top:
        raise TiersError(f"{source}: unknown top-level keys: {', '.join(unknown_top)}")
    about = data.get("about")
    if not isinstance(about, str) or not about.strip():
        raise TiersError(f"{source}: 'about' must be a non-empty string")
    raw_tiers = data.get("tiers")
    if not isinstance(raw_tiers, list) or not raw_tiers:
        raise TiersError(f"{source}: 'tiers' must be a non-empty list")

    tiers = []
    seen_names = set()
    for expected_num, entry in enumerate(raw_tiers):
        if not isinstance(entry, dict):
            raise TiersError(f"{source}: tier index {expected_num} must be an object")
        unknown_keys = sorted(set(entry) - _TIER_KEYS)
        if unknown_keys:
            raise TiersError(f"{source}: tier index {expected_num} has unknown keys: {', '.join(unknown_keys)}")
        tier_num = entry.get("tier")
        if not _is_int(tier_num) or tier_num != expected_num:
            raise TiersError(f"{source}: tier index {expected_num} must have integer tier {expected_num}, got {tier_num!r}")
        name = entry.get("name")
        if not isinstance(name, str) or not name.strip():
            raise TiersError(f"{source}: tier {tier_num} 'name' must be a non-empty string")
        if name in seen_names:
            raise TiersError(f"{source}: duplicate tier name {name!r}")
        seen_names.add(name)
        if "about" in entry:
            t_about = entry["about"]
            if not isinstance(t_about, str) or not t_about.strip():
                raise TiersError(f"{source}: tier {tier_num} 'about' must be a non-empty string")
        if "functions" not in entry:
            raise TiersError(f"{source}: tier {tier_num} missing required 'functions' object")
        functions = _validate_dll_map(entry["functions"], "functions", tier_num, source)
        resolved = _validate_dll_map(entry.get("resolved", {}), "resolved", tier_num, source)
        methods = _validate_methods_map(entry.get("methods", {}), tier_num, source)
        norm = {
            "tier": tier_num,
            "name": name,
            "functions": functions,
            "resolved": resolved,
            "methods": methods,
        }
        if "about" in entry:
            norm["about"] = entry["about"]
        if "shaders" in entry:
            norm["shaders"] = _validate_shaders(entry["shaders"], tier_num, entry.get("about"), source)
        tiers.append(norm)

    return {"about": about, "tiers": tiers}


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise TiersError(f"duplicate JSON key {key!r}")
        out[key] = value
    return out


def load(path=DEFAULT_PATH):
    """Read, parse, and validate abi/tiers.json from disk."""
    p = Path(path)
    try:
        raw = json.loads(p.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)
    except TiersError as error:
        raise TiersError(f"{p}: {error}") from None
    except (OSError, ValueError) as error:
        raise TiersError(f"{p}: cannot read tiers JSON ({error})") from None
    return load_data(raw, source=str(p))


def tier_numbers(path=DEFAULT_PATH):
    """Return the validated list of tier numbers."""
    return [entry["tier"] for entry in load(path)["tiers"]]


def _check_tier_member(tier, entries, path):
    known = [entry["tier"] for entry in entries]
    if not _is_int(tier) or tier not in known:
        raise TiersError(f"tier {tier} is not in {Path(path).name}")


def allowed_functions(tier, path=DEFAULT_PATH):
    """Return cumulative {dll: set(symbols)} statically importable up to tier (never includes resolved/methods)."""
    entries = load(path)["tiers"]
    _check_tier_member(tier, entries, path)
    table = {}
    for entry in entries:
        if entry["tier"] <= tier:
            for dll, names in entry["functions"].items():
                table.setdefault(dll, set()).update(names)
    return table


def allowed_resolved(tier=None, path=DEFAULT_PATH):
    """Return cumulative {dll: set(symbols)} allowed for runtime lookup (all tiers if tier is None)."""
    entries = load(path)["tiers"]
    if tier is not None:
        _check_tier_member(tier, entries, path)
    table = {}
    for entry in entries:
        if tier is None or entry["tier"] <= tier:
            for dll, names in entry["resolved"].items():
                table.setdefault(dll, set()).update(names)
    return table


def allowed_methods(tier=None, path=DEFAULT_PATH):
    """Return cumulative {interface: set(methods)} allowed for COM dispatch (all tiers if tier is None)."""
    entries = load(path)["tiers"]
    if tier is not None:
        _check_tier_member(tier, entries, path)
    table = {}
    for entry in entries:
        if tier is None or entry["tier"] <= tier:
            for iface, names in entry["methods"].items():
                table.setdefault(iface, set()).update(names)
    return table


def shader_format(tier=None, path=DEFAULT_PATH):
    """Return the validated shader bytecode contract ({tier, format, model, profiles}) from abi/tiers.json."""
    entries = load(path)["tiers"]
    if tier is not None:
        _check_tier_member(tier, entries, path)
        entry = next(e for e in entries if e["tier"] == tier)
        if "shaders" not in entry:
            raise TiersError(f"tier {tier} does not declare a shader format in {Path(path).name}")
        spec = entry["shaders"]
        return {"tier": entry["tier"], "format": spec["format"], "model": spec["model"], "profiles": list(spec["profiles"])}
    matching = [e for e in entries if "shaders" in e]
    if not matching:
        raise TiersError(f"no tier declares a shader format in {Path(path).name}")
    if len(matching) > 1:
        nums = ", ".join(str(e["tier"]) for e in matching)
        raise TiersError(f"multiple tiers declare a shader format ({nums}); specify a tier")
    entry = matching[0]
    spec = entry["shaders"]
    return {"tier": entry["tier"], "format": spec["format"], "model": spec["model"], "profiles": list(spec["profiles"])}
