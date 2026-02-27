import pandas as pd
import random
from datetime import datetime, timedelta

# Configuration
start_date = datetime(2025, 1, 1)
end_date = datetime(2025, 1, 31)

suppliers = [
    {"supplier_id": "S1", "supplier_name": "Alpha Metals", "base_price": 98},
    {"supplier_id": "S2", "supplier_name": "Beta Alloys", "base_price": 118},
    {"supplier_id": "S3", "supplier_name": "Gamma Steels", "base_price": 110},
]

raw_material_id = "RM-STEEL-01"
received_by = ["John Doe", "Amit Sharma", "Priya Singh"]

data = []
po_counter = 1
invoice_counter = 1

current_date = start_date

while current_date <= end_date:
    for supplier in suppliers:

        planned_quantity = random.randint(80, 200)

        # Actual quantity ±10%
        variation = random.uniform(-0.1, 0.1)
        actual_quantity = int(planned_quantity * (1 + variation))

        # Lead time 3-7 days
        lead_time = random.randint(3, 7)
        planned_delivery_date = current_date + timedelta(days=lead_time)

        # Delivery delay (-1 to +2 days)
        delay = random.randint(-1, 2)
        actual_delivery_date = planned_delivery_date + timedelta(days=delay)

        # Price variation ±5%
        price_variation = random.uniform(-0.05, 0.05)
        unit_price = round(supplier["base_price"] * (1 + price_variation), 2)

        total_cost = round(actual_quantity * unit_price, 2)

        planned_price = round(planned_quantity * supplier["base_price"], 2)
        actual_price = total_cost

        data.append([
            f"PO{po_counter}",
            supplier["supplier_id"],
            supplier["supplier_name"],
            raw_material_id,
            current_date.date(),
            planned_delivery_date.date(),
            actual_delivery_date.date(),
            planned_quantity,
            actual_quantity,
            planned_price,
            actual_price,
            f"INV{invoice_counter}",
            actual_delivery_date.date(),
            actual_quantity,
            planned_quantity,
            unit_price,
            total_cost,
            random.choice(received_by)
        ])

        po_counter += 1
        invoice_counter += 1

    current_date += timedelta(days=1)

# Create DataFrame
columns = [
    "po_id", "supplier_id", "supplier_name", "raw_material_id",
    "order_date", "planned_delivery_date", "actual_delivery_date",
    "planned_quantity", "actual_quantity",
    "planned_price", "actual_price",
    "invoice_no", "invoice_date",
    "quantity_received", "expected_quantity",
    "unit_price", "total_cost", "received_by"
]

df = pd.DataFrame(data, columns=columns)

# Save to CSV
df.to_csv("procurement_dummy_january_2025.csv", index=False)

print("Dataset generated successfully!")
print("Total rows:", len(df))