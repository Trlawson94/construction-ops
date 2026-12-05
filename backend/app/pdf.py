"""Presentable one-page/multi-page PDF. AcroForm fields added on a dedicated acceptance page."""
from io import BytesIO
from datetime import datetime, timedelta, timezone
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import letter
from reportlab.lib.utils import simpleSplit

NAVY = HexColor('#17324d'); MUTED = HexColor('#536779')

def create_pdf(project, quote, kind='quote', vendor_name=''):
    buf = BytesIO(); c = canvas.Canvas(buf, pagesize=letter)
    c.setTitle(f'{kind.title()} {quote.quote_number}')
    width, height = letter; x = 48; y = 735
    def header(title):
        nonlocal y
        c.setFillColor(NAVY); c.rect(0, height - 115, width, 115, fill=1, stroke=0)
        c.setFillColorRGB(1,1,1); c.setFont('Helvetica-Bold', 22); c.drawString(x, height - 65, title)
        c.setFont('Helvetica', 10); c.drawString(x, height - 88, 'CONSTRUCTION ESTIMATE  |  DRAFT DOCUMENT')
        c.setFillColor(NAVY); y = height - 145
    def line(text, size=10, space=17, color=NAVY):
        nonlocal y
        c.setFont('Helvetica', size); c.setFillColor(color)
        for segment in simpleSplit(str(text), 'Helvetica', size, width - 2*x):
            if y < 74: c.showPage(); y = 740
            c.drawString(x, y, segment); y -= space
    header({'quote':'CLIENT QUOTE','invoice':'PRO FORMA INVOICE','rfq':'VENDOR REQUEST FOR QUOTE'}.get(kind,'DOCUMENT'))
    line(f'Quote: {quote.quote_number}     Project: {project.name}')
    line(f'Prepared for: {project.client_name}     Site: {project.site_address}')
    line(f'Status: {quote.status.upper()}     Generated: {datetime.now(timezone.utc).date()}')
    if kind == 'rfq':
        line(f'Intended supplier: {vendor_name or 'Supplier to be confirmed'}')
    line('Scope of work', 12, 23)
    line(quote.scope_notes or '(scope pending)', 10, 17, MUTED)
    if quote.custom_values:
        y -= 8; line('PROJECT-SPECIFIC DETAILS', 12, 23)
        for field_key, field_value in quote.custom_values.items():
            line(f"{field_key.replace('_', ' ').title()}: {field_value}")
    y -= 12; line('ITEMIZED ESTIMATE', 12, 23)
    for item in quote.pricing.get('lines', []):
        if kind == 'rfq':
            required = item['quantity'] * (1 + item.get('waste_pct', 0) / 100)
            line(f"{item['description']} | Requested: {required:,.2f} {item['unit']}")
        else:
            line(f"{item['description']} | {item['quantity']} {item['unit']} | ${item['extended_total']:,.2f}")
    if kind == 'rfq':
        y -= 14; line('Supplier: please return itemized unit pricing, lead times, availability and freight terms.', 10, 18, MUTED)
        c.save(); return buf.getvalue()
    y -= 12
    for label, key in [('Materials','materials'), ('Labor','labor'), ('Equipment','equipment'),
                       ('Subcontractors','subcontract'), ('Overhead','overhead'),
                       ('Contingency','contingency'), ('Profit/markup','profit'), ('Estimated tax','tax')]:
        line(f"{label}: ${quote.pricing.get(key, 0):,.2f}")
    y -= 6; line(f"ESTIMATED TOTAL: ${quote.pricing.get('total',0):,.2f}", 14, 23)
    line('Estimate subject to site verification, material availability and final contract approval.', 9, 14, MUTED)
    if kind == 'quote':
        c.showPage(); header('CLIENT ACCEPTANCE')
        line(f'Quote {quote.quote_number} — {project.name}', 12, 28)
        line('By signing, I acknowledge receipt of this quote. Contract formation and payment terms', 10)
        line('remain subject to a separately executed agreement and applicable law.', 10, 24)
        line('Client name', 11, 22)
        c.acroForm.textfield(name='client_name', tooltip='Client name', x=x, y=y-12,
                             width=340, height=24, borderStyle='underlined', forceBorder=True)
        y -= 56; line('Client signature (type name)', 11, 22)
        c.acroForm.textfield(name='client_signature', tooltip='Typed acknowledgment, not verified e-signature',
                             x=x, y=y-12, width=340, height=24, borderStyle='underlined', forceBorder=True)
        y -= 56; line('Date (YYYY-MM-DD)', 11, 22)
        c.acroForm.textfield(name='client_date', tooltip='Date', x=x, y=y-12, width=170, height=24,
                             borderStyle='underlined', forceBorder=True)
        y -= 65; line('NOTE: PDF form fields are not a compliant electronic-signature workflow.', 9, 16, MUTED)
    c.save(); return buf.getvalue()
