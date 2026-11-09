"""Pydantic request schemas (responses are serialised from the ORM via to_dict helpers)."""
from datetime import date
from decimal import Decimal
from typing import Optional
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class RegisterIn(Base):
    business_name: str = Field(min_length=2, max_length=160)
    owner_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=100)
    business_type: Optional[str] = "Retail"
    phone: Optional[str] = None
    gstin: Optional[str] = None


class LoginIn(Base):
    email: EmailStr
    password: str


class ForgotIn(Base):
    email: EmailStr


class ResetIn(Base):
    token: str
    new_password: str = Field(min_length=8, max_length=100)


class BusinessIn(Base):
    name: str = Field(min_length=2, max_length=160)
    business_type: Optional[str] = None
    gstin: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    logo_url: Optional[str] = None
    currency: str = "INR"
    timezone: str = "Asia/Kolkata"


class SettingsIn(Base):
    allow_negative_stock: bool = False
    prices_include_tax: bool = False
    gst_enabled: bool = True
    default_tax_rate: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    max_cashier_discount_pct: Decimal = Field(default=Decimal("10"), ge=0, le=100)
    credit_sales_enabled: bool = True
    invoice_prefix: str = Field(default="INV", min_length=1, max_length=10)
    safety_stock_days: int = Field(default=3, ge=0, le=60)
    review_period_days: int = Field(default=14, ge=1, le=90)
    default_lead_time_days: int = Field(default=7, ge=0, le=90)


class BranchIn(Base):
    name: str = Field(min_length=2, max_length=120)
    code: str = Field(min_length=1, max_length=20)
    address: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    manager_user_id: Optional[int] = None
    operating_hours: Optional[str] = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class EmployeeIn(Base):
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    phone: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=8, max_length=100)
    role: str
    branch_id: Optional[int] = None
    employee_code: Optional[str] = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class CategoryIn(Base):
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = None
    parent_id: Optional[int] = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class ProductIn(Base):
    name: str = Field(min_length=1, max_length=200)
    sku: str = Field(min_length=1, max_length=60)
    barcode: Optional[str] = Field(default=None, max_length=60)
    category_id: Optional[int] = None
    supplier_id: Optional[int] = None
    brand: Optional[str] = None
    description: Optional[str] = None
    image_url: Optional[str] = None
    unit: str = "pcs"
    hsn_code: Optional[str] = None
    cost_price: Decimal = Field(default=Decimal("0"), ge=0)
    selling_price: Decimal = Field(ge=0)
    tax_rate: Decimal = Field(default=Decimal("5"), ge=0, le=100)
    min_stock: int = Field(default=5, ge=0)
    reorder_qty: int = Field(default=20, ge=0)
    status: str = Field(default="active", pattern="^(active|archived)$")
    opening_stock: Optional[dict[int, int]] = None  # {branch_id: qty} recorded as opening_stock movements


class PartyIn(Base):
    """Customer or supplier."""
    name: str = Field(min_length=1, max_length=160)
    code: Optional[str] = None
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None
    gstin: Optional[str] = None
    payment_terms: Optional[str] = None
    lead_time_days: Optional[int] = Field(default=None, ge=0, le=180)
    customer_type: Optional[str] = None
    status: str = Field(default="active", pattern="^(active|inactive)$")


class AdjustIn(Base):
    branch_id: int
    product_id: int
    counted_qty: int = Field(ge=0)
    reason: str = Field(pattern="^(physical_count|damaged|expired|lost|data_correction|opening_balance)$")
    notes: Optional[str] = None


class OpeningStockIn(Base):
    branch_id: int
    product_id: int
    quantity: int = Field(gt=0)


class CartLine(Base):
    product_id: int
    quantity: int = Field(gt=0, le=10000)
    discount_pct: Decimal = Field(default=Decimal("0"), ge=0, le=100)


class PayLine(Base):
    method: str
    amount: Decimal = Field(gt=0)
    reference: Optional[str] = None


class SaleIn(Base):
    branch_id: Optional[int] = None
    customer_id: Optional[int] = None
    items: list[CartLine]
    payments: list[PayLine] = []
    idempotency_key: Optional[str] = Field(default=None, max_length=80)
    notes: Optional[str] = None


class ReturnLine(Base):
    sale_item_id: int
    quantity: int = Field(gt=0)
    restock: bool = False


class ReturnIn(Base):
    items: list[ReturnLine]
    reason: str = Field(min_length=2, max_length=300)
    refund_method: str = "cash"


class POLine(Base):
    product_id: int
    quantity: int = Field(gt=0)
    unit_cost: Optional[Decimal] = Field(default=None, ge=0)
    tax_rate: Optional[Decimal] = Field(default=None, ge=0, le=100)
    discount: Decimal = Field(default=Decimal("0"), ge=0)


class POIn(Base):
    supplier_id: int
    branch_id: int
    order_date: Optional[date] = None
    expected_date: Optional[date] = None
    notes: Optional[str] = None
    items: list[POLine]


class ReceiveLine(Base):
    po_item_id: int
    received_qty: int = Field(default=0, ge=0)
    damaged_qty: int = Field(default=0, ge=0)
    missing_qty: int = Field(default=0, ge=0)


class ReceiveIn(Base):
    items: list[ReceiveLine]
    notes: Optional[str] = None
    allow_over_receipt: bool = False


class TransferLine(Base):
    product_id: int
    quantity: int = Field(gt=0)


class TransferIn(Base):
    from_branch_id: int
    to_branch_id: int
    notes: Optional[str] = None
    items: list[TransferLine]


class TransferRecvLine(Base):
    item_id: int
    received_qty: int = Field(ge=0)


class TransferRecvIn(Base):
    items: list[TransferRecvLine]


class SupplierPayIn(Base):
    supplier_id: int
    po_id: Optional[int] = None
    amount: Decimal = Field(gt=0)
    method: str = Field(pattern="^(cash|card|upi|bank_transfer|cheque)$")
    paid_on: Optional[date] = None
    reference: Optional[str] = None
    notes: Optional[str] = None


class ExpenseIn(Base):
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    branch_id: Optional[int] = None
    description: str = Field(min_length=1, max_length=300)
    amount: Decimal = Field(gt=0)
    expense_date: Optional[date] = None
    payment_method: Optional[str] = None
    reference: Optional[str] = None
    notes: Optional[str] = None
