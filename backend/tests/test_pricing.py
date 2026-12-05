from app.pricing import calculate

def test_quote_totals():
    p=calculate([{'description':'Framing','quantity':10,'unit_cost':5,'waste_pct':10,
                  'labor_hours':2,'labor_rate':30,'equipment_cost':5,'subcontract_cost':0}],
                tax_rate=0.1, overhead_pct=10, profit_pct=20, contingency_pct=0)
    assert p['materials']==55
    assert p['labor']==60
    assert p['direct_cost']==120
    assert p['tax']==5.5
    assert p['total']==161.5

def test_reject_negative():
    import pytest
    with pytest.raises(ValueError):calculate([{'quantity':-1}])
