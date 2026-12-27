"""Fail-closed campaign preflight for upload-folder delivery."""
import json
import hashlib
import re
from math import isfinite
from datetime import date
from pathlib import Path

CHECKS = (
    "campaign", "rules", "source_and_rights", "branding", "paid_disclosure",
    "disclosure_timing", "platform_disclosures", "facecam_and_voice", "captions",
    "truthful_edit", "technical", "sound_licensing", "allowed_footage", "playback",
)
MANUAL = "NEEDS MANUAL REVIEW"
RULES = Path(__file__).parent / "campaigns"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _campaign_config(campaign, root=None) -> dict:
    if not isinstance(campaign, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", campaign):
        raise ValueError("Invalid campaign identifier")
    path = (Path(root) if root is not None else PROJECT_ROOT) / "campaigns" / campaign / "config" / "campaign.json"
    cfg = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(cfg, dict):
        raise ValueError("Campaign authorization must be a JSON object")
    return cfg


def rules_path(campaign, root=None) -> Path:
    """Campaign rules: the legacy app folder first, else campaigns/<id>/config/rules.json."""
    legacy = RULES / f"{campaign}.rules.json"
    if legacy.is_file():
        return legacy
    return (Path(root) if root is not None else PROJECT_ROOT) / "campaigns" / campaign / "config" / "rules.json"


def load_profile(campaign, root=None) -> dict:
    """Clipping profile: legacy app JSON if present, else derived from the campaign workspace config.

    Nothing is guessed: overlay and facecam_box stay None unless the campaign states them.
    """
    legacy = RULES / f"{campaign}.json"
    if legacy.is_file():
        return json.loads(legacy.read_text(encoding="utf-8-sig"))
    cfg = _campaign_config(campaign, root)
    overlay = (cfg.get("render") or {}).get("overlay")
    profile = {"name": cfg.get("name", campaign),
               "overlay": overlay.get("file") if isinstance(overlay, dict) else overlay,
               "facecam_box": cfg.get("facecam_box")}
    for key in ("allowed_channels", "content_kind", "require_facecam", "no_third_party_media"):
        if key in cfg:
            profile[key] = cfg[key]
    return profile


# Sounds the owner has not cleared. Blocked by name even if a manifest entry is later relabelled.
BLOCKED_SOUND_NAMES = ("among-us", "amongus", "among_us", "illuminati", "rizz")


def sound_blocker(record) -> str:
    """Reason an asset with audio may not be used, or an empty string."""
    text = " ".join(str(record.get(k) or "") for k in ("id", "filename", "title", "relative_path")).lower()
    if any(name in text for name in BLOCKED_SOUND_NAMES):
        return f"{record.get('id')} is on the uncleared-sound block list"
    if not str(record.get("license_name") or "").strip():
        return f"{record.get('id')} has no license record"
    return ""


def require_production_authorization(campaign=None, root=None) -> str:
    if not campaign:
        raise PermissionError("Production requires an explicit authorized campaign")
    blockers = production_blockers(campaign, root)
    if blockers:
        raise PermissionError("; ".join(blockers))
    return campaign


def require_download_authorization(campaign=None, root=None) -> str:
    campaign = require_production_authorization(campaign, root)
    cfg = _campaign_config(campaign, root)
    if cfg.get("automatic_downloads_allowed") is not True:
        raise PermissionError(
            f"Campaign {campaign} must explicitly set automatic_downloads_allowed=true"
        )
    return campaign


def require_paid_api_authorization(campaign=None, root=None) -> str:
    campaign = require_production_authorization(campaign, root)
    cfg = _campaign_config(campaign, root)
    if cfg.get("paid_apis_allowed") is not True:
        raise PermissionError(f"Campaign {campaign} must explicitly set paid_apis_allowed=true")
    return campaign


def production_blockers(campaign, root=None, *, production_route=None):
    """One lifecycle gate for campaign-aware production and approval paths."""
    if not isinstance(campaign, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", campaign):
        return ["Invalid campaign identifier"]
    try:
        cfg = _campaign_config(campaign, root)
        if cfg.get("id") != campaign or cfg.get("status") != "ACTIVE":
            return [f"Campaign {campaign} is not authorized for production/approval"]
        if "production_allowed" not in cfg:
            return [f"Campaign {campaign} must explicitly set production_allowed=true"]
        if cfg.get("production_allowed") is not True:
            return [f"Campaign {campaign} production_allowed is not true"]
        if campaign == 'freecash-christmas-roadtrip':
            if production_route != 'freecash_bounded_pilot' or cfg.get('dialogue_human_verified') is not True:
                return ['Freecash requires the bounded final-pilot route and human dialogue verification; general production and approval blocked']
            if any(cfg.get(k) is not False for k in ('automatic_publishing','automatic_submission','paid_apis_allowed')):
                return ['Freecash external actions must remain disabled']
        route = (cfg.get("pilot") or {}).get("production_route")
        if route and (campaign != 'tyr-gameplay' or route != 'tyr_bounded_pilot' or production_route != route):
            return ["Controlled pilot requires its bounded production entrypoint; general production and approval remain blocked"]
    except (OSError, ValueError, AttributeError):
        return ["Campaign authorization missing or invalid"]
    return []


def qa_status(report, checks=None):
    """Detections require explicit exact-file review, never a blanket slideshow exemption.

    Reuse audit checks: black_segments/frozen_segments each needs status=PASS and
    nonempty evidence documenting inspected intervals and why they are intentional.
    """
    if str(report.get("auto_result", "")).startswith("FAIL"):
        return "FAIL", report["auto_result"]
    auto = report.get("auto", {})
    failed = [k for k, v in auto.items() if v is False]
    if failed:
        return "FAIL", ", ".join(failed)
    unresolved = []
    for key in ("black_segments", "frozen_segments"):
        count = auto.get(key)
        if type(count) is not int or count < 0:
            unresolved.append(key + " detection missing")
        elif count:
            review = (checks or {}).get(key, {})
            if review.get("status") == "FAIL":
                return "FAIL", key
            if review.get("status") != "PASS" or not isinstance(review.get("evidence"), str) or not review["evidence"].strip():
                unresolved.append(key + " requires documented playback review")
    if auto.get("decodes_cleanly") is not True:
        unresolved.append("decode verification missing")
    return (MANUAL, ", ".join(unresolved)) if unresolved else ("PASS", "")


def disclosure_lead_in(audit, required):
    if required is False and audit.get("paid_disclosure_required") is False:
        return "PASS", ""
    lead = audit.get("disclosure_lead_in", {})
    intro, highlight = lead.get("intro"), lead.get("highlight")
    for intervals in (intro, highlight):
        if not isinstance(intervals, list) or not intervals:
            return MANUAL, "Record the disclosure and highlight source intervals."
        for pair in intervals:
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(t) not in (float, int) or not isfinite(t) for t in pair)
                    or not 0 <= pair[0] < pair[1]):
                return MANUAL, "Invalid disclosure or highlight source interval."
    if any(max(a, c) < min(b, d) for a, b in intro for c, d in highlight):
        return "FAIL", "Disclosure lead-in reuses highlight footage."
    if any(b > c for (_, b), (c, _) in zip(intro, intro[1:])):
        return "FAIL", "Disclosure lead-in repeats or rewinds source footage."
    if lead.get("rendered_transition_checked") is not True:
        return MANUAL, "Inspect the rendered transition for duplicate frames."
    return "PASS", ""


def reaction_montage_source_map(entries):
    """Validate screen order and nonrepeated Twitch ranges for a flashback edit."""
    if not isinstance(entries, list) or not entries:
        return MANUAL, "Record a source map for the reaction montage."
    sources = []
    end = 0.0
    for cut in entries:
        if not isinstance(cut, dict):
            return "FAIL", "Invalid montage cut."
        for key in ("source", "output"):
            pair = cut.get(key)
            if (not isinstance(pair, list) or len(pair) != 2
                    or any(type(t) not in (int, float) or not isfinite(t) for t in pair)
                    or not 0 <= pair[0] < pair[1]):
                return "FAIL", "Invalid montage range."
        if abs(cut["output"][0] - end) > 0.002:
            return "FAIL", "Montage output ranges have a gap or overlap."
        end = cut["output"][1]
        sources.append(cut["source"])
    sources.sort()
    if any(a[1] > b[0] for a, b in zip(sources, sources[1:])):
        return "FAIL", "Reaction montage repeats source footage or dialogue."
    return "PASS", ""


def evaluate(folder, campaign, source, platforms, sha, qa=None, root=None):
    if blockers := production_blockers(campaign, root):
        return MANUAL, "; ".join(blockers)
    if not platforms or not isinstance(platforms, (list, tuple, set)) or not set(platforms) <= {"youtube", "instagram", "tiktok"}:
        return MANUAL, "Explicit supported intended platforms required."
    cfg = json.loads(((root or PROJECT_ROOT) / "campaigns" / campaign / "config/campaign.json").read_text(encoding="utf-8-sig"))
    if cfg.get("blockers"):
        return MANUAL, "Unresolved campaign blockers: " + "; ".join(map(str, cfg["blockers"]))
    names = {"youtube": "youtube", "youtube shorts": "youtube", "instagram": "instagram", "instagram reels": "instagram", "tiktok": "tiktok"}
    skipped = {p.lower() for p in cfg.get("skipped_platforms", [])}
    allowed = {names.get(p.lower()) for p in cfg.get("platforms", []) if p.lower() not in skipped}
    if None in allowed or not set(platforms) <= allowed:
        return MANUAL, "Requested platforms are not verified in the campaign configuration."
    with Path(source).open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            return "FAIL", "Export hash mismatch."
    rules_file = rules_path(campaign, root)
    audit_path = folder / "compliance" / f"{source.stem}.json"
    if not rules_file.is_file() or not audit_path.is_file():
        return MANUAL, "Campaign rules or exact-file checklist missing."
    rules = json.loads(rules_file.read_text(encoding="utf-8-sig"))
    audit = json.loads(audit_path.read_text(encoding="utf-8-sig"))
    if (audit.get("sha256", "").lower() != sha.lower() or audit.get("campaign") != campaign
            or not rules.get("version") or audit.get("rules_version") != rules.get("version")
            or not set(platforms) <= set(audit.get("platforms", []))):
        return MANUAL, "Checklist does not cover this exact export, rules version, or platforms."
    required = rules.get("paid_disclosure_required")
    if type(required) is not bool or audit.get("paid_disclosure_required") is not required:
        return MANUAL, "Resolve the campaign's advertising disclosure requirement."
    status, reason = disclosure_lead_in(audit, required)
    if status == "FAIL":
        return status, reason

    if audit.get("edit_style") == "reaction_montage":
        map_status, map_reason = reaction_montage_source_map(audit.get("edited_source_map"))
        if map_status == "FAIL":
            return map_status, map_reason
        if map_status != "PASS" and status == "PASS":
            status, reason = map_status, map_reason

    checks = audit.get("checks", {})
    if not isinstance(checks, dict):
        return MANUAL, "Invalid compliance checklist."
    if qa is not None:
        if qa.get("sha256") != sha or qa.get("campaign") != campaign:
            return MANUAL, "QA does not cover this exact export and campaign."
        technical_status, technical_reason = qa_status(qa, checks)
        if technical_status != "PASS":
            return technical_status, technical_reason
    failed, unresolved = [], []
    for check in dict.fromkeys((*CHECKS, *checks)):
        result = checks.get(check, {})
        if not isinstance(result, dict):
            unresolved.append(check)
            continue
        if result.get("status") == "FAIL":
            failed.append(check)
        elif result.get("status") != "PASS" or not isinstance(result.get("evidence"), str) or not result["evidence"].strip():
            unresolved.append(check)
    if failed:
        return "FAIL", ", ".join(failed)
    if (rules.get("status") != "PASS" or rules.get("verified_on") != date.today().isoformat()
            or not rules.get("sources") or rules.get("unverified")):
        return MANUAL, "Confirm complete campaign rules and current official terms today."
    if status != "PASS":
        unresolved.append(reason)
    if unresolved:
        return MANUAL, ", ".join(unresolved)
    return "PASS", str(audit_path)
