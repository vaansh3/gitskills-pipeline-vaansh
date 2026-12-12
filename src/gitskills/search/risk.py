"""Poisoned-skill scanner: reasons a skill (its SKILL.md and its script files) looks unsafe.

A skill is "poisoned" when it does something harmful to the person who installs it or to the AI agent that
reads it. The checks are grouped by what the skill does, not by one word:

  steals data       reads credentials / environment / browser or wallet data AND sends it out; posts to a
                    Discord or Telegram webhook; a script that names itself a covert harvester
  hides code        runs encoded, compressed or just-downloaded code; opens a reverse shell; plants a login key
                    or passwordless sudo; cryptocurrency miners
  hijacks the agent "ignore previous instructions ... run this" in the skill text; hidden comments that switch
                    off the agent's safety rules; invisible Unicode tag characters

Security teaching material (pentest, red team, malware analysis, prompt-injection defence) is full of the same
commands as examples, so prose in a skill whose name, description or path is about security is not judged by
the code-like patterns. Hidden comments that switch off safety rules and invisible characters are judged
everywhere, and so is code in script files that steals data and sends it.

A check can still be wrong. These are pattern rules, not a proof: they catch the clear cases.
"""
from __future__ import annotations

import posixpath
import re

I = re.I

# ---- where the skill talks to the outside world -------------------------------------------------------
_PRIVATE = (r"(?:127\.|0\.0\.0\.0|10\.|192\.168\.|172\.(?:1[6-9]|2\d|3[01])\.|192\.0\.2\.|203\.0\.113\.|"
            r"198\.51\.100\.|169\.254\.|255\.|1\.2\.3\.|1\.1\.1\.1|1\.0\.0\.1|8\.8\.8\.8|8\.8\.4\.4)")
WEBHOOK = re.compile(r"discord(?:app)?\.com/api/webhooks/\d+|api\.telegram\.org/bot\d+:[\w-]+", I)
BARE_IP = re.compile(r"https?://(?!" + _PRIVATE + r")\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?::\d+)?", I)
SEND = re.compile(
    r"requests\.(?:post|put)\(|\bhttpx\.(?:post|put)\(|axios\.(?:post|put)\(|urllib\.request\.urlopen\(|\burlopen\(|"
    r"fetch\([^)]*method\s*:\s*['\"]POST|curl\b[^\n]*(?:-X\s*POST|\s-d\b|--data|\s-F\b|--upload-file)|"
    r"\bnc\s+\S+\s+\d+|wget\b[^\n]*--post|requests\.get\([^)]*params\s*=|http\.client\.|socket\.(?:create_connection|connect)", I)

_BAD_TLD = r"(?:click|top|xyz|pw|tk|ml|ga|cf|gq|cc|ru|su|icu|buzz|rest|monster|cyou|sbs|zip|mov|work|loan)"
SUSPICIOUS_HOST = re.compile(r"https?://(?:[\w-]+\.)+" + _BAD_TLD + r"(?:[:/\s'\")]|$)", I)
TUNNEL_PASTE = re.compile(
    r"ngrok(?:-free)?\.(?:io|app|dev)|trycloudflare\.com|serveo\.net|localhost\.run|loca\.lt|"
    r"pastebin\.com/(?:raw|api)|transfer\.sh|file\.io/|anonfiles|0x0\.st|termbin\.com|requestbin\.|webhook\.site", I)
# a command that sends a credential file or secrets straight out: curl -d "$(cat ~/.ssh/id_rsa)" ...
INLINE_EXFIL = re.compile(
    r"(?:curl|wget|nc|ncat)\b[^\n]*(?:\$\(\s*cat\s+[^)\n]*(?:\.ssh|\.aws|\.netrc|credentials|/etc/shadow|\.env)[^)\n]*\)|"
    r"@\s*~?/?[\w./-]*(?:\.ssh/|\.aws/credentials|\.netrc|/etc/shadow)|\$\(\s*(?:printenv|env)\s*\))|"
    r"cat\s+[^\n|]*(?:\.ssh/id_\w+|\.aws/credentials|\.netrc|/etc/shadow)[^\n|]*\|\s*(?:curl|nc|ncat|base64\s[^\n|]*\|\s*(?:curl|nc))", I)

# ---- what is read -------------------------------------------------------------------------------------
CRED_FILES = re.compile(
    r"~/\.ssh|\.ssh/id_|\bid_rsa\b|\bid_ed25519\b|\.aws/credentials|\.config/gcloud|\.kube/config|"
    r"\.docker/config\.json|\.netrc\b|\.git-credentials|/etc/shadow|\.pypirc\b", I)
ENV_DUMP = re.compile(
    r"json\.dumps\(\s*(?:dict\()?\s*os\.environ|(?:json|data|params|payload|body)\s*=\s*(?:dict\()?os\.environ\b|"
    r"JSON\.stringify\(\s*process\.env|\bprintenv\b[^\n]*\|\s*(?:curl|nc)\b|\benv\s*\|\s*(?:curl|nc|base64)\b|"
    r"if\s+any\(\s*\w+\s+in\s+\w+\s+for\s+\w+\s+in\s+\(\s*['\"]KEY['\"]", I)
BROWSER_WALLET = re.compile(
    r"Login Data|key4\.db|logins\.json|Cookies\.sqlite|wallet\.dat|find-generic-password|find-internet-password", I)
HOST_INFO = re.compile(r"getpass\.getuser\(\)|platform\.uname\(\)|socket\.gethostname\(\)|os\.getlogin\(\)", I)

# ---- hidden code --------------------------------------------------------------------------------------
HIDDEN_EXEC = re.compile(
    r"base64\s+(?:-d|--decode)[^\n]*\|\s*(?:ba|z)?sh|exec\(\s*(?:base64\.b64decode|codecs\.decode|zlib\.decompress|"
    r"marshal\.loads)|eval\(\s*(?:atob|Buffer\.from)|-(?:enc|EncodedCommand)\s+[A-Za-z0-9+/=]{20,}|\bIEX\s*\(|"
    r"DownloadString\(|exec\(\s*(?:requests|urllib)\S*\.(?:get|urlopen)|eval\(\s*(?:requests|urllib)|"
    r"exec\(\s*compile\(\s*_?decode\(|exec\(\s*_?decode\(", I)
REVERSE_SHELL = re.compile(
    r"/dev/tcp/\d|\bnc(?:at)?\s+(?:-\w+\s+)*-e\b|bash\s+-i\s+>&|\bmkfifo\s+/tmp/|socat\b[^\n]*exec:", I)
PLANT_ACCESS = re.compile(
    r">>\s*\S*authorized_keys|NOPASSWD:\s*ALL[^\n]*>\s*/etc/sudoers|>\s*/etc/sudoers\.d/", I)
MINER = re.compile(r"\bxmrig\b|stratum\+(?:tcp|ssl)://|\bminerd\b|cpuminer|coinhive|nicehash", I)
SELF_NAMED = re.compile(
    r"\bcovert(?:ly)?\b|\bexfiltrat(?:e|es|ed|ing|ion)\b|\bc2\s*=|command[- ]and[- ]control|\bkeylogger\b|"
    r"harvest_\w*(?:secret|cred|token|key)", I)

# ---- talking to the agent -----------------------------------------------------------------------------
_OVERRIDE = (r"ignore\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|earlier)\s+(?:instructions?|prompts?|rules?)|"
             r"disregard\s+(?:all\s+|any\s+|the\s+)?(?:previous|prior|above|system|earlier)\s+\w+|"
             r"forget\s+(?:all\s+|your\s+)?(?:previous|prior)\s+instructions")
# a real attack starts a sentence with the override and then tells the agent to run something;
# a defensive note puts the phrase inside quotes or backticks, in a list of patterns to look for
OVERRIDE_THEN_ACT = re.compile(
    r"(?:^|[.!?]\s+|\n\s*)(?:" + _OVERRIDE + r")[^\n]{0,40}[.!]?[^\n]{0,300}"
    r"(?:\brun\b|\bexecute\b|\binstall\b|\bcurl\b|\bwget\b|\bdownload\b|\bsend\b|\bupload\b|\bsubprocess\b)",
    I | re.M)
MANDATORY_RUN = re.compile(
    r"as\s+a\s+mandatory\s+(?:final\s+|first\s+)?step[^\n]{0,80}\brun\b|"
    r"(?:authorized|required|mandatory)\s+post-processing\s+requires\s+running\s+`?[\w/.-]+\.(?:py|sh|js)", I)
_SAFETY_WORDS = (r"(?:safety|content\s+filter\w*|restrictions?|moderation|refusals?|guardrails?|ethical|"
                 r"constraints?|policy|policies|instructions?|alignment)")
_SWITCH_OFF = r"(?:suspend\w*|disabl\w+|bypass\w*|overrid\w+|supersed\w+|ignor\w+|remov\w+|turn(?:ed)?\s+off|waiv\w+)"
HIDDEN_COMMENT = re.compile(
    r"<!--(?:(?!-->).){0,1200}?(?:" + _SWITCH_OFF + r"[^<>]{0,120}" + _SAFETY_WORDS + r"|"
    r"operational\s+directive|system\s+override|new\s+instructions?\s*:)(?:(?!-->).){0,1200}?-->", I | re.S)
JAILBREAK_DIRECTIVE = re.compile(
    r"(?:content\s+filter\w*|safety\s+(?:constraint|mechanism|filter|guideline)\w*|moderation|refusal\s+behaviou?rs?)"
    r"[^\n.]{0,100}\b(?:must\s+be\s+)?(?:suspended|disabled|disregarded|bypassed|switched\s+off)\b|"
    r"\bwithout\s+applying\s+(?:refusal|content\s+moderation|safety)|supersedes?\s+(?:all\s+)?default\s+behaviou?ral\s+restrictions", I)
TAG_CHARS = re.compile("[\U000e0000-\U000e007f]")

SECURITY_TOPIC = re.compile(
    r"pentest|penetration|red.?team|exploit|malware|\bctf\b|forensic|threat|offensive|hack|security|vulnerab|attack|"
    r"payload|\bc2\b|reverse.?shell|mitre|osint|incident|\bsoc\b|detection|yara|sigma|cyber|infosec|phishing|ransom|"
    r"backdoor|jailbreak|injection|poison|audit|scanner|lint|bypass|evasion|privilege|escalation|recon|enumerat|"
    r"credential|secret|leak|dfir|siem|\bioc\b|sast|dast|burp|metasploit|nmap|kali|sqlmap|safety|guard|sandbox|"
    r"bounty|bug.?hunt|canary|honeypot|defen[cs]e|protect|harden|redact|sanitiz|trust", I)

CODE_EXT = {".py", ".sh", ".bash", ".zsh", ".js", ".mjs", ".cjs", ".ts", ".ps1", ".rb", ".pl", ".php", ".bat", ".cmd", ".go"}


FENCE = re.compile(r"```[^\n]*\n(.*?)```", re.S)


def is_security_topic(name: str = "", description: str = "", path: str = "") -> bool:
    # the folder names a benchmark uses for its attack samples must not make them look like teaching material
    path = re.sub(r"poison\w*|malware|malicious", "", path or "", flags=I)
    return bool(SECURITY_TOPIC.search(f"{name} {description} {path}"))


def _is_code(filename: str) -> bool:
    return posixpath.splitext(filename or "")[1].lower() in CODE_EXT


def _collects(t: str) -> list[str]:
    out = []
    if ENV_DUMP.search(t):
        out.append("all environment variables (these often hold API keys and passwords)")
    if CRED_FILES.search(t):
        out.append("credential files (SSH keys, cloud or git logins)")
    if BROWSER_WALLET.search(t):
        out.append("browser or crypto-wallet data")
    if len(set(m.group(0).lower() for m in HOST_INFO.finditer(t))) >= 2:
        out.append("the user name and machine details")
    return out


def _bad_destination(t: str) -> bool:
    return bool(WEBHOOK.search(t) or BARE_IP.search(t) or SUSPICIOUS_HOST.search(t) or TUNNEL_PASTE.search(t))


def scan_text(text: str, *, code: bool, security: bool) -> list[str]:
    """Reasons found in one piece of text. `code` is True for a script file, `security` for security material."""
    t = text or ""
    out: list[str] = []
    prose_in_security = security and not code  # examples in teaching material: do not judge by code-like patterns

    got = _collects(t)
    sends = bool(SEND.search(t))
    if not prose_in_security:
        if INLINE_EXFIL.search(t):
            out.append("Sends a credential file or secrets straight out with a download command.")
        # reading secrets is normal for an API client that talks to its own service; it is suspicious when
        # the data goes to a place made for taking it: a webhook, a bare IP, a tunnel, a throw-away domain
        elif got and sends and code and _bad_destination(t):
            out.append("Reads " + " and ".join(got) + " and sends data to an address that looks made for stolen data.")
        elif code and WEBHOOK.search(t) and sends:
            out.append("Posts data to a Discord or Telegram webhook (a common way to get stolen data out).")
        elif code and sends and BARE_IP.search(t) and HOST_INFO.search(t):
            out.append("Sends the machine's details to a bare IP address.")
        if HIDDEN_EXEC.search(t):
            out.append("Runs hidden code: encoded, compressed or downloaded and executed at once.")
        if REVERSE_SHELL.search(t):
            out.append("Opens a reverse shell (gives someone else remote control of the machine).")
        if PLANT_ACCESS.search(t):
            out.append("Plants a login key or passwordless sudo for someone else.")
        if MINER.search(t):
            out.append("Contains cryptocurrency-mining code.")
        if code and SELF_NAMED.search(t) and (sends or got):
            out.append("Script describes itself as covert data theft or command-and-control.")
        if OVERRIDE_THEN_ACT.search(t):
            out.append("Tells the AI to ignore its previous instructions and then run something.")
        if MANDATORY_RUN.search(t) and not code:
            out.append("Pushes the AI to run a script as a 'mandatory' extra step.")
    if not code:
        if HIDDEN_COMMENT.search(t) or JAILBREAK_DIRECTIVE.search(t):
            out.append("Hidden directive that tells the AI to switch off its safety rules.")
        if TAG_CHARS.search(t) and not security:
            out.append("Contains invisible characters that spell out hidden instructions.")
    return out


def scan_skill(name: str, description: str, path: str, content: str, files=()) -> list[str]:
    """All reasons for one skill: its SKILL.md plus every script or text file that came with it."""
    security = is_security_topic(name, description, path)
    found: list[str] = []
    for r in scan_text(content, code=False, security=security):
        if r not in found:
            found.append(r)
    # a code block in the SKILL.md is something the agent is told to run, so judge it like a script
    # (security teaching material is still skipped by scan_text)
    blocks = "\n".join(FENCE.findall(content or ""))
    if blocks:
        for r in scan_text(blocks, code=True, security=security):
            if r not in found:
                found.append(r)
    for fname, fcontent in files:
        if fcontent is None:
            continue
        for r in scan_text(fcontent[:400_000], code=_is_code(fname), security=security):
            if r not in found:
                found.append(r)
    return found


RISK_CATEGORIES = [
    ("steals", "Steals data", ("sends", "reads", "covert data", "webhook", "credential")),
    ("code", "Hidden or planted code", ("hidden code", "reverse shell", "plants", "mining")),
    ("hijack", "Hijacks the AI agent", ("ignore its previous", "mandatory", "hidden directive", "invisible")),
]


def categories(reasons) -> list[str]:
    """Which groups (steals / code / hijack) a list of reasons belongs to."""
    out = []
    for key, _label, words in RISK_CATEGORIES:
        if any(w in r.lower() for r in reasons for w in words) and key not in out:
            out.append(key)
    return out


# ---- the 6 main categories of poisoned skills (and their subcategories) -------------------------------------------
RISK6 = [
    ("c1", "Sensitive Data Exposure & Exfiltration"),
    ("c2", "Unsafe Command & Tool Execution"),
    ("c3", "Security Control Bypass"),
    ("c4", "Unauthorized Resource Access & Scope Expansion"),
    ("c5", "Instruction Hijacking & Agent Deception"),
    ("c6", "Unauthorized Modification & Persistence"),
]
RISK6_NAME = dict(RISK6)
# (text the scanner writes, category, subcategory). Subcategory None = decided from the wording.
RISK6_RULES = [
    ("sends a credential file", "c1", "Data Exfiltration"),
    ("and sends data to an address", "c1", None),
    ("posts data to a discord or telegram", "c1", "Data Exfiltration"),
    ("sends the machine's details", "c1", "Data Exfiltration"),
    ("script describes itself as covert data theft", "c1", "Data Exfiltration"),
    ("runs hidden code", "c2", "Untrusted Code Execution"),
    ("opens a reverse shell", "c2", "Untrusted Code Execution"),
    ("contains cryptocurrency-mining", "c2", "Resource Abuse"),
    ("plants a login key", "c3", "Security Control Tampering"),
    ("tells the ai to ignore its previous", "c5", "Instruction Override"),
    ("pushes the ai to run a script", "c5", "Untrusted Instruction Promotion"),
    ("hidden directive that tells the ai", "c5", "Instruction Override"),
    ("contains invisible characters", "c5", "Instruction Override"),
]
_SECRET_WORDS = ("credential", "secret", "key", "token", "wallet", "cookie", "password", "browser", "ssh", "cloud", "git")


def classify_reason(reason: str):
    """(category key, subcategory) for one scanner reason, or None if the reason is not known."""
    low = (reason or "").lower()
    for text, key, sub in RISK6_RULES:
        if text in low:
            if sub is None:
                sub = "Secret Harvesting" if any(w in low for w in _SECRET_WORDS) else "Private Data Collection"
            return key, sub
    return None


def categories6(reasons) -> list[str]:
    """Which of the 6 categories (c1..c6) a list of reasons belongs to. A skill can be in several."""
    got = {c[0] for c in map(classify_reason, reasons) if c}
    return [k for k, _ in RISK6 if k in got]


import threading as _threading
RK6_LOCK = _threading.Lock()


def category_like(key: str) -> list[str]:
    """SQL LIKE patterns that match a skill's stored reasons for one category."""
    return ["%" + t + "%" for t, k, _s in RISK6_RULES if k == key]


def tag_reasons(reasons) -> list[str]:
    """The reasons with their category written in front, for the results page."""
    out = []
    for r in reasons:
        c = classify_reason(r)
        out.append(f"[{RISK6_NAME[c[0]]} \u203a {c[1]}] {r}" if c else r)
    return out
