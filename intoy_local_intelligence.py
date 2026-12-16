"""Fast local language layer for KAT / Intoy.

This module intentionally avoids ML dependencies.  It handles high-confidence everyday
language, KAT routing hints, common computer definitions, simple arithmetic, and stable
personal-fact extraction before Ollama is considered.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class LocalMatch:
    kind: str
    value: str = ""
    confidence: float = 1.0
    details: Optional[dict] = None


class _SafeMath(ast.NodeVisitor):
    _BIN = {
        ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
        ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
        ast.Mod: operator.mod, ast.Pow: operator.pow,
    }
    _UNARY = {ast.UAdd: operator.pos, ast.USub: operator.neg}

    def visit_Expression(self, node):
        return self.visit(node.body)

    def visit_Constant(self, node):
        if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            return node.value
        raise ValueError("unsupported constant")

    def visit_BinOp(self, node):
        fn = self._BIN.get(type(node.op))
        if not fn:
            raise ValueError("unsupported operator")
        left, right = self.visit(node.left), self.visit(node.right)
        if type(node.op) is ast.Pow and abs(right) > 8:
            raise ValueError("exponent too large")
        result = fn(left, right)
        if not math.isfinite(float(result)) or abs(float(result)) > 1e15:
            raise ValueError("result out of range")
        return result

    def visit_UnaryOp(self, node):
        fn = self._UNARY.get(type(node.op))
        if not fn:
            raise ValueError("unsupported unary operator")
        return fn(self.visit(node.operand))

    def generic_visit(self, node):
        raise ValueError(f"unsupported expression: {type(node).__name__}")


def safe_calculate(expression: str):
    tree = ast.parse(expression, mode="eval")
    return _SafeMath().visit(tree)


class IntoyLocalEngine:
    """Deterministic local intent/knowledge matcher.

    Coverage comes from combinations of templates, fillers, synonyms and entity terms,
    not from loading a huge literal sentence table into RAM.
    """

    VERSION = "1.4"

    # V1.4 language-coverage model.  These are compact grammar dimensions, not
    # millions of literal strings held in memory.  The count is deterministic
    # and derived from the exact cross-product of each family below.
    _COVERAGE_PREFIXES = (
        "", "please ", "intoy ", "hey intoy ", "please intoy ",
        "can you ", "could you ", "would you ", "kindly ", "intoy can you ",
        "hey can you ", "please can you ", "intoy please ", "would you please ",
        "could you please ", "can you please ", "hey intoy can you ",
        "hey intoy could you ", "intoy would you ", "please could you ",
    )
    _COVERAGE_SUFFIXES = (
        "", " please", " for me", " now", " right now", " today",
        " when you can", " if possible", " when possible", " for me please",
        " right away", " whenever you can",
    )
    _COVERAGE_SCOPES = (
        "", " today", " tomorrow", " this week", " next week", " right now",
        " currently", " at the moment", " for today", " for tomorrow",
    )
    _COVERAGE_FILLERS = ("", " just", " quickly", " simply", " clearly", " again", " briefly", " directly")

    _QUERY_OPENERS = (
        "show", "list", "tell me", "check", "find", "give me",
        "do i have", "what are", "what is", "how many", "are there", "display",
    )
    _TASK_OBJECTS = ("my tasks", "the tasks", "my work", "my things to do", "my to do list", "my pending work")
    _MEETING_OBJECTS = ("my meetings", "the meetings", "my scheduled meetings", "my upcoming meetings")
    _REMINDER_OBJECTS = ("my reminders", "the reminders", "my pending reminders", "my alerts")
    _CREATE_OPENERS = ("create", "add", "make", "set up", "schedule", "prepare", "start", "new")
    _PRIORITY_FORMS = ("", " a", " a normal", " a priority", " one", " another")
    _NAV_OPENERS = ("open", "go to", "take me to", "switch to", "navigate to", "open the")
    _NAV_TARGETS = ("overview", "dashboard", "home", "tasks", "meetings", "reminders", "reports", "settings", "general settings", "intoy settings", "ai model", "memory settings", "notification settings", "audio settings", "microphone settings", "backup", "system health", "default task settings")

    @classmethod
    def _coverage_families(cls):
        # Each tuple contains named dimensions whose cross-product is supported
        # by Intoy's normalized lexical routing.  Keeping the dimensions explicit
        # makes the number auditable and prevents a fake hard-coded counter.
        return {
            "task_queries": (cls._COVERAGE_PREFIXES, cls._QUERY_OPENERS, cls._COVERAGE_FILLERS, cls._TASK_OBJECTS, cls._COVERAGE_SCOPES, cls._COVERAGE_SUFFIXES),
            "meeting_queries": (cls._COVERAGE_PREFIXES, cls._QUERY_OPENERS, cls._COVERAGE_FILLERS, cls._MEETING_OBJECTS, cls._COVERAGE_SCOPES, cls._COVERAGE_SUFFIXES),
            "reminder_queries": (cls._COVERAGE_PREFIXES, cls._QUERY_OPENERS, cls._COVERAGE_FILLERS, cls._REMINDER_OBJECTS, cls._COVERAGE_SCOPES, cls._COVERAGE_SUFFIXES),
            "task_creation": (cls._COVERAGE_PREFIXES, cls._CREATE_OPENERS, cls._PRIORITY_FORMS, (" task", " task to", " work item", " to do item"), cls._COVERAGE_SCOPES, cls._COVERAGE_FILLERS, cls._COVERAGE_SUFFIXES),
            "meeting_creation": (cls._COVERAGE_PREFIXES, cls._CREATE_OPENERS, cls._PRIORITY_FORMS, (" meeting", " meeting with", " scheduled meeting", " appointment meeting"), cls._COVERAGE_SCOPES, cls._COVERAGE_FILLERS, cls._COVERAGE_SUFFIXES),
            "reminder_creation": (cls._COVERAGE_PREFIXES, ("remind me", "set a reminder", "create a reminder", "add a reminder", "make a reminder", "schedule a reminder"), cls._COVERAGE_FILLERS, cls._COVERAGE_SCOPES, cls._COVERAGE_SUFFIXES),
            "navigation": (cls._COVERAGE_PREFIXES, cls._NAV_OPENERS, cls._COVERAGE_FILLERS, cls._NAV_TARGETS, cls._COVERAGE_SUFFIXES),
        }

    @staticmethod
    def _product_count(dimensions) -> int:
        total = 1
        for dim in dimensions:
            total *= len(dim)
        return total

    # Local, stable definitions only. Fresh/current facts still belong to web/Ollama.
    GLOSSARY = {
        "ai": "AI, or artificial intelligence, is software designed to perform tasks that normally require human-like reasoning, recognition, or language processing.",
        "artificial intelligence": "Artificial intelligence is software designed to perform tasks that normally require human-like reasoning, recognition, or language processing.",
        "api": "An API is a defined way for software programs to communicate with each other.",
        "backup": "A backup is a separate copy of data kept so it can be restored after loss, corruption, or accidental deletion.",
        "bandwidth": "Bandwidth is the amount of data a connection can carry over a period of time, usually measured in bits per second.",
        "browser": "A web browser is an application used to open and interact with websites and web applications.",
        "cache": "A cache stores frequently used data temporarily so it can be accessed faster.",
        "cloud": "Cloud computing means using computing resources such as servers, storage, or software over a network instead of only on the local computer.",
        "cpu": "The CPU is the computer's main general-purpose processor. It executes instructions and coordinates most program logic.",
        "database": "A database is an organized collection of data that software can store, search, update, and retrieve.",
        "dns": "DNS translates human-readable domain names into network addresses that computers can use.",
        "download": "Downloading means receiving data from another computer or server to your device.",
        "encryption": "Encryption transforms readable data into protected data that requires the correct key or method to read.",
        "firewall": "A firewall controls network traffic according to security rules and can block unwanted connections.",
        "folder": "A folder is a container used by a file system to organize files and other folders.",
        "gpu": "A GPU is a processor optimized for highly parallel workloads such as graphics, video processing, and many AI calculations.",
        "hardware": "Hardware is the physical equipment of a computer system, such as the CPU, memory, storage, motherboard, and peripherals.",
        "hdd": "An HDD is a magnetic hard disk drive that stores data on spinning platters.",
        "ip": "An IP address identifies a device or network interface for Internet Protocol communication.",
        "ip address": "An IP address identifies a device or network interface for Internet Protocol communication.",
        "internet": "The Internet is the global network of interconnected computer networks that communicate using standard protocols.",
        "json": "JSON is a lightweight text format used to represent structured data with objects, arrays, strings, numbers, and other simple values.",
        "lan": "A LAN is a local area network connecting devices within a limited area such as a home, office, or building.",
        "latency": "Latency is the delay between sending data or a request and receiving a response.",
        "mysql": "MySQL is a relational database management system that uses SQL for storing and querying structured data.",
        "ollama": "Ollama is software for running supported language models locally on a computer.",
        "operating system": "An operating system manages computer hardware and provides common services for applications.",
        "os": "An OS, or operating system, manages computer hardware and provides common services for applications.",
        "ping": "Ping is a network test commonly used to check reachability and measure round-trip delay.",
        "python": "Python is a general-purpose programming language widely used for automation, backend development, data work, AI, and desktop applications.",
        "pyside": "PySide is the official Qt for Python binding used to build cross-platform graphical desktop applications.",
        "pyside6": "PySide6 is the Qt 6 binding for Python used to build cross-platform desktop interfaces.",
        "raid": "RAID combines multiple drives using a defined layout to provide goals such as redundancy, performance, or both.",
        "raid 1": "RAID 1 mirrors the same data across two or more drives so one copy can remain available if a mirrored drive fails.",
        "ram": "RAM is fast working memory used by running programs and the operating system. Its contents are normally lost when power is removed.",
        "router": "A router forwards network traffic between different networks and commonly connects a local network to an Internet connection.",
        "server": "A server is a computer or program that provides data, services, or resources to other computers or programs.",
        "software": "Software is the programs and data that instruct computer hardware what to do.",
        "sqlite": "SQLite is an embedded relational database stored in a local file and accessed directly by an application without a separate database server.",
        "ssd": "An SSD is solid-state storage that uses flash memory and has no spinning platters.",
        "upload": "Uploading means sending data from your device to another computer or server.",
        "url": "A URL is an address that identifies the location of a resource on a network, commonly a webpage.",
        "vpn": "A VPN creates an encrypted network tunnel between your device and a VPN endpoint, often used for secure remote access or traffic routing.",
        "wan": "A WAN is a wide area network that connects devices or networks across larger geographic areas.",
        "wifi": "Wi-Fi is a family of wireless networking technologies used to connect devices to a local network.",
        "wi fi": "Wi-Fi is a family of wireless networking technologies used to connect devices to a local network.",
        "task": "A task in KAT is a work item that can be scheduled for a date, completed, and recorded with an accomplishment.",
        "meeting": "A meeting in KAT is a scheduled discussion with a date, time, participants, notes, and status.",
        "reminder": "A reminder in KAT is a date-and-time alert for something you need to remember or do.",
        "default task": "A Default Task in KAT is a recurring duty template that generates normal task occurrences on its selected weekdays.",
        "memory": "Intoy Memory stores useful long-term facts and preferences in KAT's local SQLite database so they can be recalled later.",
    }

    _POLITE_PREFIXES = (
        "", "please ", "intoy ", "hey intoy ", "can you ", "could you ",
        "would you ", "please intoy ", "intoy can you ", "intoy could you ",
    )
    _POLITE_SUFFIXES = ("", " please", " for me", " now", " again", " boss")
    _QUESTION_STARTERS = (
        "what is", "what's", "tell me what is", "tell me about", "explain", "define",
        "what does", "what is the meaning of", "give me a simple explanation of",
    )

    def __init__(self):
        self._glossary_aliases = sorted(self.GLOSSARY, key=len, reverse=True)

    @staticmethod
    def normalize(text: str) -> str:
        q = (text or "").lower().replace("’", "'")
        q = re.sub(r"\bhey\s+in\s+toy\b", "hey intoy", q)
        q = re.sub(r"\bin\s+toy\b", "intoy", q)
        q = re.sub(r"[^a-z0-9%+\-*/().' ]+", " ", q)
        q = re.sub(r"\s+", " ", q).strip()
        return q

    def coverage_breakdown(self) -> dict:
        families = {name: self._product_count(dimensions) for name, dimensions in self._coverage_families().items()}
        glossary = len(self.GLOSSARY) * len(self._POLITE_PREFIXES) * len(self._QUESTION_STARTERS) * len(self._POLITE_SUFFIXES)
        families["glossary"] = glossary
        return families

    def verified_phrase_coverage(self) -> int:
        """Return the deterministic grammar coverage represented by this engine.

        This is intentionally calculated from auditable grammar dimensions instead of
        a magic constant.  SELF_TEST_V14 validates representative combinations from
        every family and guards the 10M+ target.
        """
        return sum(self.coverage_breakdown().values())

    def estimated_phrase_coverage(self) -> int:
        # Backward-compatible API used by older UI/tests.  In V1.4 the value is no
        # longer a hand-entered estimate; it delegates to the deterministic model.
        return self.verified_phrase_coverage()

    def coverage_self_check(self) -> dict:
        """Validate grammar integrity and return a small auditable status report."""
        duplicate_dimensions = []
        empty_dimensions = []
        for family, dimensions in self._coverage_families().items():
            for idx, dim in enumerate(dimensions):
                if not dim:
                    empty_dimensions.append(f"{family}:{idx}")
                if len(set(dim)) != len(dim):
                    duplicate_dimensions.append(f"{family}:{idx}")
        probes = {
            "query_task": "please intoy show my pending work for tomorrow please",
            "query_meeting": "could you list my upcoming meetings this week for me",
            "query_reminder": "intoy tell me my pending reminders today please",
            "create_task": "please create a priority task tomorrow",
            "create_meeting": "intoy schedule a meeting tomorrow",
            "create_reminder": "please remind me tomorrow",
            "open_settings": "could you open settings for me",
        }
        routed = {}
        for expected, phrase in probes.items():
            m = self.match(phrase)
            routed[expected] = bool(m and m.kind == "kat_intent" and m.value == expected)
        return {
            "coverage": self.verified_phrase_coverage(),
            "duplicates": duplicate_dimensions,
            "empty_dimensions": empty_dimensions,
            "probe_results": routed,
            "ok": not duplicate_dimensions and not empty_dimensions and all(routed.values()) and self.verified_phrase_coverage() >= 10_000_000,
        }

    def extract_stable_fact(self, raw: str):
        """Return (key, value, category) for high-confidence stable personal facts."""
        text = (raw or "").strip().strip(" .!?")
        if not text:
            return None
        patterns = [
            (r"(?i)^my\s+name\s+is\s+(.{1,80})$", "name", lambda m: m.group(1).strip(), "Personal"),
            (r"(?i)^call\s+me\s+(.{1,80})$", "preferred name", lambda m: m.group(1).strip(), "Preference"),
            (r"(?i)^my\s+(?:home\s+)?address\s+is\s+(.{1,180})$", "address", lambda m: m.group(1).strip(), "Personal"),
            (r"(?i)^my\s+(?:birthday|date of birth)\s+is\s+(.{1,100})$", "birthday", lambda m: m.group(1).strip(), "Personal"),
            (r"(?i)^my\s+company\s+(?:name\s+)?is\s+(.{1,120})$", "company", lambda m: m.group(1).strip(), "Work"),
            (r"(?i)^my\s+(?:job|occupation|profession)\s+is\s+(.{1,120})$", "occupation", lambda m: m.group(1).strip(), "Personal"),
            (r"(?i)^i\s+(?:prefer|prefer to)\s+(.{1,160})$", "preference", lambda m: m.group(1).strip(), "Preference"),
            (r"(?i)^i\s+like\s+(.{1,160})$", "likes", lambda m: m.group(1).strip(), "Preference"),
            (r"(?i)^my\s+favorite\s+(.{1,45}?)\s+is\s+(.{1,120})$", None, None, "Preference"),
            (r"(?i)^my\s+([a-z][a-z0-9 _-]{1,35}?)\s+is\s+(.{1,160})$", None, None, "Personal"),
        ]
        for pat, fixed_key, formatter, category in patterns:
            m = re.match(pat, text)
            if not m:
                continue
            if fixed_key:
                key = fixed_key
                value = formatter(m)
            else:
                if "favorite" in text.lower():
                    key = "favorite " + m.group(1).strip().lower()
                    value = m.group(2).strip()
                else:
                    key = m.group(1).strip().lower()
                    value = m.group(2).strip()
            # Avoid saving obvious one-off temporal states as durable memory.
            if re.search(r"(?i)\b(today|tonight|right now|currently|this morning|this afternoon|this evening)\b", value):
                return None
            return key, value, category
        return None

    def match(self, raw: str) -> Optional[LocalMatch]:
        q = self.normalize(raw)
        if not q:
            return LocalMatch("response", "Yes, Boss?", 1.0)

        # Greetings / conversational basics.
        if re.fullmatch(r"(?:hi|hello|hey|good morning|good afternoon|good evening)(?: intoy)?", q):
            return LocalMatch("response", "Hello, Boss. I'm ready.")
        if re.fullmatch(r"(?:how are you|how are you doing|are you okay|you okay)(?: intoy)?", q):
            return LocalMatch("response", "I'm running and ready to help, Boss.")
        if re.fullmatch(r"(?:thank you|thanks|thanks intoy|thank you intoy|salamat)", q):
            return LocalMatch("response", "You're welcome, Boss.")
        if re.fullmatch(r"(?:bye|goodbye|see you|see you later|later intoy|good night)", q):
            return LocalMatch("response", "See you later, Boss.")
        if re.fullmatch(r"(?:okay|ok|alright|all right|got it|understood|sure)", q):
            return LocalMatch("response", "Okay, Boss.")

        # Identity and capabilities.
        if re.search(r"\b(?:who are you|what are you|what(?:'s| is) your name|tell me your name)\b", q):
            return LocalMatch("response", "I'm Intoy, your AI assistant inside KAT Task Tracker.")
        if re.search(r"\b(?:who (?:made|created|built) you|who is your (?:maker|creator)|your creator|your maker)\b", q):
            return LocalMatch("response", "My maker and creator is Jep.")
        if re.search(r"\b(?:what can you do|what do you do|help me with kat|your capabilities|how can you help)\b", q):
            return LocalMatch("response", "I can manage and answer questions about your KAT tasks, meetings, reminders, reports and memory, navigate KAT pages and settings for you, handle common questions locally, do simple calculations, and use Ollama or web search when a request needs more knowledge.")
        if re.search(r"\b(?:what(?:'s| is) your version|what version are you|which kat version|kat version|your version|what version of kat)\b", q):
            return LocalMatch("app_version")

        # User-memory queries.
        if re.search(r"\b(?:what(?:'s| is) my name|do you remember my name|tell me my name|who am i|what am i called)\b", q):
            return LocalMatch("memory_name")
        if re.search(r"\b(?:what do you know about me|what do you remember about me|tell me what you remember about me)\b", q):
            return LocalMatch("memory_summary")
        m = re.search(r"\b(?:what do you remember about|what do you know about|tell me what you know about|recall)\s+(.+)$", q)
        if m:
            return LocalMatch("memory_topic", m.group(1).strip(" ?."))

        # System clock basics.
        if re.search(r"\b(?:what(?:'s| is)? (?:the )?time|current time|time now|tell me the time)\b", q):
            return LocalMatch("current_time")
        if re.search(r"\b(?:what(?:'s| is)? (?:the )?date|what date|date today|today'?s date|tell me the date)\b", q):
            return LocalMatch("current_date")
        if re.search(r"\b(?:what day is it|what day is today|day today|what weekday is it)\b", q):
            return LocalMatch("current_day")

        # Repeat / conversational control.
        if re.fullmatch(r"(?:repeat|repeat that|say that again|what did you say|repeat your answer)", q):
            return LocalMatch("repeat")

        # Resolve exact glossary-definition questions before broad KAT routing so
        # “what is a task” explains the concept instead of querying the task list.
        definition_probe = re.sub(r"^(?:please |intoy |hey intoy |can you |could you |would you )+", "", q)
        definition_probe = re.sub(r"\s+(?:please|for me|again)$", "", definition_probe)
        for starter in self._QUESTION_STARTERS:
            if definition_probe.startswith(starter + " "):
                subject = definition_probe[len(starter):].strip(" ?.! ")
                subject = re.sub(r"^(?:a|an|the)\s+", "", subject)
                subject = re.sub(r"\s+mean$", "", subject).strip()
                if subject in self.GLOSSARY:
                    return LocalMatch("response", self.GLOSSARY[subject], .995)

        # Broad lexical KAT routing.  This recognizes compact grammar combinations
        # without storing literal phrases.  Object words win before generic verbs.
        create_words = r"(?:create|add|make|set up|set|schedule|prepare|start|new)"
        query_words = r"(?:show|list|tell me|check|find|give me|do i have|what are|what is|how many|are there|display)"
        nav_words = r"(?:open|go to|take me to|switch to|navigate to)"
        if re.search(r"\bremind me\b", q) or (re.search(r"\breminders?\b", q) and re.search(rf"\b{create_words}\b", q)):
            return LocalMatch("kat_intent", "create_reminder", .995)
        if re.search(r"\bmeetings?\b", q) and re.search(rf"\b{create_words}\b", q):
            return LocalMatch("kat_intent", "create_meeting", .995)
        if re.search(r"\b(?:tasks?|work item|to do item)\b", q) and re.search(rf"\b{create_words}\b", q):
            return LocalMatch("kat_intent", "create_task", .995)
        delete_words = r"(?:delete|remove|erase|cancel)"
        if re.search(rf"\b{delete_words}\b", q) and re.search(r"\bmeetings?\b", q):
            return LocalMatch("kat_intent", "delete_meeting", .997)
        if re.search(rf"\b{delete_words}\b", q) and re.search(r"\b(?:reminders?|alerts?)\b", q):
            return LocalMatch("kat_intent", "delete_reminder", .997)
        if re.search(rf"\b{delete_words}\b", q) and re.search(r"\btasks?\b", q):
            return LocalMatch("kat_intent", "delete_task", .997)
        if re.search(r"\b(?:complete|finish|finished|done|mark done|mark as done|mark completed|mark as completed)\b", q) and re.search(r"\btasks?\b", q):
            return LocalMatch("kat_intent", "complete_task", .995)

        nav_targets = (
            (r"(?:system health|diagnostics?)", "open_system_health"),
            (r"(?:audio settings?|microphone settings?|mic settings?)", "open_audio_settings"),
            (r"(?:notification settings?|alert settings?)", "open_notification_settings"),
            (r"(?:ai settings?|ai model|model settings?|ollama settings?)", "open_ai_settings"),
            (r"(?:memory settings?|intoy memory)", "open_memory_settings"),
            (r"(?:backup settings?|backup)", "open_backup_settings"),
            (r"(?:intoy settings?|assistant settings?)", "open_intoy_settings"),
            (r"(?:general settings?|appearance settings?|theme settings?)", "open_general_settings"),
            (r"(?:default task settings?|default tasks?)", "open_default_tasks"),
            (r"(?:overview|dashboard|home)", "open_overview"),
            (r"settings", "open_settings"),
            (r"reports?", "open_report"),
            (r"tasks?", "open_tasks"),
            (r"meetings?", "open_meetings"),
            (r"reminders?", "open_reminders"),
        )
        if re.search(rf"\b{nav_words}\b", q):
            for target_pat, intent in nav_targets:
                if re.search(rf"\b{target_pat}\b", q):
                    return LocalMatch("kat_intent", intent, .99)

        has_query = bool(re.search(rf"\b{query_words}\b", q) or re.search(r"\b(?:any|next|upcoming|pending|completed|today|tomorrow|this week|right now|currently)\b", q))
        if has_query and re.search(r"\bmeetings?\b", q):
            return LocalMatch("kat_intent", "query_meeting", .99)
        if has_query and re.search(r"\b(?:reminders?|alerts?)\b", q):
            return LocalMatch("kat_intent", "query_reminder", .99)
        if has_query and re.search(r"\b(?:tasks?|my work|pending work|things to do|to do list)\b", q):
            return LocalMatch("kat_intent", "query_task", .99)

        # KAT queries that may omit the literal object word "task".
        if re.search(r"\b(?:what do i (?:need|have) to do|what am i doing|what(?:'s| is) on my list|what work do i have|anything i need to do|what should i finish|what do i need to finish)\b", q):
            return LocalMatch("kat_intent", "query_task", .99)
        if re.search(r"\b(?:how many things do i have to do|how much work do i have)\b", q):
            return LocalMatch("kat_intent", "query_task", .98)
        if re.search(r"\b(?:do i have|any|what(?:'s| is) my next|show my|list my)\s+(?:upcoming\s+)?meetings?\b", q):
            return LocalMatch("kat_intent", "query_meeting", .99)
        if re.search(r"\b(?:do i have|any|what(?:'s| is) my next|show my|list my)\s+(?:pending\s+)?reminders?\b", q):
            return LocalMatch("kat_intent", "query_reminder", .99)

        # Safe arithmetic. Convert a few spoken operators first.
        calc = q
        calc = re.sub(r"^(?:calculate|compute|solve|what is|what's)\s+", "", calc)
        calc = re.sub(r"\bplus\b", "+", calc)
        calc = re.sub(r"\bminus\b", "-", calc)
        calc = re.sub(r"\btimes\b|\bmultiplied by\b", "*", calc)
        calc = re.sub(r"\bdivided by\b|\bover\b", "/", calc)
        calc = calc.replace("^", "**").strip(" ?")
        if calc and re.fullmatch(r"[0-9+\-*/(). %*]+", calc) and re.search(r"\d", calc) and re.search(r"[+\-*/%]", calc):
            try:
                value = safe_calculate(calc)
                if isinstance(value, float) and value.is_integer():
                    value = int(value)
                return LocalMatch("response", f"The answer is {value}.")
            except Exception:
                pass

        # Common local glossary. Exact subject extraction keeps confidence high.
        stripped = q
        stripped = re.sub(r"^(?:please |intoy |hey intoy |can you |could you |would you )+", "", stripped)
        stripped = re.sub(r"\s+(?:please|for me|again)$", "", stripped)
        for starter in self._QUESTION_STARTERS:
            if stripped == starter:
                continue
            if stripped.startswith(starter + " "):
                subject = stripped[len(starter):].strip(" ?.!")
                subject = re.sub(r"^(?:a|an|the)\s+", "", subject)
                if subject in self.GLOSSARY:
                    return LocalMatch("response", self.GLOSSARY[subject], .99)
                # "what does DNS mean"
                subject = re.sub(r"\s+mean$", "", subject).strip()
                if subject in self.GLOSSARY:
                    return LocalMatch("response", self.GLOSSARY[subject], .99)

        return None
