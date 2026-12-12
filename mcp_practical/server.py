import os
import hmac
import json
from collections import defaultdict

import uvicorn

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations

from database import supabase


TOKEN = os.environ["MCP_TOKEN"]
PORT = int(os.getenv("PORT", "8000"))

if len(TOKEN) < 32:
    raise RuntimeError("Use a strong MCP_TOKEN")

mcp = FastMCP(
    "Euron Student Management",
    instructions=(
        "Manage fictional Euron student records, courses, "
        "enrollments, payments, assessments and support tickets. "
        "Use tools to retrieve real database values. "
        "Never invent records. Confirm changes with the user."
    ),
    host="0.0.0.0",
    port=PORT,
    stateless_http=True,
    json_response=True,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=False
    )
)

READ = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False
)

WRITE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=False,
    idempotentHint=False,
    openWorldHint=False
)

DELETE = ToolAnnotations(
    readOnlyHint=False,
    destructiveHint=True,
    idempotentHint=True,
    openWorldHint=False
)


@mcp.tool(annotations=READ)
def list_students(
    city: str = "",
    limit: int = 30
) -> list[dict]:
    """List Euron students, optionally filtered by city."""

    query = (
        supabase.table("euron_students")
        .select("*")
    )

    if city:
        query = query.ilike("city", city)

    return (
        query.order("id")
        .limit(max(1, min(limit, 100)))
        .execute()
        .data
    )
    
    
@mcp.tool(annotations=READ)
def get_student(student_id: int) -> list[dict]:
    """Retrieve a student using their unique ID."""

    return (
        supabase.table("euron_students")
        .select("*")
        .eq("id", student_id)
        .execute()
        .data
    )
    
    
@mcp.tool(annotations=READ)
def search_students(name: str) -> list[dict]:
    """Search students by full or partial name."""

    return (
        supabase.table("euron_students")
        .select("*")
        .ilike("name", f"%{name}%")
        .limit(100)
        .execute()
        .data
    )
    
@mcp.tool(annotations=WRITE)
def create_student(
    name: str,
    city: str,
    age: int
) -> dict:
    """Create a new student record."""

    response = supabase.table("euron_students").insert({
        "name": name,
        "city": city,
        "age": age
    }).execute()

    return response.data[0] if response.data else {}

@mcp.tool(annotations=READ)
def list_courses(
    category: str = "",
    max_fee: float = 0
) -> list[dict]:
    """List courses by category or maximum fee in INR.
    A max_fee of zero means no fee filter.
    """

    query = (
        supabase.table("euron_courses")
        .select("*")
    )

    if category:
        query = query.ilike("category", category)

    if max_fee > 0:
        query = query.lte("fee", max_fee)

    return query.order("id").limit(100).execute().data


@mcp.tool(annotations=READ)
def get_enrollments(
    student_id: int = 0,
    course_id: int = 0
) -> list[dict]:
    """Get enrollments with student and course details.
    Zero means no filter for the corresponding ID.
    """

    query = (
        supabase.table("euron_enrollments")
        .select(
            "*,"
            "euron_students(name,city),"
            "euron_courses(title,fee)"
        )
    )

    if student_id > 0:
        query = query.eq("student_id", student_id)

    if course_id > 0:
        query = query.eq("course_id", course_id)

    return query.order("id").limit(100).execute().data


@mcp.tool(annotations=READ)
def get_payment_summary() -> dict:
    """Calculate paid revenue, pending payments and
    failed payment amounts in INR.
    """

    payments = fetch_all("euron_payments")

    summary = {
        "paid": {"count": 0, "amount": 0},
        "pending": {"count": 0, "amount": 0},
        "failed": {"count": 0, "amount": 0}
    }

    for payment in payments:
        status = payment["status"]

        if status in summary:
            summary[status]["count"] += 1
            summary[status]["amount"] += float(
                payment["amount"]
            )

    return {
        "total_payment_records": len(payments),
        "total_revenue_inr": summary["paid"]["amount"],
        "breakdown": summary
    }


def fetch_all(table, columns="*"):
    rows = []
    start = 0
    page_size = 100

    while True:
        page = (
            supabase.table(table)
            .select(columns)
            .order("id")
            .range(start, start + page_size - 1)
            .execute()
            .data
        )

        rows.extend(page)

        if len(page) < page_size:
            return rows

        start += page_size
        
        
        

@mcp.tool(annotations=READ)
def get_course_analytics() -> list[dict]:
    """Return enrollment count, average progress and
    paid revenue for every course.
    """

    courses = fetch_all("euron_courses")
    enrollments = fetch_all("euron_enrollments")
    payments = fetch_all("euron_payments")

    paid_amounts = defaultdict(float)

    for payment in payments:
        if payment["status"] == "paid":
            paid_amounts[payment["enrollment_id"]] += float(
                payment["amount"]
            )

    result = []

    for course in courses:
        records = [
            e for e in enrollments
            if e["course_id"] == course["id"]
        ]

        count = len(records)

        result.append({
            "course_id": course["id"],
            "course": course["title"],
            "students": count,
            "average_progress": round(
                sum(e["progress"] for e in records) / count,
                2
            ) if count else 0,
            "revenue_inr": sum(
                paid_amounts[e["id"]] for e in records
            )
        })

    return sorted(
        result,
        key=lambda x: x["revenue_inr"],
        reverse=True
    )
    
    
async def send_json(send, status, data, extra=None):
    body = json.dumps(data).encode()

    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            *(extra or [])
        ]
    })

    await send({
        "type": "http.response.body",
        "body": body
    })
    
    
class BearerAuth:

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")

        if path == "/health":
            return await send_json(
                send,
                200,
                {
                    "status": "healthy",
                    "server": "Euron Student MCP"
                }
            )

        headers = {
            k.decode().lower(): v.decode()
            for k, v in scope.get("headers", [])
        }

        provided = headers.get("authorization", "")
        expected = f"Bearer {TOKEN}"

        if not hmac.compare_digest(
            provided.encode(),
            expected.encode()
        ):
            return await send_json(
                send,
                401,
                {"error": "Unauthorized"},
                extra=[
                    (b"www-authenticate", b"Bearer")
                ]
            )

        return await self.app(scope, receive, send)


app = BearerAuth(
    mcp.streamable_http_app()
)


if __name__ == "__main__":

    print("Euron Student MCP Server")
    print(f"MCP: http://localhost:{PORT}/mcp")
    print(f"Health: http://localhost:{PORT}/health")

    uvicorn.run(
        app,
        host="0.0.0.0",
        port=PORT
    )