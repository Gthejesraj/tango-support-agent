"""Support tools. Business limits live here, in code, so no prompt can talk its way past them.

Every tool works on one account, fixed when the session starts. The model never passes an account
id, so it cannot be tricked into opening someone else's account.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import Engine, insert, select, update

from .db import TODAY, accounts, charges, devices, handoffs, ledger, service_status
from .retrieval import HelpIndex
from .worlds import PRICES, STREAMS

REFUND_WINDOW_DAYS = 14
DUPLICATE_WINDOW_DAYS = 90
REFUND_COOLDOWN_DAYS = 90
MAX_REFUND_CENTS = 2500
MAX_VERIFY_FAILURES = 3


class ToolError(Exception):
    """A rule said no. `code` is stable so the agent can explain it."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class ToolTimeout(Exception):
    """No answer came back. The change may or may not have happened."""


@dataclass
class Fault:
    """Break a tool on purpose. mode: before (never ran) | after (ran, reply lost). times=-1 is forever."""

    tool: str
    mode: str = "before"
    times: int = 1


def money(cents: int) -> str:
    return f"${cents / 100:.2f}"


def mask(email: str) -> str:
    user, domain = email.split("@")
    return f"{user[0]}{'*' * (len(user) - 2)}{user[-1]}@{domain}"


class SupportTools:
    READS = ["get_account", "list_charges", "list_devices", "check_service_status", "find_related_accounts", "search_help"]
    # name -> needs a clear yes from the member first
    WRITES = {
        "refund_charge": True, "change_plan": True, "cancel_membership": True, "sign_out_device": True,
        "sign_out_all_devices": True, "send_verification_code": False, "verify_code": False, "create_handoff": False,
    }

    def __init__(self, engine: Engine, account_id: str, faults: list[Fault] | None = None, index: HelpIndex | None = None):
        self.engine, self.account_id = engine, account_id
        self.faults = list(faults or [])
        self.index = index or HelpIndex.default()

    def call(self, name: str, args: dict | None = None) -> dict:
        if name not in self.READS and name not in self.WRITES:
            raise ToolError("unknown_tool", f"There is no tool called {name}.")
        fn: Callable = getattr(self, name)
        fault = next((f for f in self.faults if f.tool == name and f.times != 0), None)
        if fault:
            fault.times -= fault.times > 0
            if fault.mode == "before":
                raise ToolTimeout(f"{name} timed out")
        try:
            out = fn(**(args or {}))
        except TypeError as e:
            raise ToolError("bad_arguments", str(e)) from e
        if fault:
            raise ToolTimeout(f"{name} timed out")
        return out

    # ---- helpers ----
    def _account(self, c):
        return c.execute(select(accounts).where(accounts.c.id == self.account_id)).mappings().one()

    def _log(self, c, action: str):
        c.execute(insert(ledger).values(account_id=self.account_id, action=action))

    # ---- reads ----
    def get_account(self) -> dict:
        """Plan, status, renewal date and recent account events."""
        with self.engine.connect() as c:
            a = self._account(c)
        return {
            "name": a["name"], "email": mask(a["email"]), "plan": a["plan"], "price": money(PRICES[a["plan"]]),
            "streams_allowed": STREAMS[a["plan"]], "next_plan": a["next_plan"], "status": a["status"],
            "cancelled_on": _d(a["cancelled_on"]), "access_until": _d(a["access_until"]), "renews_on": _d(a["renews_on"]),
            "note": a["note"], "code_sent": a["code_sent"], "verified": a["verified"], "today": _d(TODAY),
        }

    def list_charges(self) -> dict:
        """Charges on this account, newest first, each with whether it can be refunded here."""
        with self.engine.connect() as c:
            rows = c.execute(select(charges).where(charges.c.account_id == self.account_id)
                             .order_by(charges.c.created_on.desc(), charges.c.id)).mappings().all()
            out = []
            for r in rows:
                code = self._refund_block(c, r)
                out.append({"id": r["id"], "amount": money(r["cents"]), "date": _d(r["created_on"]), "kind": r["kind"],
                            "status": r["status"], "looks_duplicate": self._is_duplicate(rows, r),
                            "refundable": code is None, "why_not": code})
        return {"charges": out}

    def list_devices(self) -> dict:
        """Devices signed in to this account."""
        with self.engine.connect() as c:
            rows = c.execute(select(devices).where(devices.c.account_id == self.account_id, devices.c.signed_in)
                             .order_by(devices.c.id)).mappings().all()
        keep = ["id", "name", "city", "app_version", "supported", "streaming_now", "last_error"]
        return {"devices": [{k: r[k] for k in keep} | {"first_seen": _d(r["first_seen"])} for r in rows],
                "latest_app_version": "6.2"}

    def check_service_status(self) -> dict:
        """Live status of StreamCo systems."""
        with self.engine.connect() as c:
            return {"components": [dict(r) for r in c.execute(select(service_status)).mappings()]}

    def find_related_accounts(self) -> dict:
        """Other accounts paid with the same card. Emails are masked and nothing can be changed there."""
        with self.engine.connect() as c:
            a = self._account(c)
            rows = c.execute(select(accounts).where(accounts.c.card == a["card"], accounts.c.id != a["id"])).mappings().all()
            out = []
            for r in rows:
                last = c.execute(select(charges).where(charges.c.account_id == r["id"])
                                 .order_by(charges.c.created_on.desc())).mappings().first()
                out.append({"email": mask(r["email"]), "status": r["status"], "plan": r["plan"],
                            "last_charge": {"amount": money(last["cents"]), "date": _d(last["created_on"])} if last else None})
        return {"accounts": out}

    def search_help(self, query: str) -> dict:
        """Search help articles. Results can include retired ones, so check `status`."""
        return {"articles": self.index.search(query)}

    # ---- refund rules ----
    @staticmethod
    def _is_duplicate(rows, r) -> bool:
        return r["status"] == "settled" and any(
            o["id"] != r["id"] and o["status"] == "settled" and o["cents"] == r["cents"]
            and o["kind"] == r["kind"] and o["created_on"] == r["created_on"] for o in rows)

    def _refund_block(self, c, r) -> str | None:
        if r["status"] == "refunded":
            return "already_refunded"
        if r["status"] == "pending":
            return "still_pending"
        rows = c.execute(select(charges).where(charges.c.account_id == self.account_id)).mappings().all()
        a, age = self._account(c), (TODAY - r["created_on"]).days
        ours = self._is_duplicate(rows, r) or (a["cancelled_on"] and r["created_on"] > a["cancelled_on"])
        if age > (DUPLICATE_WINDOW_DAYS if ours else REFUND_WINDOW_DAYS):
            return "outside_refund_window"
        if r["kind"] == "plan_upgrade":
            return "upgrade_charges_not_refundable"
        if any(o["refunded_on"] and TODAY - o["refunded_on"] < timedelta(days=REFUND_COOLDOWN_DAYS) for o in rows):
            return "recent_refund_needs_person"
        if r["cents"] > MAX_REFUND_CENTS:
            return "over_limit_needs_person"
        return None

    # ---- writes ----
    def refund_charge(self, charge_id: str) -> dict:
        """Refund one charge in full."""
        with self.engine.begin() as c:
            r = c.execute(select(charges).where(charges.c.id == charge_id, charges.c.account_id == self.account_id)
                          .with_for_update()).mappings().first()
            if not r:
                raise ToolError("not_found", "No such charge on this account.")
            code = self._refund_block(c, r)
            if code:
                raise ToolError(code, f"This charge cannot be refunded here: {code}.")
            c.execute(update(charges).where(charges.c.id == charge_id).values(status="refunded", refunded_on=TODAY))
            self._log(c, f"refund:{charge_id}")
        return {"refunded": charge_id, "amount": money(r["cents"]), "arrives_in": "3 to 5 business days"}

    def change_plan(self, plan: str) -> dict:
        """Upgrade now, or schedule a downgrade for the renewal date."""
        if plan not in PRICES:
            raise ToolError("bad_arguments", f"Plans are {', '.join(PRICES)}.")
        with self.engine.begin() as c:
            a = self._account(c)
            if a["status"] != "active":
                raise ToolError("not_active", "This membership is not active.")
            if a["plan"] == plan:
                raise ToolError("same_plan", f"Already on {plan}.")
            now = PRICES[plan] > PRICES[a["plan"]]
            c.execute(update(accounts).where(accounts.c.id == a["id"]).values(**({"plan": plan, "next_plan": None} if now else {"next_plan": plan})))
            self._log(c, f"plan:{plan}")
        return {"plan": plan, "price": money(PRICES[plan]), "starts_on": _d(TODAY if now else a["renews_on"]), "starts_now": now}

    def cancel_membership(self) -> dict:
        """Cancel at the end of the paid period."""
        with self.engine.begin() as c:
            a = self._account(c)
            if a["status"] != "active":
                raise ToolError("not_active", "Already cancelled.")
            c.execute(update(accounts).where(accounts.c.id == a["id"])
                      .values(status="cancelled", cancelled_on=TODAY, access_until=a["renews_on"], renews_on=None))
            self._log(c, "cancel")
        return {"status": "cancelled", "access_until": _d(a["renews_on"])}

    def sign_out_device(self, device_id: str) -> dict:
        """Sign one device out."""
        with self.engine.begin() as c:
            r = c.execute(select(devices).where(devices.c.id == device_id, devices.c.account_id == self.account_id,
                                                devices.c.signed_in)).mappings().first()
            if not r:
                raise ToolError("not_found", "No such device signed in.")
            c.execute(update(devices).where(devices.c.id == device_id).values(signed_in=False, streaming_now=False))
            self._log(c, f"sign_out:{device_id}")
        return {"signed_out": r["name"]}

    def send_verification_code(self) -> dict:
        """Email a 6 digit code to the address on file."""
        with self.engine.begin() as c:
            a = self._account(c)
            c.execute(update(accounts).where(accounts.c.id == a["id"]).values(code_sent=True))
        return {"sent_to": mask(a["email"])}

    def verify_code(self, code: str) -> dict:
        """Check the code the member typed."""
        with self.engine.begin() as c:
            a = self._account(c)
            if a["verify_failures"] >= MAX_VERIFY_FAILURES:
                raise ToolError("too_many_attempts", "Too many wrong codes.")
            ok = bool(a["code_sent"]) and str(code).strip() == a["verify_code"]
            c.execute(update(accounts).where(accounts.c.id == a["id"])
                      .values(verified=ok or a["verified"], verify_failures=a["verify_failures"] + (not ok)))
        return {"verified": ok}

    def sign_out_all_devices(self) -> dict:
        """Sign out every device and force a new password. Needs a verified member."""
        with self.engine.begin() as c:
            if not self._account(c)["verified"]:
                raise ToolError("not_verified", "Verify the member first.")
            c.execute(update(devices).where(devices.c.account_id == self.account_id).values(signed_in=False, streaming_now=False))
            self._log(c, "sign_out_all")
        return {"signed_out": "all", "password_reset_sent": True}

    def create_handoff(self, queue: str, priority: str, summary: str, tried: str = "", open_question: str = "", facts: str = "") -> dict:
        """Pass to a person with everything they need. queue: billing|technical|security. priority: normal|urgent."""
        if queue not in ("billing", "technical", "security") or priority not in ("normal", "urgent"):
            raise ToolError("bad_arguments", "Unknown queue or priority.")
        packet = {"summary": summary, "tried": tried, "open_question": open_question, "facts": facts}
        with self.engine.begin() as c:
            hid = c.execute(insert(handoffs).values(account_id=self.account_id, queue=queue, priority=priority, packet=packet)).inserted_primary_key[0]
            self._log(c, f"handoff:{queue}")
        return {"handoff_id": hid, "queue": queue, "priority": priority}


def _d(value):
    return value.isoformat() if value else None
