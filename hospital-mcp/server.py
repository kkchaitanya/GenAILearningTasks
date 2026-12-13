"""
Hospital MCP server: lets a chat assistant (EURI, ChatGPT, Claude, ...) run a made-up hospital.

- Official MCP Python SDK (mcp 2.x, `MCPServer`).
- Streamable HTTP on /mcp, protected by a secret token (MCP_TOKEN). /health is open.
- Data lives in Supabase. sql/setup.sql creates the tables AND one Postgres function per tool;
  this server calls those functions through Supabase's REST API with SUPABASE_URL + key.
- Read tools run straight away. Write tools are marked as writes, so the chat app asks the user first.

Run:  pip install -r requirements.txt  &&  python server.py
"""

from __future__ import annotations

import hmac
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from urllib.parse import parse_qs

import anyio
import uvicorn
from dotenv import load_dotenv
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

# ---------------------------------------------------------------------
# Settings: read from .env next to this file (a variable set in the terminal wins)
# ---------------------------------------------------------------------
HERE = Path(__file__).resolve().parent
sys.stdout.reconfigure(line_buffering=True)  # log lines show at once, also under systemd
load_dotenv(HERE / ".env")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
# A secret key (sb_secret_...) is used if set; otherwise the publishable key (sb_publishable_...).
SUPABASE_KEY = (os.environ.get("SUPABASE_SECRET_KEY") or os.environ.get("SUPABASE_PUBLISHABLE_KEY") or "").strip()
TOKEN = os.environ.get("MCP_TOKEN", "").strip()
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "8000"))

if len(TOKEN) < 16 or TOKEN.startswith("change-me"):
    raise SystemExit("Set MCP_TOKEN in .env to a secret of at least 16 characters (see README).")
if not SUPABASE_URL.startswith("https://") or not SUPABASE_KEY:
    raise SystemExit("Set SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY in .env (Supabase -> Project Settings -> API Keys).")


# ---------------------------------------------------------------------
# Calling Supabase: every tool is a Postgres function, called as POST /rest/v1/rpc/<name>
# ---------------------------------------------------------------------
def rpc(function: str, **args):
    """Call a database function from sql/setup.sql. Empty (None) arguments are left out, so SQL defaults apply."""
    body = json.dumps({f"p_{k}": (v.isoformat() if isinstance(v, date) else v) for k, v in args.items() if v is not None})
    req = urllib.request.Request(
        f"{SUPABASE_URL}/rest/v1/rpc/{function}",
        data=body.encode(),
        method="POST",
        headers={"apikey": SUPABASE_KEY, "Content-Type": "application/json", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        try:
            err = json.loads(exc.read())
        except ValueError:
            err = {}
        code, message = err.get("code", ""), err.get("message", "")
        print(f"Supabase error in {function}: HTTP {exc.code} {code} {message}")
        if code == "P0001":  # RAISE EXCEPTION in our SQL: a friendly sentence for the user
            raise ToolError(message) from None
        if code == "23505":
            raise ToolError("That conflicts with existing data (already booked, used or claimed). Refresh and try again.") from None
        if code in ("PGRST202", "PGRST205", "42883", "42P01"):
            raise ToolError("The hospital database is not set up yet: run sql/setup.sql in the Supabase SQL Editor.") from None
        if exc.code in (401, 403):
            raise ToolError("Supabase refused the API key. Check SUPABASE_PUBLISHABLE_KEY in .env.") from None
        raise ToolError(f"The database could not do that: {message or 'HTTP ' + str(exc.code)}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"Supabase not reachable in {function}: {exc}")
        raise ToolError("The database is not reachable right now. Nothing was changed. Try again.") from None


def out(value) -> str:
    """Compact JSON for the model; a friendly line when a list is empty."""
    if value == []:
        return "Nothing matches."
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------------
# MCP server and its 20 tools (each one is a thin wrapper around a SQL function)
# ---------------------------------------------------------------------
mcp = MCPServer(
    "hospital",
    instructions=(
        "City Care Hospital, a made-up hospital (fictional people, prices in INR, times in IST). "
        "Use hospital_clock to resolve words like 'today' or 'tomorrow'. To book: find the patient, find a free slot, "
        "check insurance, then book_appointment. Do not give medical advice."
    ),
)

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
WRITE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)


# ---------- overview ----------
@mcp.tool(title="Hospital clock", annotations=READ)
def hospital_clock() -> str:
    """Current date and time at the hospital (Asia/Kolkata). Use it to work out 'today' and 'tomorrow'."""
    return out(rpc("hospital_clock"))


@mcp.tool(title="Hospital overview", annotations=READ)
def hospital_overview() -> str:
    """A one-glance dashboard: patients, doctors, today's appointments, bed occupancy, low stock,
    unpaid invoices and pending claims."""
    return out(rpc("hospital_overview"))


@mcp.tool(title="Hospital statistics", annotations=READ)
def hospital_stats(group_by: str = "month", months: int = 3, specialty: str | None = None) -> str:
    """Completed visits and revenue (INR) over the last `months` months (1-3), grouped by month, specialty,
    doctor or city. Optional filter: specialty. Use it for charts and trends."""
    return out(rpc("hospital_stats", group_by=group_by, months=months, specialty=specialty))


# ---------- patients ----------
@mcp.tool(title="Find patients", annotations=READ)
def find_patients(name: str = "", city: str | None = None) -> str:
    """Find patients by part of their name and/or by city (Bengaluru, Mumbai, Delhi, Pune, Chennai, Hyderabad).
    Returns patient ids such as PAT-001."""
    return out(rpc("find_patients", name=name, city=city))


@mcp.tool(title="Patient summary", annotations=READ)
def patient_summary(patient_id: str) -> str:
    """Everything about one patient: details, insurance policy, bed, upcoming appointments and unpaid invoices."""
    return out(rpc("patient_summary", patient_id=patient_id))


# ---------- appointments ----------
@mcp.tool(title="Find free slots", annotations=READ)
def find_available_slots(specialty: str, on_date: date, doctor_id: str | None = None) -> str:
    """Free doctor slots on a date (YYYY-MM-DD, IST) for a specialty: Cardiology, Orthopedics, Dermatology,
    Neurology or General Medicine. Optionally only one doctor. Slots exist up to 14 days ahead."""
    return out(rpc("find_available_slots", specialty=specialty, on_date=on_date, doctor_id=doctor_id))


@mcp.tool(title="Check insurance", annotations=READ)
def check_insurance(patient_id: str, specialty: str, service_date: date) -> str:
    """Is this patient's (demo) insurance valid for a specialty on a date? Returns coverage percent and the reason."""
    return out(rpc("check_insurance", patient_id=patient_id, specialty=specialty, service_date=service_date))


@mcp.tool(title="Book an appointment", annotations=WRITE)
def book_appointment(patient_id: str, slot_id: str, payment_mode: str = "insurance") -> str:
    """Book a free slot for a patient and create the invoice. payment_mode is 'insurance' (fails if not covered)
    or 'self_pay'. This changes data, so the chat app asks the user first."""
    return out(rpc("book_appointment", patient_id=patient_id, slot_id=slot_id, payment_mode=payment_mode))


@mcp.tool(title="List appointments", annotations=READ)
def list_appointments(patient_id: str | None = None, doctor_id: str | None = None, on_date: date | None = None,
                      status: str | None = None, limit: int = 25) -> str:
    """Appointments, newest first. Filter by patient, doctor, date (YYYY-MM-DD) and/or status (booked, completed, cancelled)."""
    return out(rpc("list_appointments", patient_id=patient_id, doctor_id=doctor_id, on_date=on_date, status=status, limit=limit))


@mcp.tool(title="Cancel an appointment", annotations=WRITE)
def cancel_appointment(appointment_id: str) -> str:
    """Cancel a booked appointment (e.g. APT-1234) and void its invoice. Paid or claimed appointments
    cannot be cancelled here. This changes data, so the chat app asks the user first."""
    return out(rpc("cancel_appointment", appointment_id=appointment_id))


# ---------- beds ----------
@mcp.tool(title="List beds", annotations=READ)
def list_beds(ward: str | None = None, free_only: bool = True) -> str:
    """Beds with occupancy per ward (General, Private, ICU). By default only free beds are listed."""
    return out(rpc("list_beds", ward=ward, free_only=free_only))


@mcp.tool(title="Allocate a bed", annotations=WRITE)
def allocate_bed(patient_id: str, bed_id: str) -> str:
    """Put a patient in a free bed (e.g. BED-04). This changes data, so the chat app asks the user first."""
    return out(rpc("allocate_bed", patient_id=patient_id, bed_id=bed_id))


@mcp.tool(title="Release a bed", annotations=WRITE)
def release_bed(bed_id: str) -> str:
    """Discharge: free an occupied bed. This changes data, so the chat app asks the user first."""
    return out(rpc("release_bed", bed_id=bed_id))


# ---------- pharmacy (inventory only: never recommend medicines or doses) ----------
@mcp.tool(title="Search medicines", annotations=READ)
def search_medicines(query: str = "", category: str | None = None) -> str:
    """Search pharmacy inventory by name and/or category (Analgesic, Antibiotic, Cardiac, Diabetes, Gastro,
    IV Fluids, Respiratory, Supplement, Consumable, ...). Inventory only: no medical advice."""
    return out(rpc("search_medicines", query=query, category=category))


@mcp.tool(title="Low stock", annotations=READ)
def low_stock_medicines() -> str:
    """Medicines at or below their reorder level, most urgent first, with a suggested reorder quantity."""
    return out(rpc("low_stock_medicines"))


@mcp.tool(title="Receive stock", annotations=WRITE)
def receive_stock(medicine_id: str, quantity: int) -> str:
    """Record a delivery: add `quantity` (1-10000) units to a medicine's stock. This changes data,
    so the chat app asks the user first."""
    return out(rpc("receive_stock", medicine_id=medicine_id, quantity=quantity))


# ---------- billing and insurance claims (demo only: no real payments or insurers) ----------
@mcp.tool(title="List invoices", annotations=READ)
def list_invoices(patient_id: str | None = None, status: str | None = None, limit: int = 25) -> str:
    """Invoices, newest first. Filter by patient and/or status (issued = unpaid, paid, void)."""
    return out(rpc("list_invoices", patient_id=patient_id, status=status, limit=limit))


@mcp.tool(title="Record a payment", annotations=WRITE)
def record_payment(invoice_id: str, reference: str) -> str:
    """Mark an unpaid invoice as paid with a payment reference (e.g. a UPI id). Demo only: no money moves.
    This changes data, so the chat app asks the user first."""
    return out(rpc("record_payment", invoice_id=invoice_id, reference=reference))


@mcp.tool(title="Submit an insurance claim", annotations=WRITE)
def submit_claim(invoice_id: str) -> str:
    """Claim the insurer's share of an invoice (demo queue, no real insurer is contacted).
    This changes data, so the chat app asks the user first."""
    return out(rpc("submit_claim", invoice_id=invoice_id))


@mcp.tool(title="List insurance claims", annotations=READ)
def list_claims(patient_id: str | None = None, status: str | None = None, limit: int = 25) -> str:
    """Insurance claims, newest first. Filter by patient and/or status (submitted, approved)."""
    return out(rpc("list_claims", patient_id=patient_id, status=status, limit=limit))


# ---------------------------------------------------------------------
# HTTP: token on /mcp, open /health
# ---------------------------------------------------------------------
def _authorized(scope) -> bool:
    """Accept `Authorization: Bearer <MCP_TOKEN>` (EURI, Claude, Inspector) or `?key=<MCP_TOKEN>` in the URL
    (for apps such as ChatGPT that cannot send a custom header)."""
    headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
    if hmac.compare_digest(headers.get("authorization", "").encode(), f"Bearer {TOKEN}".encode()):
        return True
    key = parse_qs(scope.get("query_string", b"").decode()).get("key", [""])[0]
    return hmac.compare_digest(key.encode(), TOKEN.encode())


def _database_ok() -> bool:
    try:
        rpc("hospital_overview")
        return True
    except ToolError as exc:  # details are printed by rpc(); never sent to the caller
        print(f"Health check failed: {exc}")
        return False


class TokenAuth:
    """ASGI middleware: /mcp needs the token; /health is open and also checks Supabase."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        path = scope.get("path", "")
        if path == "/health":
            db_ok = await anyio.to_thread.run_sync(_database_ok)
            return await _json(send, 200 if db_ok else 503,
                               {"ok": db_ok, "server": "hospital-mcp", "database": "ok" if db_ok else "not ready (see server log)"})
        if path.startswith("/mcp") and not _authorized(scope):
            print("401: missing or wrong token (a browser never sends one: open /health instead)")
            return await _json(send, 401, {"error": "unauthorized", "message": "Send Authorization: Bearer <MCP_TOKEN>."},
                               extra=[(b"www-authenticate", b'Bearer realm="hospital-mcp"')])
        return await self.app(scope, receive, send)


async def _json(send, status: int, body: dict, extra: list | None = None):
    await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"application/json"), *(extra or [])]})
    await send({"type": "http.response.body", "body": json.dumps(body).encode()})


# host="0.0.0.0" switches off the SDK's localhost-only Host check, so tunnels and the EC2 domain work.
# The token is what protects this server.
app = TokenAuth(mcp.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0"))

if __name__ == "__main__":
    print(f"Hospital MCP server on http://{HOST}:{PORT}/mcp (token required). Health check: http://{HOST}:{PORT}/health")
    print(f"Supabase project: {SUPABASE_URL}")
    uvicorn.run(app, host=HOST, port=PORT, access_log=False)
