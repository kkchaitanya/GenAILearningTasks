# Hospital MCP Server (Python + Supabase + AWS EC2 via Terraform)

An MCP server that lets a chat assistant (EURI, ChatGPT, Claude, ...) run **City Care Hospital**, a made-up hospital:
find patients, book doctor appointments, check insurance, allocate beds, track pharmacy stock, take payments and file claims.

```
 Chat app (EURI / ChatGPT)
        |  https://<ip>.sslip.io/mcp   + secret token
        v
 AWS EC2 t3.micro, Mumbai (ap-south-1)       <- created by Terraform
   Caddy (free HTTPS certificate)
        |
   python server.py  (MCP server, 20 tools)
        |  HTTPS: Supabase REST API (SUPABASE_URL + publishable key)
        v
 Supabase: tables (patients, doctors, slots, appointments, invoices, claims, beds, medicines)
           + one SQL function per tool (book_appointment, list_beds, ...)
```

All people and data are fictional. Prices are in INR, times in IST.

## What's in the folder

```
hospital-mcp/
├── server.py            the whole MCP server: settings, database helpers, 20 tools, token check
├── requirements.txt     3 Python packages
├── .env.example         copy to .env: SUPABASE_URL + SUPABASE_PUBLISHABLE_KEY + MCP_TOKEN
├── sql/setup.sql        paste into Supabase SQL Editor: tables + demo data + tool functions (re-run = reset)
└── terraform/           one EC2 instance + Elastic IP + firewall + HTTPS, in Mumbai
    ├── main.tf
    ├── variables.tf
    ├── outputs.tf
    ├── user_data.sh.tftpl     boot script: installs Python + Caddy, copies server.py in, starts it
    └── terraform.tfvars.example   optional: region, size, domain, SSH (secrets come from ../.env)
```

## The 20 tools

| Area | Read (run straight away) | Write (the chat app asks you to **Allow** first) |
|---|---|---|
| Overview | `hospital_clock`, `hospital_overview`, `hospital_stats` (charts: by month, specialty, doctor, city) | |
| Patients | `find_patients`, `patient_summary` | |
| Appointments | `find_available_slots`, `check_insurance`, `list_appointments` | `book_appointment`, `cancel_appointment` |
| Beds | `list_beds` | `allocate_bed`, `release_bed` |
| Pharmacy | `search_medicines`, `low_stock_medicines` | `receive_stock` |
| Billing | `list_invoices`, `list_claims` | `record_payment`, `submit_claim` |

Each write runs in one database transaction, so a booking creates the appointment **and** its invoice, or nothing.
Two people can never book the same slot (row lock + unique index).

---

## Step 1: Create the database in Supabase (5 min)

1. Go to [supabase.com](https://supabase.com) → **New project** (region **South Asia (Mumbai)** is closest to the EC2 server).
2. Open **SQL Editor** → **New query**. Open [`sql/setup.sql`](sql/setup.sql) in an editor, select **everything** (Ctrl+A),
   copy, paste it into the query box and press **Run**.
   - Supabase may warn *"Potential issue detected: destructive operation"*. Click **Run this query**.
     The script only drops this demo's own tables so that you can re-run it.
   - At the bottom you should see the row counts: 40 patients, 15 doctors, about 6,750 slots and about 1,450 appointments.
   - **Table Editor** (schema `public`) now shows `patients`, `doctors`, `appointments`, ... and
     **Database → Functions** shows the 20 tool functions.
3. Go to **Project Settings → API Keys** and copy the **Project URL** and the **publishable key** (`sb_publishable_...`).
   These are `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. No database password is needed.

How it fits together: every MCP tool in `server.py` calls the SQL function with the same name
(`POST https://<project>.supabase.co/rest/v1/rpc/book_appointment`). The logic and the transaction (appointment +
invoice together, slot locking) run inside Postgres. The tables have row-level security on, so the key can't read or
change them directly, only through these 20 functions.

> Dates are generated around the day you run the script, so "tomorrow" always has free slots.
> Before each class, run `setup.sql` again to get fresh dates and undo the last demo's changes.

## Step 2: Run it on your computer (5 min)

Needs Python 3.10+. Windows PowerShell:

```powershell
cd hospital-mcp
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
python -c "import secrets; print(secrets.token_hex(32))"     # this is your MCP_TOKEN
Copy-Item .env.example .env
notepad .env                                                  # paste SUPABASE_URL, SUPABASE_PUBLISHABLE_KEY, MCP_TOKEN
.venv\Scripts\python server.py
```

macOS / Linux: `python3 -m venv .venv`, `.venv/bin/pip install -r requirements.txt`, `cp .env.example .env`, `.venv/bin/python server.py`.

You should see `Hospital MCP server on http://127.0.0.1:8000/mcp`. Open **http://localhost:8000/health**:
`{"ok": true, "database": "ok"}` means the server can reach Supabase.
(Opening `/mcp` in a browser shows 401. That is expected, because the browser doesn't send the token.)

## Step 3: Test it with the MCP Inspector (2 min)

In a second terminal (needs Node.js):

```powershell
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer YOUR_MCP_TOKEN" --method tools/list

npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http --header "Authorization: Bearer YOUR_MCP_TOKEN" --method tools/call --tool-name hospital_stats --tool-arg group_by=specialty
```

Prefer clicking? Run `npx @modelcontextprotocol/inspector`, choose **Streamable HTTP**, URL `http://localhost:8000/mcp`,
and add the header `Authorization: Bearer YOUR_MCP_TOKEN`.

## Step 4: Deploy to AWS with Terraform (10 min)

You need the [AWS CLI](https://aws.amazon.com/cli/) logged in (`aws configure`, or `aws sts get-caller-identity` works)
and [Terraform](https://developer.hashicorp.com/terraform/install) 1.5+.

```powershell
cd terraform
terraform init
terraform apply                   # type "yes"
```

There is nothing else to fill in: Terraform reads `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY` (or `SUPABASE_SECRET_KEY`)
and `MCP_TOKEN` from the same `../.env` you used in Step 2 and copies them to the server. If a value is missing,
`apply` stops and says which one. To change a default (region, instance size, your own domain, SSH), copy
`terraform.tfvars.example` to `terraform.tfvars` and uncomment the line you need.

This creates, in **ap-south-1 (Mumbai)**: one **t3.micro** Ubuntu 24.04 instance, an Elastic IP and a security group
(ports 80 and 443 only). On first boot the instance installs Python and [Caddy](https://caddyserver.com), copies in
your `server.py`, and gets a free HTTPS certificate for `<your-ip>.sslip.io`.
[sslip.io](https://sslip.io) is a free DNS name that points at the IP, so you don't need a domain.

At the end Terraform prints:

```
health_url = "https://13-233-45-67.sslip.io/health"
mcp_url    = "https://13-233-45-67.sslip.io/mcp"
```

**Wait 3 to 5 minutes** for the first boot, then open `health_url`. You should get `{"ok": true, "database": "ok"}`.

| Task | Command (inside `terraform/`) |
|---|---|
| Show the URLs again | `terraform output` |
| URL with the token inside (for ChatGPT) | `terraform output -raw mcp_url_with_key` |
| Deploy a change to `server.py` or `.env` | `terraform apply` (replaces the instance; the IP and URL stay the same) |
| Delete everything after class | `terraform destroy` |

Costs: t3.micro is covered by the AWS Free Tier on eligible accounts, otherwise about US$0.01 an hour. The Elastic IP's
public IPv4 address costs about US$0.005 an hour. Run `terraform destroy` when you're done.

## Step 5: Connect it to a chat app

**EURI**: **Plugins** → **Add custom MCP server**
- Server URL: the `mcp_url` (`https://<ip>.sslip.io/mcp`)
- Sign-in: **Bearer token / API key**. Paste your `MCP_TOKEN` (just the token, without "Bearer").
- Connect. You should see 20 tools, and the 7 write tools show "Asks first". In a chat, open **+ → Use a plugin** and switch it on.

**ChatGPT** (custom connectors / developer mode): ChatGPT can't send a custom token header, so put the token in the URL.
- Server URL: the output of `terraform output -raw mcp_url_with_key` (`https://<ip>.sslip.io/mcp?key=<MCP_TOKEN>`)
- Authentication: **No authentication** (the `key` in the URL is the secret, so don't share that URL).

**Any other MCP client** (Claude, Cursor, MCP Inspector, ...): same URL with the header `Authorization: Bearer <MCP_TOKEN>`,
or the `?key=` URL if the app has no header field.

Trying it from your laptop before deploying? Use a tunnel: `cloudflared tunnel --url http://localhost:8000`
(or `ngrok http 8000`), then use `https://<tunnel-address>/mcp` exactly as above.

## Things to ask in class

1. *Give me today's hospital overview.*
2. *Show monthly revenue for the last 3 months as a bar chart.*
3. *Compare revenue by specialty in a chart. Which specialty earns the most?*
4. *Find patients named Sharma in Pune and summarise PAT-010.*
5. *Find a cardiologist tomorrow morning for PAT-001, check their insurance, and book it.* The chat app shows an **Allow** card first.
6. *Try to book a Cardiology slot tomorrow for PAT-005 on insurance.* It's refused because the policy covers General Medicine only. Then: *OK, book it as self pay.*
7. *How many ICU beds are free? Put PAT-002 in one.* Then: *Discharge them.*
8. *Which medicines are low on stock? Draft a reorder list with costs.* Then: *We received 50 insulin pens.*
9. *List unpaid invoices for PAT-001 and record a payment with reference UPI-12345.*
10. *Submit an insurance claim for that invoice and list submitted claims.*

Show students the data changing live in Supabase **Table Editor**, for example in `appointments`
after a booking, `beds` after allocating a bed, or `claims` after a claim.

## If something goes wrong

| Problem | Fix |
|---|---|
| `Set MCP_TOKEN ...` / `Set SUPABASE_URL ...` at startup | `.env` is missing or a value is empty. It must sit next to `server.py`. |
| `/health` says `"database": "not ready"` | The server window prints why. Usually `sql/setup.sql` hasn't been run, or the URL or key is wrong. |
| Tool says *"The hospital database is not set up yet"* | Run `sql/setup.sql` in the Supabase SQL Editor (the whole file). |
| SQL Editor shows an error | Make sure you pasted the **whole** file, from `BEGIN;` to the last `SELECT`, and pressed Run (not "Explain"). Then run it again. |
| 401 from `/mcp` | The token doesn't match `MCP_TOKEN` exactly. Paste just the token, without "Bearer". If you changed `.env`, restart the server. |
| No free slots | Slots run to 14 days ahead of the day you ran `setup.sql`. Run it again. |
| EC2 health URL doesn't load | Wait 5 minutes after `apply`. Then check EC2 console → instance → **Actions → Monitor and troubleshoot → Get system log** for the boot script's output. |
| Chat app says it needs https / private address | Use the `https://...sslip.io/mcp` URL (or a tunnel), never `http://localhost`. |
| Need a shell on the server | Set `ssh_key_name` (and your IP in `ssh_cidr`) in `terraform.tfvars`, then `terraform apply`. On the server: `sudo journalctl -u hospital-mcp -f` for logs, `sudo systemctl restart hospital-mcp` to restart. |

## Security notes (keep in mind, it's a demo)

- Never commit `.env`; `.gitignore` already excludes it (and `terraform/terraform.tfvars`). Terraform also stores the
  secrets in `terraform.tfstate` and in the instance's user data, so keep your state file private.
- One shared token protects the server. Anyone who has it can use all 20 tools. Use a new token for each class.
- The tables have row-level security on and no direct grants, so the Supabase key can only call the 20 tool functions.
  The publishable key is meant to be public, though: anyone who has it could call those functions directly, bypassing
  the MCP token. That's fine for fictional demo data. For stronger protection, put the **secret** key
  (`SUPABASE_SECRET_KEY=sb_secret_...`) in `.env` and remove `anon, authenticated,` from the GRANT line at the
  end of `setup.sql`.
- This is a teaching project with synthetic data. It doesn't give medical advice and doesn't call real insurers or payment systems.
