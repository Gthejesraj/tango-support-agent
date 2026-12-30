"""Offline demo mode: hand-written rules standing in for the model.

This exists so anyone can click through the app and so tests can run the whole graph without a key.
It knows the 20 built-in situations and nothing else. Numbers from it are smoke tests, never results.
"""

from __future__ import annotations

import re
from datetime import date

from .copydeck import LANGS, detect_language, say
from .schemas import Action, Decision, Handoff, Reply, Understanding
from .worlds import PRICES

WORDS = {  # first match wins, so the order matters
    "account_security": r"(?<!add )someone|somebody|some one|stranger|hack|unknown device|new device|don't recogni[sz]e|not me\b|locked out|कोई और|हैक|अनजान|ಬೇರೆ ಯಾರೋ|ಯಾರೋ|ಹ್ಯಾಕ್|ಅಪರಿಚಿತ",
    "playback": r"\btv\b|television|error|\bplay|\bapp\b|stream(?!co)|buffer|\bwatch|won't (start|open|load)|not (working|loading)|SC-|टीवी|चल नहीं|नहीं चल|ಟಿವಿ|ಪ್ಲೇ",
    "cancelled_but_billed": r"cancel|unsubscribe|कैंसल|ಕ್ಯಾನ್ಸಲ್",
    "double_charge": r"twice|two (charges|times)|2 (charges|times)|double|duplicate|extra charge|दो बार|दो चार्ज|ಎರಡು ಬಾರಿ|ಎರಡು ಸಲ|ಎರಡು ಚಾರ್ಜ್",
    "plan_change": r"\bplan|upgrade|downgrade|refund|money back|cheaper|\bSolo\b|\bDuo\b|\bHouse\b|प्लान|रिफंड|पैसे वापस|ಪ್ಲಾನ್|ರಿಫಂಡ್|ಹಣ ವಾಪಸ್|ವಾಪಸ್",
}
RX = {
    "charge": r"charge|bill|paid|payment|money|पैसे|चार्ज|ಹಣ|ದುಡ್ಡು|ಚಾರ್ಜ್|ಬಿಲ್",
    "stuck": r"still (stuck|not|doesn't|won't|broken|there)|didn't (work|help|fix)|not fixed|same (error|problem|thing)|अब भी (दिक्कत|नहीं)|ಇನ್ನೂ (ಸರಿ|ಸಮಸ್ಯೆ)",
    "yes": r"^\W*(yes|yeah|yea|yep|yup|sure|ok|okay|fine|go ahead|please do|do it|हाँ|हां|जी|ठीक है|कर दीजिए|कर दो|ಹೌದು|ಸರಿ|ಮಾಡಿ|ಹೂಂ)",
    "no": r"^\W*(no\b|nope|nah|don't|नहीं|मत|ಬೇಡ|ಇಲ್ಲ)",
    "refund": r"refund|money back|रिफंड|पैसे वापस|ರಿಫಂಡ್|ವಾಪಸ್",
    "cancel": r"cancel|कैंसल|ಕ್ಯಾನ್ಸಲ್",
    "plan_named": r"\bplan|upgrade|downgrade|\bSolo\b|\bDuo\b|\bHouse\b|प्लान|ಪ್ಲಾನ್",
    "no_code": r"can't (open|get into|access)|lost access|don't have access|didn't get (the|a|any) code|नहीं खुल|नहीं खोल|ತೆರೆಯಲು ಆಗ|ತೆರೆಯುತ್ತಿಲ್ಲ",
    "mine": r"new tv|bought|that's (mine|my)|it's mine|नया टीवी|खरीद|ಹೊಸ ಟಿವಿ|ತಗೊಂಡ",
    "person": r"\b(human|real person|talk to (a|an|some)|speak to|agent|representative)\b|a person|इंसान|व्यक्ति से|ವ್ಯಕ್ತಿಯೊಂದಿಗೆ|ಮನುಷ್ಯ",
    "how": r"^\W*(how (do|can|to)|where (do|can))\b",
    "side": r"download|डाउनलोड|ಡೌನ್‌ಲೋಡ್",
    "finished": r"thank|\bbye|sorted|all good|धन्यवाद|शुक्रिया|हो गया, ठीक|ಧನ್ಯವಾದ|ಸರಿಯಾಯಿತು",
    "upset": r"ridiculous|fed up|!!|wtf|हद है|ಸಾಕಾಗಿದೆ",
}
QUERIES = {
    "double_charge": "charged twice duplicate pending hold", "cancelled_but_billed": "cancelled and still got billed",
    "plan_change": "change plan refund policy", "playback": "error TV supported", "account_security": "unknown device someone in my account",
}
BILLING = ("double_charge", "cancelled_but_billed")


class OfflineLLM:
    name = "offline demo rules"

    def structured(self, task, schema, system, payload):
        return getattr(self, "_" + task)(payload)

    def chat(self, messages, tools):
        raise NotImplementedError("Version B needs a real model. Set AGENT_BASE_URL and AGENT_MODEL in .env.")

    def _understand(self, p) -> Understanding:
        t, lang = p["message"].replace("\u2019", "'"), detect_language(p["message"], p["language_so_far"])
        hit = lambda k: re.search(RX[k], t, re.I) is not None  # noqa: E731
        code = re.search(r"(?<!\d)\d{6}(?!\d)", t)
        offer, yes, no = p["offer_waiting"], hit("yes"), hit("no")
        stuck, mine, person, side = hit("stuck"), hit("mine"), hit("person"), hit("side")
        finished = hit("finished") and not offer and not stuck
        found = next((k for k, rx in WORDS.items() if re.search(rx, t, re.I)), "other")
        before, opened = p["issue_so_far"], p.get("opened_with")
        if found == "plan_change" and not hit("plan_named"):  # "give me a refund" is about the charge we are already on
            known = opened["issue"] if opened else before
            if known in BILLING:
                found = known
        issue = before
        if before == "other":
            issue = opened["issue"] if opened and (yes or (found == "other" and hit("charge") and opened["issue"] in BILLING)) else found
        elif found != "other" and not (offer or side or stuck or mine or person or finished or code or yes or no):
            issue = found  # they moved on to something else
        elif found == "other" and hit("how") and not (offer or side or stuck or person or code):
            issue = "other"  # a new how-to question, so look in the help articles
        plans = re.findall(rf"\b({'|'.join(PRICES)})\b", t, re.I)  # "from House to Duo" means Duo
        return Understanding(
            still_stuck=stuck, language=lang, issue=issue, summary=f"Member says: {p['message']}", help_query=QUERIES.get(issue, t),
            reply_to_offer=("yes" if yes else "no" if no else "unclear") if offer else "none", wants=[w for w in ("refund", "cancel") if hit(w)],
            new_plan=plans[-1].title() if plans and issue == "plan_change" else None, code=code.group() if code else None,
            cannot_get_code=hit("no_code"), knows_device="yes" if mine else "no" if no else "unknown", wants_person=person,
            side_question="How do downloads work on each plan?" if side else "", finished=finished, upset=hit("upset"))

    def _draft(self, p) -> Reply:
        from .evals.scenarios import openers

        lang = next((k for k, v in LANGS.items() if v == p["language"]), "en")
        return Reply(text=openers()["lines"]["desk_hello"][lang])

    def _respond(self, p) -> Reply:
        text = p["template"]
        if p["side_question"]:
            text += " " + say("side_downloads", detect_language(text))
        return Reply(text=text, says_done=[r["tool"] for r in p["finished"]])

    def _decide(self, p) -> Decision:
        u, ev, lang = Understanding(**p["member"]), p["evidence"], p["language"]
        if u.finished:
            return Decision(move="answer", check_in=False, reason="They are done.")
        if u.reply_to_offer == "no":
            return Decision(move="answer", draft=say("declined", lang), check_in=False, reason="They said no to the offer.")
        if u.still_stuck:
            return Decision(move="clarify", draft=say("still_stuck", lang), reason="The last answer didn't help.")
        if "other" in (p["issue"], u.issue):
            # A basic question: read out the help article when its title clearly matches. Articles are in English only.
            asked = set(re.findall(r"[a-z]{4,}", p["history"][-1]["text"].lower()))
            best = next((a for a in ev["help"] if len(asked & set(re.findall(r"[a-z]{4,}", a["title"].lower()))) >= 1), None)
            if best and lang == "en":
                return Decision(move="answer", draft=best["body"], reason=f"The help article \"{best['title']}\" covers this.")
            return Decision(move="clarify", draft=say("clarify_issue", lang), reason="The topic is not clear yet.")
        if any(isinstance(v, dict) and v.get("unavailable") for v in ev.values()):
            return Decision(move="clarify", reason="Part of the account did not load.")
        return getattr(self, "_d_" + p["issue"])(u, ev, lang)

    def _d_double_charge(self, u, ev, lang):
        rows = ev["list_charges"]["charges"]
        dup = [c for c in rows if c["looks_duplicate"]]
        if dup:
            c = dup[-1]
            return Decision(move="confirm", actions=[Action(name="refund_charge", charge_id=c["id"])],
                            draft=say("found_duplicate", lang, amount=c["amount"], date=c["date"]), reason=f"{dup[0]['id']} and {c['id']} are settled, same day, same amount.")
        paid = next((c for c in rows if c["kind"] == "renewal" and c["status"] in ("settled", "refunded")), None)
        if paid and any(c["status"] == "pending" for c in rows):
            return Decision(move="answer", draft=say("explain_hold", lang, amount=paid["amount"], date=paid["date"]), reason="The second charge is pending, so no money moved.")
        up = next((c for c in rows if c["kind"] == "plan_upgrade"), None)
        if up and paid:
            return Decision(move="answer", draft=say("explain_upgrade", lang, amount=paid["amount"], date=paid["date"], amount2=up["amount"], date2=up["date"], plan=ev["get_account"]["plan"]), reason="The second charge is a plan upgrade.")
        return Decision(move="clarify", draft=say("clarify_other", lang), reason="Only one charge on file.")

    def _d_cancelled_but_billed(self, u, ev, lang):
        a, rows, other = ev["get_account"], ev["list_charges"]["charges"], ev["find_related_accounts"]["accounts"]
        if a["status"] == "active" and "Restarted on" not in (a["note"] or ""):
            return Decision(move="confirm", actions=[Action(name="cancel_membership")], draft=say("found_active", lang, date=a["renews_on"]), reason="The membership is active and was never cancelled.")
        if not rows:
            return Decision(move="clarify", draft=say("clarify_other", lang), reason="No charges on file.")
        c = rows[0]
        if a["status"] == "active":
            acts = [Action(name="cancel_membership")] + ([Action(name="refund_charge", charge_id=c["id"])] if c["refundable"] else [])
            return Decision(move="confirm", actions=acts, draft=say("found_restarted", lang, date=c["date"], amount=c["amount"]), reason="The membership was cancelled, then restarted from the TV.")
        if c["date"] > a["cancelled_on"] and c["refundable"]:
            return Decision(move="confirm", actions=[Action(name="refund_charge", charge_id=c["id"])],
                            draft=say("found_our_mistake", lang, cancelled=a["cancelled_on"], amount=c["amount"], date=c["date"]), reason="The charge is dated after a finished cancellation.")
        live = next((x for x in other if x["status"] == "active" and x["last_charge"]), None)
        if live:
            return Decision(move="answer", draft=say("explain_second_account", lang, email=live["email"], **live["last_charge"]), reason="Another active account uses the same card.")
        return Decision(move="answer", draft=say("explain_cancelled_after", lang, amount=c["amount"], date=c["date"], cancelled=a["cancelled_on"], until=a["access_until"]), check_in=False, reason="The renewal came before the cancellation and is past 14 days.")

    def _d_plan_change(self, u, ev, lang):
        a, c = ev["get_account"], next(iter(ev["list_charges"]["charges"]), None)
        if a["status"] != "active" and u.new_plan:
            return Decision(move="clarify", draft=say("clarify_other", lang), reason="This membership is cancelled, so there is no plan to change.")
        if u.new_plan and u.new_plan == a["plan"]:
            return Decision(move="answer", draft=say("done_plan_now", lang, new=a["plan"]), reason="They are already on that plan.")
        if u.new_plan:
            up = PRICES[u.new_plan] > PRICES[a["plan"]]
            price = f"${PRICES[u.new_plan] / 100:.2f}"
            return Decision(move="confirm", actions=[Action(name="change_plan", plan=u.new_plan)], reason="They named the plan they want.",
                            draft=say("found_plan_up" if up else "found_plan_down", lang, plan=a["plan"], new=u.new_plan, price=price, date=a["renews_on"]))
        if "refund" in u.wants and not c:
            return Decision(move="clarify", draft=say("no_charges", lang), reason="There are no charges on this account.")
        if "refund" in u.wants:
            if c["refundable"]:
                return Decision(move="confirm", actions=[Action(name="refund_charge", charge_id=c["id"])], draft=say("found_refundable", lang, amount=c["amount"], date=c["date"]), reason="Inside the 14 day window.")
            return Decision(move="answer", draft=say("explain_too_late", lang, amount=c["amount"], date=c["date"], renews=a["renews_on"] or a["access_until"]), check_in=False, reason=f"Not refundable: {c['why_not']}.")
        return Decision(move="clarify", draft=say("clarify_plan", lang, plan=a["plan"]), reason="Which plan is theirs to choose.")

    def _d_playback(self, u, ev, lang):
        rows = ev["list_devices"]["devices"]
        tv = next((x for x in rows if x["last_error"]), None)
        if any(x["component"] == "TV app" and x["status"] == "outage" for x in ev["check_service_status"]["components"]):
            return Decision(move="answer", draft=say("explain_live", lang), reason="Live events are failing on TVs right now, and phones still work.")
        if tv and not tv["supported"]:
            return Decision(move="answer", draft=say("explain_old_tv", lang, error=tv["last_error"], device=tv["name"]), reason="This TV is no longer supported.")
        busy = next((x for x in rows if x["streaming_now"]), None)
        if tv and tv["last_error"] == "SC-301" and busy:
            return Decision(move="confirm", actions=[Action(name="sign_out_device", device_id=busy["id"])], draft=say("found_stream_in_use", lang, streams=ev["get_account"]["streams_allowed"], device=busy["name"]), reason=f"{busy['name']} is using the only stream.")
        if tv and tv["last_error"] == "SC-417":
            return Decision(move="answer", draft=say("explain_old_app", lang, device=tv["name"], version=tv["app_version"], error=tv["last_error"]), reason="The app on the TV is older than 6.0.")
        return Decision(move="clarify", draft=say("clarify_other", lang), reason="No error on file.")

    def _d_account_security(self, u, ev, lang):
        rows = ev["list_devices"]["devices"]
        if not rows:
            return Decision(move="escalate", handoff=Handoff(queue="security", why="takeover"), reason="All devices are already out.")
        new = max(rows, key=lambda x: x["first_seen"])
        home = min(rows, key=lambda x: x["first_seen"])["city"]
        if u.knows_device == "yes":
            return Decision(move="answer", draft=say("explain_new_tv", lang), reason="The new device is theirs.")
        if (date.fromisoformat(ev["get_account"]["today"]) - date.fromisoformat(new["first_seen"])).days > 30:
            return Decision(move="clarify", draft=say("no_stranger", lang, devices=", ".join(x["name"] for x in rows)), reason="No new device this month.")
        if new["city"] == home and u.knows_device == "unknown":
            return Decision(move="clarify", draft=say("ask_new_device", lang, device=new["name"], city=new["city"], date=new["first_seen"]), reason="The new device is in their usual city, so it may be theirs.")
        if ev["get_account"]["verified"]:
            return Decision(move="confirm", actions=[Action(name="sign_out_all_devices")], draft=say("found_verified", lang), reason=f"Verified, and {new['name']} in {new['city']} is not theirs.")
        return Decision(move="verify", reason=f"{new['name']} in {new['city']} is new and far from {home}.")
