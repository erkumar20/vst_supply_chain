from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import pandas as pd
import glob, os, re
from datetime import datetime
from email.message import EmailMessage
import smtplib
from fpdf import FPDF
from dotenv import load_dotenv

# ==============================
# Load environment variables
# ==============================
load_dotenv()
SENDER_EMAIL = os.getenv("SENDER_EMAIL")
SENDER_PASSWORD = os.getenv("SENDER_PASSWORD")
RECIPIENT_EMAIL = os.getenv("RECIPIENT_EMAIL")
SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", 587))

# ==============================
# FastAPI setup
# ==============================
app = FastAPI(title="Supply Chain KPI Intelligence API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

po_df = None

# ==============================
# Load Data
# ==============================
def load_latest_csv(pattern):
    files = glob.glob(pattern)
    if not files:
        raise FileNotFoundError("No CSV files found")
    return pd.read_csv(max(files, key=os.path.getmtime))

@app.on_event("startup")
def startup_event():
    global po_df
    po_df = load_latest_csv("data/*.csv")
    po_df["order_date"] = pd.to_datetime(po_df["order_date"])
    po_df["planned_delivery_date"] = pd.to_datetime(po_df["planned_delivery_date"])
    po_df["actual_delivery_date"] = pd.to_datetime(po_df["actual_delivery_date"])
    po_df["delay_days"] = (po_df["actual_delivery_date"] - po_df["planned_delivery_date"]).dt.days
    po_df["delay_flag"] = (po_df["delay_days"] > 0).astype(int)
    po_df["on_time_flag"] = (po_df["delay_days"] <= 0).astype(int)
    po_df["lead_time_days"] = (po_df["actual_delivery_date"] - po_df["order_date"]).dt.days
    po_df["fill_rate"] = (po_df["actual_quantity"] / po_df["planned_quantity"]) * 100

# ==============================
# Helper Functions
# ==============================
def filter_po_data(start_date=None, end_date=None, supplier=None):
    df = po_df.copy()
    if start_date:
        df = df[df["order_date"] >= pd.to_datetime(start_date)]
    if end_date:
        df = df[df["order_date"] <= pd.to_datetime(end_date)]
    if supplier:
        df = df[df["supplier_id"] == supplier]
    return df

def send_email_with_pdf(subject, body, pdf_path):
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = SENDER_EMAIL
    msg["To"] = RECIPIENT_EMAIL
    msg.set_content(body)

    with open(pdf_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype="application",
            subtype="pdf",
            filename=os.path.basename(pdf_path),
        )

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(SENDER_EMAIL, SENDER_PASSWORD)
        server.send_message(msg)

def create_pdf_alert(po_row, pdf_path):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Arial", 'B', 16)
    pdf.cell(0, 10, "ALLOCATION BREACH ALERT", ln=True, align="C")
    pdf.ln(10)

    pdf.set_font("Arial", '', 12)
    pdf.cell(0, 8, f"Date Checked: {datetime.now().strftime('%Y-%m-%d')}", ln=True)
    pdf.cell(0, 8, f"PO ID: {po_row['po_id']}", ln=True)
    pdf.cell(0, 8, f"Supplier: {po_row['supplier_id']}", ln=True)
    pdf.cell(0, 8, f"Ordered Quantity: {po_row['planned_quantity']}", ln=True)
    pdf.cell(0, 8, f"Received Quantity: {po_row['actual_quantity']}", ln=True)
    pdf.cell(0, 8, f"Expected Budget: ${po_row['planned_price'] * po_row['planned_quantity']}", ln=True)
    pdf.cell(0, 8, f"Actual Cost: ${po_row['actual_price'] * po_row['actual_quantity']}", ln=True)
    budget_excess = (po_row['actual_price'] * po_row['actual_quantity']) - (po_row['planned_price'] * po_row['planned_quantity'])
    pdf.cell(0, 8, f"Budget Exceeded: ${budget_excess}", ln=True)

    pdf.output(pdf_path)

def check_allocation_breaches(start_date=None, end_date=None, supplier=None):
    df = filter_po_data(start_date, end_date, supplier)
    breaches = df[df["actual_quantity"] > df["planned_quantity"]]
    for _, row in breaches.iterrows():
        subject = "ALERT! Allocation breach detected"
        body = f"Allocation breach detected for PO {row['po_id']} (Supplier: {row['supplier_id']})"
        pdf_path = f"alerts/{row['po_id']}_alert.pdf"
        os.makedirs("alerts", exist_ok=True)
        create_pdf_alert(row, pdf_path)
        send_email_with_pdf(subject, body, pdf_path)

# ==============================
# KPI ENDPOINTS
# ==============================
@app.get("/kpi/on-time-delivery")
def on_time_delivery(start_date: str = None, end_date: str = None):
    df = filter_po_data(start_date, end_date)
    percentage = round((df["on_time_flag"].sum() / len(df)) * 100, 2) if not df.empty else 0
    return {"on_time_percentage": percentage}

@app.get("/kpi/total-orders")
def total_orders(start_date: str = None, end_date: str = None):
    df = filter_po_data(start_date, end_date)
    return {"total_orders": len(df)}

@app.get("/kpi/avg-delay")
def avg_delay(start_date: str = None, end_date: str = None):
    df = filter_po_data(start_date, end_date)
    delayed = df[df["delay_days"] > 0]
    avg = round(delayed["delay_days"].mean(), 2) if not delayed.empty else 0
    return {"avg_delay_days": avg}

@app.get("/kpi/check-allocation-breaches")
def allocation_breaches(
    start_date: str = Query(None),
    end_date: str = Query(None),
    supplier: str = Query(None)
):
    check_allocation_breaches(start_date, end_date, supplier)
    return {"status": "Allocation breach check complete. Emails sent for any breaches."}

# -------------------------
# New: Allocation Summary Endpoint
# -------------------------
@app.get("/kpi/allocation-summary")
def allocation_summary(start_date: str = Query(None), end_date: str = Query(None)):
    df = filter_po_data(start_date, end_date)
    summary = df.groupby("supplier_id").agg(
        planned_quantity=("planned_quantity", "sum"),
        actual_quantity=("actual_quantity", "sum")
    ).reset_index()

    total_planned = summary["planned_quantity"].sum()
    total_actual = summary["actual_quantity"].sum()
    summary["planned_allocation_pct"] = round((summary["planned_quantity"] / total_planned) * 100, 2) if total_planned else 0
    summary["actual_allocation_pct"] = round((summary["actual_quantity"] / total_actual) * 100, 2) if total_actual else 0
    summary["status"] = summary.apply(lambda x: "⚠ Warning" if x["actual_quantity"] > x["planned_quantity"] else "✅ OK", axis=1)

    return summary.to_dict(orient="records")

# -------------------------
# New: Invoice Table Endpoint
# -------------------------
@app.get("/kpi/invoice/{supplier_id}")
def invoice_table(supplier_id: str, start_date: str = Query(None), end_date: str = Query(None)):
    df = filter_po_data(start_date, end_date, supplier=supplier_id)
    df["total_planned_cost"] = df["planned_quantity"] * df["planned_price"]
    df["total_actual_cost"] = df["actual_quantity"] * df["actual_price"]
    return df.to_dict(orient="records")

# ==============================
# CHATBOT ENGINE
# ==============================
class ChatRequest(BaseModel):
    query: str

def extract_suppliers(query):
    return re.findall(r"s\d+", query.lower())

def extract_dates(query):
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", query)
    if len(dates) == 2:
        return dates[0], dates[1]
    return None, None

def detect_intent(query):
    q = query.lower()
    if "compare" in q:
        return "compare_suppliers"
    if "trend" in q:
        return "trend"
    if "on time" in q:
        return "on_time"
    if "average delay" in q:
        return "avg_delay"
    if "total cost" in q:
        return "total_cost"
    if "fill rate" in q:
        return "fill_rate"
    return "unknown"

@app.post("/chat")
def chat(request: ChatRequest):
    query = request.query
    intent = detect_intent(query)
    suppliers = extract_suppliers(query)
    start_date, end_date = extract_dates(query)
    df = filter_po_data(start_date, end_date)

    if df.empty:
        return {"response": "No data found for the selected filters."}

    # ON TIME
    if intent == "on_time":
        percentage = round((df["on_time_flag"].sum() / len(df)) * 100, 2)
        message = f"The overall On-Time Delivery performance is {percentage}%."
        if percentage > 90:
            message += " Performance is excellent."
        elif percentage > 75:
            message += " Performance is acceptable but can improve."
        else:
            message += " Performance is below expectations."
        return {"response": message, "data": {"on_time_percentage": percentage}}

    # AVG DELAY
    if intent == "avg_delay":
        delayed = df[df["delay_days"] > 0]
        avg = round(delayed["delay_days"].mean(), 2) if not delayed.empty else 0
        return {"response": f"The average delivery delay is {avg} days.", "data": {"avg_delay_days": avg}}

    # FILL RATE
    if intent == "fill_rate":
        fill = round(df["fill_rate"].mean(), 2)
        return {"response": f"The average fill rate is {fill}%.", "data": {"fill_rate": fill}}

    # SUPPLIER COMPARISON
    if intent == "compare_suppliers" and len(suppliers) == 2:
        s1, s2 = suppliers[0].upper(), suppliers[1].upper()
        df1 = df[df["supplier_id"] == s1]
        df2 = df[df["supplier_id"] == s2]
        if df1.empty or df2.empty:
            return {"response": "Insufficient data for comparison."}
        on_time_1 = round((df1["on_time_flag"].sum() / len(df1)) * 100, 2)
        on_time_2 = round((df2["on_time_flag"].sum() / len(df2)) * 100, 2)
        better = s1 if on_time_1 > on_time_2 else s2
        return {
            "response": (
                f"{s1} On-Time Delivery: {on_time_1}%\n"
                f"{s2} On-Time Delivery: {on_time_2}%\n\n"
                f"{better} is currently performing better."
            ),
            "comparison": {s1: on_time_1, s2: on_time_2}
        }

    # TREND
    if intent == "trend":
        trend = df.groupby("order_date")["on_time_flag"].mean() * 100
        trend = trend.round(2)
        return {
            "response": "Here is the On-Time Delivery trend over time.",
            "chart": {"type": "line", "labels": trend.index.astype(str).tolist(), "values": trend.tolist()}
        }

    return {"response": "I can only answer dataset-related KPI questions."}