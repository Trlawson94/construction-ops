from typing import Literal
from pydantic import BaseModel, ConfigDict, Field

class Login(BaseModel):
    email: str
    password: str

class ProjectIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    client_name: str = Field(min_length=1)
    client_email: str | None = None
    site_address: str = ''
    description: str = ''

class FieldIn(BaseModel):
    key: str = Field(pattern=r'^[a-z][a-z0-9_]{0,79}$')
    label: str
    field_type: Literal['text','number','boolean'] = 'text'
    required: bool = False

class QuoteLine(BaseModel):
    description: str = Field(min_length=1)
    inventory_item_id: int | None = None
    unit: str = 'each'
    length_ft: float = Field(ge=0, default=0)
    width_ft: float = Field(ge=0, default=0)
    coverage_sqft_per_unit: float = Field(ge=0, default=0)
    quantity: float = Field(ge=0, default=1)
    unit_cost: float = Field(ge=0, default=0)
    waste_pct: float = Field(ge=0, le=100, default=0)
    labor_hours: float = Field(ge=0, default=0)
    labor_rate: float = Field(ge=0, default=0)
    equipment_cost: float = Field(ge=0, default=0)
    subcontract_cost: float = Field(ge=0, default=0)

class QuoteIn(BaseModel):
    scope_notes: str = ''
    line_items: list[QuoteLine] = Field(min_length=1)
    custom_values: dict = Field(default_factory=dict)
    overhead_pct: float = Field(ge=0, le=100, default=10)
    profit_pct: float = Field(ge=0, le=100, default=15)
    contingency_pct: float = Field(ge=0, le=100, default=5)
    tax_rate: float = Field(ge=0, le=1, default=0.0825)

class StockIn(BaseModel):
    sku: str
    name: str
    unit: str = 'each'
    unit_cost: float = Field(ge=0)
    quantity_on_hand: float = Field(ge=0, default=0)
    reorder_point: float = Field(ge=0, default=0)

class RfqIn(BaseModel):
    quote_id: int
    vendor_name: str
    vendor_email: str | None = None

class NoteIn(BaseModel):
    category: str = 'general'
    content: str = Field(min_length=1)
