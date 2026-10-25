"""Offline tests for the LLM reply path: guardrails, fallbacks, ignore. No network."""
import os, sys, json
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("NJ_STATE", "/tmp/nj-test-state")
import nice_jawn as nj

T = datetime(2026, 10, 25, 12, 18, tzinfo=nj.TZ)
NOW = {"slot": "now", "day": T.date(), "at": T, "score": 99, "word": "Gorgeous", "why": "", "today": 93,
       "inputs": {"feels_f": 63.4, "dew_f": 39.2, "wind_mph": 0, "gust_mph": 0}, "sun_counted": True,
       "breakdown": [{"factor": "temp", "label": "Temp", "points": 30, "max": 30, "lost": 0, "detail": "ok"}],
       "hours": [(T + timedelta(hours=k), 96 + k % 4, "forecast") for k in range(1, 7)], "rain_hours": 0, "daily": {}}
TM = {"slot": "evening", "day": T.date() + timedelta(days=1), "score": 91, "word": "Gorgeous", "why": "",
      "hours": [(T + timedelta(hours=24 + k), 90, "forecast") for k in range(8)], "rain_hours": 0,
      "breakdown": [{"factor": "temp", "label": "Temp", "points": 21, "max": 30, "lost": 9, "detail": "x, too cool 5 of 12 hours"}],
      "high": 70, "low": 43, "daily": {"temperature": 70.2, "templow": 43.1, "precipitation_probability": 0}}
F = nj.llm_facts(NOW, TM)

def test_check():
    assert nj.llm_check("Gorgeous right now, a 99. Best 1pm–8pm.", F) is None
    assert nj.llm_check("Tomorrow high 70, low 43, 91.", F) is None
    assert "numbers" in nj.llm_check("It's 72 out.", F)                # invented temperature
    assert "numbers" in nj.llm_check("Score is 13.", F)
    assert nj.llm_check("It's seventy degrees", F) == "spelled-out number"
    assert nj.llm_check("Nice on the patio", F) == "banned term"
    assert nj.llm_check("my station says hi", F) == "banned term"
    assert nj.llm_check("see https://x.com", F) == "banned term"
    assert nj.llm_check("hey @someone", F) == "banned term"
    assert nj.llm_check("x" * 300, F) == "too long"
    assert nj.llm_check("  ", F) == "empty"

def run_with(llm_out, text="@nice.bof.fish hi"):
    nj.gather_now = lambda: NOW
    nj.gather = lambda slot: TM
    nj.card = lambda d: b"PNG"
    nj.llm_call = lambda *a: llm_out() if callable(llm_out) else llm_out
    return nj.build_llm_reply(text)

def test_paths():
    assert run_with(("ignore", "")) is None
    r = run_with(("banter", "Appreciate it."))
    assert r[1] is None and r[3] == "llm:banter"                       # banter: text only, no card
    r = run_with(("tomorrow", "Tomorrow's a 91."))
    assert r[1] == b"PNG" and r[3] == "llm:tomorrow"
    for bad in [("banter", "It's 99 out, enjoy"), ("now", "It's 75 degrees"), ("now", "Great on the patio")]:
        try:
            run_with(bad); raise AssertionError(f"should reject {bad}")
        except ValueError:
            pass

def test_choose_reply_fallback():
    os.environ["NJ_LLM_KEY"] = "x"
    nj.build_reply = lambda t: ("TEMPLATE", b"PNG", "alt", "now")
    nj.parent_text_of = lambda bs, rec: None
    def boom(*a): raise TimeoutError("slow")
    nj.build_llm_reply = boom
    assert nj.choose_reply(None, {"text": "hi"}, "live")[0] == "TEMPLATE"       # LLM down -> template
    nj.build_llm_reply = lambda t, p=None: None
    assert nj.choose_reply(None, {"text": "hi"}, "live") is None                # ignore -> silent
    assert nj.choose_reply(None, {"text": "hi"}, "dry")[0] == "TEMPLATE"        # dry -> template posts
    assert nj.choose_reply(None, {"text": "hi"}, "off")[0] == "TEMPLATE"
    del os.environ["NJ_LLM_KEY"]
    nj.build_llm_reply = lambda t, p=None: ("LLM", None, None, "llm:banter")
    assert nj.choose_reply(None, {"text": "hi"}, "live")[0] == "TEMPLATE"       # no key -> template

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn(); print("ok", name)
