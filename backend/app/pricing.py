"""Deterministic, auditable quote engine. All numbers are USD; totals rounded at boundaries."""
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

D = lambda v: Decimal(str(v))
def money(v): return float(D(v).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))

def calculate(lines: list[dict[str, Any]], tax_rate: float = 0.0825, overhead_pct: float = 10, profit_pct: float = 15, contingency_pct: float = 5) -> dict:
    """Each line: quantity, unit_cost, waste_pct, labor_hours, labor_rate, equipment_cost, subcontract_cost.
    Overhead/profit are applied to direct costs as separate add-ons, NOT margin-on-sales.
    Only material subtotal is taxed by default; confirm jurisdiction before production use.
    """
    if not 0 <= tax_rate <= 1 or any(not 0 <= D(v) <= 100 for v in (overhead_pct, profit_pct, contingency_pct)):
        raise ValueError('Invalid pricing percentages')
    details = []
    mat = labor = equipment = subcontract = Decimal('0')
    for idx, line in enumerate(lines):
        qty = D(line.get('quantity', 0)); cost = D(line.get('unit_cost', 0))
        waste = D(line.get('waste_pct', 0)); hours = D(line.get('labor_hours', 0)); rate = D(line.get('labor_rate', 0))
        equip = D(line.get('equipment_cost', 0)); sub = D(line.get('subcontract_cost', 0))
        if min(qty, cost, waste, hours, rate, equip, sub) < 0 or waste > 100:
            raise ValueError(f'Negative value or waste > 100 on line {idx + 1}')
        material_cost = qty * cost * (1 + waste / 100)
        labor_cost = hours * rate
        mat += material_cost; labor += labor_cost; equipment += equip; subcontract += sub
        details.append({**line, 'material_total': money(material_cost), 'labor_total': money(labor_cost),
                        'extended_total': money(material_cost + labor_cost + equip + sub)})
    direct = mat + labor + equipment + subcontract
    overhead = direct * D(overhead_pct) / 100
    contingency = direct * D(contingency_pct) / 100
    profit = direct * D(profit_pct) / 100
    tax = mat * D(tax_rate)
    total = direct + overhead + contingency + profit + tax
    return {'lines': details, 'materials': money(mat), 'labor': money(labor), 'equipment': money(equipment),
            'subcontract': money(subcontract), 'direct_cost': money(direct), 'overhead': money(overhead),
            'contingency': money(contingency), 'profit': money(profit), 'tax': money(tax),
            'total': money(total), 'tax_rate': tax_rate, 'overhead_pct': overhead_pct,
            'profit_pct': profit_pct, 'contingency_pct': contingency_pct,
            'pricing_note': 'Estimate only. Tax and contract terms require jurisdiction-specific review.'}
