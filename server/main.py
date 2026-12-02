import math
import threading
from datetime import datetime, timedelta
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from typing import List, Literal, Optional
from pydantic import BaseModel
from mock_data import inventory_items, orders, demand_forecasts, backlog_items, spending_summary, monthly_spending, category_spending, recent_transactions, purchase_orders

app = FastAPI(title="Factory Inventory Management System")

# Quarter mapping for date filtering
QUARTER_MAP = {
    'Q1-2025': ['2025-01', '2025-02', '2025-03'],
    'Q2-2025': ['2025-04', '2025-05', '2025-06'],
    'Q3-2025': ['2025-07', '2025-08', '2025-09'],
    'Q4-2025': ['2025-10', '2025-11', '2025-12']
}

def filter_by_month(items: list, month: Optional[str]) -> list:
    """Filter items by month/quarter based on order_date field"""
    if not month or month == 'all':
        return items

    if month.startswith('Q'):
        # Handle quarters
        if month in QUARTER_MAP:
            months = QUARTER_MAP[month]
            return [item for item in items if any(m in item.get('order_date', '') for m in months)]
    else:
        # Direct month match
        return [item for item in items if month in item.get('order_date', '')]

    return items

def apply_filters(items: list, warehouse: Optional[str] = None, category: Optional[str] = None,
                 status: Optional[str] = None) -> list:
    """Apply common filters to a list of items"""
    filtered = items

    if warehouse and warehouse != 'all':
        filtered = [item for item in filtered if item.get('warehouse') == warehouse]

    if category and category != 'all':
        filtered = [item for item in filtered if item.get('category', '').lower() == category.lower()]

    if status and status != 'all':
        filtered = [item for item in filtered if item.get('status', '').lower() == status.lower()]

    return filtered

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Data models
class InventoryItem(BaseModel):
    id: str
    sku: str
    name: str
    category: str
    warehouse: str
    quantity_on_hand: int
    reorder_point: int
    unit_cost: float
    location: str
    last_updated: str

class Order(BaseModel):
    id: str
    order_number: str
    customer: str
    items: List[dict]
    status: str
    order_date: str
    expected_delivery: str
    total_value: float
    actual_delivery: Optional[str] = None
    warehouse: Optional[str] = None
    category: Optional[str] = None

class DemandForecast(BaseModel):
    id: str
    item_sku: str
    item_name: str
    current_demand: int
    forecasted_demand: int
    trend: str
    period: str
    unit_cost: Optional[float] = None
    lead_time_days: Optional[int] = None

class BacklogItem(BaseModel):
    id: str
    order_id: str
    item_sku: str
    item_name: str
    quantity_needed: int
    quantity_available: int
    days_delayed: int
    priority: str
    has_purchase_order: Optional[bool] = False
    purchase_order_id: Optional[str] = None

class PurchaseOrder(BaseModel):
    id: str
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    status: str
    created_date: str
    notes: Optional[str] = None

class CreatePurchaseOrderRequest(BaseModel):
    backlog_item_id: str
    supplier_name: str
    quantity: int
    unit_cost: float
    expected_delivery_date: str
    notes: Optional[str] = None

# API endpoints
@app.get("/")
def root():
    return {"message": "Factory Inventory Management System API", "version": "1.0.0"}

@app.get("/api/inventory", response_model=List[InventoryItem])
def get_inventory(
    warehouse: Optional[str] = None,
    category: Optional[str] = None
):
    """Get all inventory items with optional filtering"""
    return apply_filters(inventory_items, warehouse, category)

@app.get("/api/inventory/{item_id}", response_model=InventoryItem)
def get_inventory_item(item_id: str):
    """Get a specific inventory item"""
    item = next((item for item in inventory_items if item["id"] == item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    return item

@app.get("/api/orders", response_model=List[Order])
def get_orders(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get all orders with optional filtering"""
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)
    return filtered_orders

@app.get("/api/orders/{order_id}", response_model=Order)
def get_order(order_id: str):
    """Get a specific order"""
    order = next((order for order in orders if order["id"] == order_id), None)
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return order

@app.get("/api/demand", response_model=List[DemandForecast])
def get_demand_forecasts():
    """Get demand forecasts"""
    return demand_forecasts

@app.get("/api/backlog", response_model=List[BacklogItem])
def get_backlog():
    """Get backlog items with purchase order status"""
    # Add has_purchase_order flag to each backlog item
    result = []
    for item in backlog_items:
        item_dict = dict(item)
        # Check if this backlog item has a purchase order
        po = next((po for po in purchase_orders if po["backlog_item_id"] == item["id"]), None)
        item_dict["has_purchase_order"] = po is not None
        # The Dashboard decides between "Create PO" and "View PO" from this id
        item_dict["purchase_order_id"] = po["id"] if po else None
        result.append(item_dict)
    return result

@app.get("/api/dashboard/summary")
def get_dashboard_summary(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get summary statistics for dashboard with optional filtering"""
    # Filter inventory
    filtered_inventory = apply_filters(inventory_items, warehouse, category)

    # Filter orders
    filtered_orders = apply_filters(orders, warehouse, category, status)
    filtered_orders = filter_by_month(filtered_orders, month)

    total_inventory_value = sum(item["quantity_on_hand"] * item["unit_cost"] for item in filtered_inventory)
    low_stock_items = len([item for item in filtered_inventory if item["quantity_on_hand"] <= item["reorder_point"]])
    pending_orders = len([order for order in filtered_orders if order["status"] in ["Processing", "Backordered"]])
    total_backlog_items = len(backlog_items)

    return {
        "total_inventory_value": round(total_inventory_value, 2),
        "low_stock_items": low_stock_items,
        "pending_orders": pending_orders,
        "total_backlog_items": total_backlog_items,
        "total_orders_value": sum(order["total_value"] for order in filtered_orders)
    }

@app.get("/api/spending/summary")
def get_spending_summary():
    """Get spending summary statistics"""
    return spending_summary

@app.get("/api/spending/monthly")
def get_monthly_spending():
    """Get monthly spending breakdown"""
    return monthly_spending

@app.get("/api/spending/categories")
def get_category_spending():
    """Get spending by category"""
    return category_spending

@app.get("/api/spending/transactions")
def get_recent_transactions():
    """Get recent transactions"""
    return recent_transactions

def _quarter_label(order_date: str) -> Optional[str]:
    """Turn an order date (YYYY-MM-DD) into a label such as Q1-2025, or None if it cannot be read."""
    try:
        parsed = datetime.strptime(order_date[:10], "%Y-%m-%d")
    except (TypeError, ValueError):
        return None
    return f"Q{(parsed.month - 1) // 3 + 1}-{parsed.year}"

@app.get("/api/reports/quarterly")
def get_quarterly_reports(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get quarterly performance reports, with the same optional filters as the orders endpoint"""
    # A single-month filter (YYYY-MM) would leave one month under a whole-quarter label, so widen it
    # to the quarter that contains the month. Quarter filters (Q1-2025) are used as given.
    if month and len(month) == 7 and month[4] == '-':
        month = _quarter_label(month + '-01') or month
    filtered_orders = filter_by_month(apply_filters(orders, warehouse, category, status), month)
    quarters = {}

    for order in filtered_orders:
        # Any year works; orders with an unreadable date are skipped
        quarter = _quarter_label(order.get('order_date', ''))
        if quarter is None:
            continue

        if quarter not in quarters:
            quarters[quarter] = {
                'quarter': quarter,
                'total_orders': 0,
                'total_revenue': 0,
                'delivered_orders': 0,
                'avg_order_value': 0
            }

        quarters[quarter]['total_orders'] += 1
        quarters[quarter]['total_revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            quarters[quarter]['delivered_orders'] += 1

    # Calculate averages and fulfillment rate
    result = []
    for q, data in quarters.items():
        if data['total_orders'] > 0:
            data['avg_order_value'] = round(data['total_revenue'] / data['total_orders'], 2)
            data['fulfillment_rate'] = round((data['delivered_orders'] / data['total_orders']) * 100, 1)
        result.append(data)

    # Sort chronologically: by year, then quarter number (a plain string sort would put Q1-2026 before Q2-2025)
    result.sort(key=lambda x: (x['quarter'].split('-')[1], x['quarter'][:2]))
    return result

@app.get("/api/reports/monthly-trends")
def get_monthly_trends(
    warehouse: Optional[str] = None,
    category: Optional[str] = None,
    status: Optional[str] = None,
    month: Optional[str] = None
):
    """Get month-over-month trends, with the same optional filters as the orders endpoint"""
    filtered_orders = filter_by_month(apply_filters(orders, warehouse, category, status), month)
    months = {}

    for order in filtered_orders:
        order_date = order.get('order_date', '')
        if not order_date:
            continue

        # Extract month (format: YYYY-MM-DD)
        month_key = order_date[:7]  # Gets YYYY-MM

        if month_key not in months:
            months[month_key] = {
                'month': month_key,
                'order_count': 0,
                'revenue': 0,
                'delivered_count': 0
            }

        months[month_key]['order_count'] += 1
        months[month_key]['revenue'] += order.get('total_value', 0)
        if order.get('status') == 'Delivered':
            months[month_key]['delivered_count'] += 1

    # Convert to list and sort
    result = list(months.values())
    result.sort(key=lambda x: x['month'])
    return result

# Restocking orders live in server memory only; they reset when the server restarts.
restock_orders: list = []
# Guards id generation (count + append) against concurrent requests
restock_lock = threading.Lock()
MAX_RESTOCK_QUANTITY = 1_000_000

class RestockItem(BaseModel):
    sku: str
    quantity: int

class CreateRestockOrderRequest(BaseModel):
    items: List[RestockItem]

class RestockOrder(BaseModel):
    id: str
    order_number: str
    submitted_date: str
    items: List[dict]
    total_cost: float
    lead_time_days: int
    expected_delivery: str

@app.post("/api/restocking/orders", response_model=RestockOrder, status_code=201)
def create_restock_order(request: CreateRestockOrderRequest):
    """Submit a restocking order. Prices and lead times come from the forecast data, never from the client."""
    if not request.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item")

    forecasts_by_sku = {f["item_sku"]: f for f in demand_forecasts}
    lines = []
    seen_skus = set()
    for item in request.items:
        if item.sku in seen_skus:
            raise HTTPException(status_code=400, detail=f"Duplicate SKU in order: {item.sku}")
        seen_skus.add(item.sku)
        forecast = forecasts_by_sku.get(item.sku)
        if forecast is None:
            raise HTTPException(status_code=404, detail=f"Unknown SKU: {item.sku}")
        if item.quantity <= 0:
            raise HTTPException(status_code=400, detail=f"Quantity must be positive for {item.sku}")
        if item.quantity > MAX_RESTOCK_QUANTITY:
            raise HTTPException(status_code=400, detail=f"Quantity for {item.sku} exceeds the maximum of {MAX_RESTOCK_QUANTITY}")
        if forecast.get("unit_cost") is None or forecast.get("lead_time_days") is None:
            raise HTTPException(status_code=400, detail=f"{item.sku} has no cost or lead time data")
        lines.append({
            "sku": item.sku,
            "name": forecast["item_name"],
            "quantity": item.quantity,
            "unit_cost": forecast["unit_cost"],
            "lead_time_days": forecast["lead_time_days"],
            "line_total": round(item.quantity * forecast["unit_cost"], 2),
        })

    # The whole order arrives when its slowest item does
    lead_time = max(line["lead_time_days"] for line in lines)
    now = datetime.now()
    with restock_lock:
        count = len(restock_orders) + 1
        order = {
            "id": str(count),
            "order_number": f"RST-{now.year}-{count:04d}",
            "submitted_date": now.isoformat(timespec="seconds"),
            "items": lines,
            "total_cost": round(sum(line["line_total"] for line in lines), 2),
            "lead_time_days": lead_time,
            "expected_delivery": (now + timedelta(days=lead_time)).isoformat(timespec="seconds"),
        }
        restock_orders.append(order)
    return order

@app.get("/api/restocking/orders", response_model=List[RestockOrder])
def get_restock_orders():
    """Get submitted restocking orders, newest first"""
    return list(reversed(restock_orders))

# Tasks live in server memory only; they reset when the server restarts.
tasks: list = []
task_lock = threading.Lock()
# The client's built-in demo tasks use small ids (1-4) and the UI tells demo tasks from API tasks
# by id, so API-created tasks start well above that range to avoid collisions.
next_task_id = 1000
MAX_TASK_TITLE_LENGTH = 200

class Task(BaseModel):
    id: int
    title: str
    priority: str
    dueDate: str
    status: str

class CreateTaskRequest(BaseModel):
    title: str
    priority: Literal["high", "medium", "low"] = "medium"
    dueDate: str

def _parse_iso_date(value: str, field: str):
    """Parse YYYY-MM-DD or raise a 400 naming the field."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail=f"{field} must be a date in YYYY-MM-DD format")

@app.get("/api/tasks", response_model=List[Task])
def get_tasks():
    """Get tasks created through the API, newest first"""
    with task_lock:
        return list(reversed(tasks))

@app.post("/api/tasks", response_model=Task, status_code=201)
def create_task(request: CreateTaskRequest):
    """Create a task. New tasks start as pending."""
    global next_task_id
    title = request.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="title must not be empty")
    if len(title) > MAX_TASK_TITLE_LENGTH:
        raise HTTPException(status_code=400, detail=f"title must be at most {MAX_TASK_TITLE_LENGTH} characters")
    # Store the normalised form so "2030-1-5" is saved as "2030-01-05"; clients parse zero-padded dates only
    due_date = _parse_iso_date(request.dueDate, "dueDate").isoformat()
    with task_lock:
        # A counter, not len(tasks)+1, so ids stay unique after deletions
        task = {
            "id": next_task_id,
            "title": title,
            "priority": request.priority,
            "dueDate": due_date,
            "status": "pending",
        }
        next_task_id += 1
        tasks.append(task)
    return task

@app.patch("/api/tasks/{task_id}", response_model=Task)
def toggle_task(task_id: int):
    """Toggle a task between pending and completed"""
    with task_lock:
        task = next((t for t in tasks if t["id"] == task_id), None)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        task["status"] = "completed" if task["status"] == "pending" else "pending"
        return task

@app.delete("/api/tasks/{task_id}")
def delete_task(task_id: int):
    """Delete a task"""
    with task_lock:
        task = next((t for t in tasks if t["id"] == task_id), None)
        if task is None:
            raise HTTPException(status_code=404, detail="Task not found")
        tasks.remove(task)
    return {"message": "Task deleted"}

# Purchase orders are appended to the list loaded from purchase_orders.json (in memory only),
# which is also what /api/backlog reads to flag items that already have a PO.
po_lock = threading.Lock()
MAX_PO_QUANTITY = 1_000_000

@app.post("/api/purchase-orders", response_model=PurchaseOrder, status_code=201)
def create_purchase_order(request: CreatePurchaseOrderRequest):
    """Create a purchase order for a backlog item. Each backlog item can have one."""
    supplier = request.supplier_name.strip()
    if not supplier:
        raise HTTPException(status_code=400, detail="supplier_name must not be empty")
    if request.quantity <= 0 or request.quantity > MAX_PO_QUANTITY:
        raise HTTPException(status_code=400, detail=f"quantity must be between 1 and {MAX_PO_QUANTITY}")
    # NaN and infinity pass float validation but make no sense as a price
    if not math.isfinite(request.unit_cost) or request.unit_cost < 0:
        raise HTTPException(status_code=400, detail="unit_cost must be a non-negative number")
    delivery = _parse_iso_date(request.expected_delivery_date, "expected_delivery_date")
    today = datetime.now().date()
    if delivery < today:
        raise HTTPException(status_code=400, detail="expected_delivery_date must not be in the past")
    if not any(item["id"] == request.backlog_item_id for item in backlog_items):
        raise HTTPException(status_code=404, detail="Backlog item not found")

    with po_lock:
        if any(po["backlog_item_id"] == request.backlog_item_id for po in purchase_orders):
            raise HTTPException(status_code=409, detail="This backlog item already has a purchase order")
        po = {
            "id": f"PO-{today.year}-{len(purchase_orders) + 1:04d}",
            "backlog_item_id": request.backlog_item_id,
            "supplier_name": supplier,
            "quantity": request.quantity,
            "unit_cost": round(request.unit_cost, 2),
            "expected_delivery_date": delivery.isoformat(),
            "status": "Ordered",
            "created_date": today.isoformat(),
            "notes": (request.notes or "").strip() or None,
        }
        purchase_orders.append(po)
    return po

@app.get("/api/purchase-orders/{backlog_item_id}", response_model=PurchaseOrder)
def get_purchase_order_by_backlog_item(backlog_item_id: str):
    """Get the purchase order for a backlog item"""
    po = next((po for po in purchase_orders if po["backlog_item_id"] == backlog_item_id), None)
    if po is None:
        raise HTTPException(status_code=404, detail="Purchase order not found")
    return po

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
