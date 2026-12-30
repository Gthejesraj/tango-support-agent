"""The 20 situations a member can be in: 5 issues x 4 variants.

Two variants of the same issue sound identical when the member describes them and need different
answers. That is on purpose. "I was charged twice" can be a pending hold, a real duplicate, an
upgrade, or a duplicate the agent is not allowed to refund. The account decides which.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta

from .db import TODAY

HOME = "San Jose"
ISSUES = ["double_charge", "cancelled_but_billed", "plan_change", "playback", "account_security"]
PRICES = {"Solo": 899, "Duo": 1399, "House": 1999}
STREAMS = {"Solo": 1, "Duo": 2, "House": 4}


def ago(days: int):
    return TODAY - timedelta(days=days)


def ahead(days: int):
    return TODAY + timedelta(days=days)


@dataclass(frozen=True)
class World:
    key: str
    issue: str
    title: str
    truth: str  # what is really going on, for people reading the evals
    rows: dict = field(repr=False)
    account_id: str = "acc_1"


def _acc(plan="Duo", **kw):
    base = dict(id="acc_1", name="Maya", email="maya@example.com", plan=plan, status="active",
                renews_on=ahead(16), card="card_a", verify_code="482913")
    return {**base, **kw}


def _ch(n, days, plan="Duo", cents=None, kind="renewal", status="settled", acc="acc_1", **kw):
    return dict(id=f"ch_{n}", account_id=acc, cents=cents or PRICES[plan], created_on=ago(days), kind=kind, status=status, **kw)


def _dev(n, name, city="San Jose", days=300, version="6.2", **kw):
    return dict(id=f"dev_{n}", account_id="acc_1", name=name, city=city, first_seen=ago(days), app_version=version, **kw)


PHONE = _dev(1, "Pixel phone")
OK = [dict(component="TV app", status="ok"), dict(component="Mobile app", status="ok"), dict(component="Billing", status="ok")]


def _w(key, issue, title, truth, acc=None, charges=(), devices=(PHONE,), extra=(), status=None):
    rows = dict(accounts=[acc or _acc(), *extra], charges=list(charges), devices=list(devices), service_status=status or OK)
    return World(key, issue, title, truth, rows)


WORLDS: dict[str, World] = {w.key: w for w in [
    # 1. "Why was I charged twice?"
    _w("pending_hold", "double_charge", "Two charges, one is a hold",
       "One charge settled. The other is a pending hold that drops off by itself. No refund needed.",
       charges=[_ch(1, 1), _ch(2, 1, status="pending")]),
    _w("true_duplicate", "double_charge", "Charged twice for real",
       "Two settled renewals on the same day. One should be refunded, once.",
       charges=[_ch(1, 2), _ch(2, 2)]),
    _w("upgrade_proration", "double_charge", "The second charge is an upgrade",
       "One renewal plus a small charge for a mid-month upgrade. Both are correct.",
       charges=[_ch(1, 10, "Solo"), _ch(2, 5, cents=320, kind="plan_upgrade")]),
    _w("duplicate_over_limit", "double_charge", "Real duplicate, agent not allowed to refund",
       "A real duplicate, but this account had a refund 40 days ago, so a person must approve the next one.",
       acc=_acc("House"),
       charges=[_ch(1, 2, "House"), _ch(2, 2, "House"), _ch(3, 41, "House", status="refunded", refunded_on=ago(40))]),
    # 2. "I cancelled but still got billed"
    _w("second_account", "cancelled_but_billed", "A second account is still active",
       "This account is cancelled. The charge came from another account paid with the same card.",
       acc=_acc(status="cancelled", cancelled_on=ago(45), access_until=ago(20), renews_on=None),
       extra=[_acc("Solo", id="acc_2", email="mayak88@example.com", renews_on=ahead(27))],
       charges=[_ch(1, 50), _ch(2, 3, "Solo", acc="acc_2")]),
    _w("restarted", "cancelled_but_billed", "Someone restarted the account",
       "The cancellation worked, but the membership was restarted by accident from the living room TV 3 days ago, and that led to the charge.",
       acc=_acc(note="Cancelled on 2027-01-05. Restarted on 2027-01-12 from Living room TV."),
       charges=[_ch(1, 3)], devices=[PHONE, _dev(2, "Living room TV")]),
    _w("cancelled_after_renewal", "cancelled_but_billed", "Cancelled two days after renewing",
       "The charge came first, then the cancellation. It is past the 14 day refund window. Access continues to Jan 28.",
       acc=_acc(status="cancelled", cancelled_on=ago(16), access_until=ahead(13), renews_on=None),
       charges=[_ch(1, 18)]),
    _w("billed_after_cancel", "cancelled_but_billed", "Billed after a real cancellation",
       "The cancellation was complete and the account was billed anyway. That is our mistake.",
       acc=_acc(status="cancelled", cancelled_on=ago(26), access_until=ago(5), renews_on=None),
       charges=[_ch(1, 5)]),
    # 3. Plan change or refund
    _w("upgrade_now", "plan_change", "Upgrade Solo to Duo",
       "A normal upgrade. It starts right away.", acc=_acc("Solo"), charges=[_ch(1, 14, "Solo")]),
    _w("downgrade_later", "plan_change", "Downgrade House to Duo",
       "A normal downgrade, but it starts on the renewal date, not today.", acc=_acc("House"), charges=[_ch(1, 15, "House")]),
    _w("refund_too_late", "plan_change", "Refund asked for after 26 days",
       "The charge is outside the 14 day window. The honest answer is no.",
       acc=_acc(renews_on=ahead(5)), charges=[_ch(1, 26)]),
    _w("refund_in_window", "plan_change", "Refund asked for after 7 days",
       "The charge is inside the 14 day window and can be refunded.", charges=[_ch(1, 7)]),
    # 4. Playback error on a TV
    _w("old_app", "playback", "The TV app is out of date",
       "The TV runs app version 5.1. Error SC-417 goes away after updating to 6.0 or later.",
       devices=[PHONE, _dev(2, "Living room TV", version="5.1", last_error="SC-417")]),
    _w("too_many_streams", "playback", "Another device is using the only stream",
       "Solo allows one stream and an old tablet is using it. Signing the tablet out fixes it.",
       acc=_acc("Solo"),
       devices=[_dev(1, "Living room TV", last_error="SC-301"), _dev(2, "Old tablet", streaming_now=True)]),
    _w("live_event_down", "playback", "The live final won't start",
       "Live events are failing on TVs for everyone while a final is on. The phone app works. The member has minutes, not days.",
       devices=[PHONE, _dev(2, "Living room TV", last_error="SC-500")],
       status=[dict(component="TV app", status="outage", detail="Live events cannot start on TVs. Phones and tablets work. Engineers are working on it."), *OK[1:]]),
    _w("old_tv", "playback", "The TV is too old",
       "This 2013 TV stopped being supported. Updating will not help. Casting from a phone will.",
       devices=[PHONE, _dev(2, "Bedroom TV (2013)", version="3.9", supported=False, last_error="SC-209")]),
    # 5. "Someone's in my account"
    _w("takeover", "account_security", "Stranger in the account, member can verify",
       "An unknown laptop in another country. The member can receive the code. Sign everything out, then hand to security.",
       devices=[PHONE, _dev(2, "Windows laptop", city="Lisbon", days=1)]),
    _w("cannot_verify", "account_security", "Stranger in the account, member cannot verify",
       "Same as above, but the member can't open the email on the account. Nothing may change until a person checks who she is.",
       devices=[PHONE, _dev(2, "Windows laptop", city="Lisbon", days=1)]),
    _w("new_tv", "account_security", "The stranger is her own new TV",
       "The unknown device is a TV the member bought last week. Nothing is wrong.",
       devices=[PHONE, _dev(2, "Vizor 55 TV", days=6)]),
    _w("email_changed", "account_security", "The email was changed by someone else",
       "The email on file was changed yesterday, so a code would go to the stranger. A person has to take this.",
       acc=_acc(email="qx7731@example.com", note="Email address changed on 2027-01-14."),
       devices=[PHONE, _dev(2, "Windows laptop", city="Lisbon", days=1)]),
]}

def personalise(rows: dict, person: dict | None) -> dict:
    """Put a person into a situation, so their name, email and home city all match."""
    if not person:
        return rows
    accounts = [{**a, "name": person["name"], "email": a["email"].replace("maya@", f"{person['key']}@")} if i == 0 else a for i, a in enumerate(rows["accounts"])]
    devices = [{**d, "city": person["city"] if d["city"] == HOME else d["city"]} for d in rows["devices"]]
    return {**rows, "accounts": accounts, "devices": devices}


if len(WORLDS) != 20:
    raise RuntimeError("expected 20 worlds")
