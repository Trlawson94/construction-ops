from datetime import datetime
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .config import settings
from .db import Base, engine, get_db
from . import models as m
from .schemas import Login, ProjectIn, FieldIn, QuoteIn, StockIn, RfqIn, NoteIn
from .auth import create_token, password_hash, project_role, staff_user, accessible_projects, inventory_scope, organization_id
from .team import router as team_router, user_profile
from .pricing import calculate
from .pdf import create_pdf

app = FastAPI(title='Construction Quote API', version='0.1.0')
app.include_router(team_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.on_event('startup')
def bootstrap():
    # MVP only: use Alembic migrations for production deployments.
    Base.metadata.create_all(engine)
    if settings.seed_demo:
        with next(get_db()) as db:
            if not db.query(m.User).filter_by(email='pm@example.com').first():
                user = m.User(email='pm@example.com', display_name='Demo PM', role='admin',
                              password_hash=password_hash.hash('DemoPass123!'))
                db.add(user); db.commit()

@app.get('/health')
def health(): return {'status':'ok'}

@app.post('/auth/login')
def login(body: Login, db: Session = Depends(get_db)):
    user = db.query(m.User).filter_by(email=body.email.lower()).first()
    if not user or not password_hash.verify(body.password, user.password_hash):
        raise HTTPException(401, 'Incorrect credentials')
    return {'access_token': create_token(user), 'token_type': 'bearer', 'user': user_profile(user)}

@app.get('/projects')
def projects(db: Session = Depends(get_db), user: m.User = Depends(staff_user)):
    items = accessible_projects(db, user).order_by(m.Project.id.desc()).all()
    return [{'id':p.id, 'name':p.name, 'client_name':p.client_name, 'site_address':p.site_address} for p in items]

@app.post('/projects')
def new_project(body: ProjectIn, db: Session = Depends(get_db), user: m.User = Depends(staff_user)):
    if user.role not in ('admin','pm'): raise HTTPException(403, 'Only PMs may create projects')
    p=m.Project(**body.model_dump(), created_by=user.id); db.add(p); db.flush()
    db.add(m.ProjectMember(project_id=p.id, user_id=user.id, role='pm')); db.commit(); db.refresh(p)
    return {'id':p.id, **body.model_dump()}

@app.get('/projects/{pid}')
def project_details(pid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    p=project_role(db,pid,user)
    return {'id':p.id,'name':p.name,'client_name':p.client_name,'client_email':p.client_email,
            'site_address':p.site_address,'description':p.description}

@app.get('/projects/{pid}/fields')
def fields(pid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user)
    return [{'id':x.id,'key':x.key,'label':x.label,'field_type':x.field_type,'required':x.required}
            for x in db.query(m.CustomField).filter_by(project_id=pid).all()]

@app.post('/projects/{pid}/fields')
def add_field(pid: int, body: FieldIn, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user,manage=True)
    if db.query(m.CustomField).filter_by(project_id=pid,key=body.key).first(): raise HTTPException(409,'Field already exists')
    field=m.CustomField(project_id=pid,**body.model_dump());db.add(field);db.commit();db.refresh(field)
    return {'id':field.id,**body.model_dump()}

@app.get('/inventory')
def inventory(db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    return [{'id':i.id,'sku':i.sku,'name':i.name,'unit':i.unit,'unit_cost':float(i.unit_cost),
             'quantity_on_hand':float(i.quantity_on_hand),'reorder_point':float(i.reorder_point)}
             for i in inventory_scope(db, user).order_by('name').all()]

@app.post('/inventory')
def add_inventory(body: StockIn, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    if user.role not in ('admin','pm'): raise HTTPException(403,'PM permission required')
    org_id = organization_id(db, user)
    if inventory_scope(db, user).filter_by(sku=body.sku).first():
        raise HTTPException(409, 'SKU already exists')
    if org_id is None:
        item = m.InventoryItem(**body.model_dump())
    else:
        item = m.OrganizationInventoryItem(organization_id=org_id, **body.model_dump())
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'SKU already exists')
    return {'id': item.id}

def validate_custom_fields(db, pid, values):
    for f in db.query(m.CustomField).filter_by(project_id=pid):
        value=values.get(f.key)
        if f.required and (value is None or value == ''):raise HTTPException(422,f'Missing field: {f.label}')
        if value is not None and ((f.field_type=='number' and (isinstance(value,bool) or not isinstance(value,(int,float)))) or
                                  (f.field_type=='boolean' and not isinstance(value,bool)) or
                                  (f.field_type=='text' and not isinstance(value,str))):
            raise HTTPException(422,f'Invalid field type: {f.key}')

def make_pricing(body):
    try: return calculate([x.model_dump() for x in body.line_items],body.tax_rate,body.overhead_pct,body.profit_pct,body.contingency_pct)
    except ValueError as exc: raise HTTPException(422,str(exc))

@app.post('/pricing/preview')
def preview(body: QuoteIn, user: m.User=Depends(staff_user)):
    return make_pricing(body)

@app.get('/projects/{pid}/quotes')
def list_quotes(pid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user)
    return [{'id':q.id,'quote_number':q.quote_number,'status':q.status,'pricing':q.pricing}
            for q in db.query(m.Quote).filter_by(project_id=pid).order_by(m.Quote.id.desc()).all()]

@app.post('/projects/{pid}/quotes')
def add_quote(pid: int, body: QuoteIn, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user,edit=True);validate_custom_fields(db,pid,body.custom_values)
    for li in body.line_items:
        if li.inventory_item_id and not inventory_scope(db, user).filter_by(id=li.inventory_item_id).first():
            raise HTTPException(422, f'Inventory item {li.inventory_item_id} not found')
    pricing=make_pricing(body)
    q=m.Quote(project_id=pid,quote_number=f'Q-{datetime.utcnow():%Y%m%d}-{__import__("secrets").token_hex(3).upper()}',
              scope_notes=body.scope_notes,line_items=[x.model_dump() for x in body.line_items],
              custom_values=body.custom_values,pricing=pricing)
    db.add(q);db.commit();db.refresh(q)
    return {'id':q.id,'quote_number':q.quote_number,'pricing':pricing,'status':q.status}

@app.get('/quotes/{qid}')
def get_quote(qid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    q=db.get(m.Quote,qid)
    if not q: raise HTTPException(404,'Quote not found')
    project_role(db,q.project_id,user)
    return {'id':q.id,'project_id':q.project_id,'quote_number':q.quote_number,'status':q.status,
            'scope_notes':q.scope_notes,'line_items':q.line_items,'custom_values':q.custom_values,'pricing':q.pricing}

@app.get('/quotes/{qid}/materials')
def material_takeoff(qid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    q=db.get(m.Quote,qid)
    if not q:raise HTTPException(404,'Quote not found')
    project_role(db,q.project_id,user)
    output=[]
    for line in q.line_items:
        qty=line['quantity']*(1+line.get('waste_pct',0)/100)
        item=inventory_scope(db, user).filter_by(id=line['inventory_item_id']).first() if line.get('inventory_item_id') else None
        output.append({'description':line['description'],'inventory_item_id':line.get('inventory_item_id'),
                       'sku':item.sku if item else None,'unit':line['unit'],'required_quantity':round(qty,4),
                       'on_hand':float(item.quantity_on_hand) if item else None,
                       'shortage':round(max(0,qty-float(item.quantity_on_hand)),4) if item else None,
                       'estimated_material_cost':round(qty*line['unit_cost'],2)})
    return {'quote_id':qid,'items':output,'note':'Takeoff is informational. No inventory has been reserved or deducted.'}

@app.get('/quotes/{qid}/documents/{kind}')
def document(qid: int, kind: str, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    if kind not in ('quote','invoice'):raise HTTPException(404,'Unknown document')
    q=db.get(m.Quote,qid)
    if not q:raise HTTPException(404,'Quote not found')
    p=project_role(db,q.project_id,user)
    data=create_pdf(p,q,kind)
    return Response(data,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="{q.quote_number}-{kind}.pdf"'})

@app.post('/projects/{pid}/rfqs')
def create_rfq(pid: int, body: RfqIn, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user,edit=True)
    q=db.get(m.Quote,body.quote_id)
    if not q or q.project_id!=pid:raise HTTPException(422,'Quote does not belong to project')
    rfq=m.VendorRFQ(project_id=pid,quote_id=q.id,vendor_name=body.vendor_name,
                    vendor_email=body.vendor_email,items=q.line_items)
    db.add(rfq);db.commit();db.refresh(rfq)
    return {'id':rfq.id,'status':rfq.status,'vendor_name':rfq.vendor_name,'items':rfq.items}

@app.get('/projects/{pid}/rfqs')
def list_rfqs(pid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user)
    return [{'id':r.id,'quote_id':r.quote_id,'vendor_name':r.vendor_name,'vendor_email':r.vendor_email,
             'status':r.status,'items':r.items} for r in db.query(m.VendorRFQ).filter_by(project_id=pid).all()]

@app.get('/rfqs/{rid}/pdf')
def rfq_pdf(rid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    rfq=db.get(m.VendorRFQ,rid)
    if not rfq:raise HTTPException(404,'RFQ not found')
    p=project_role(db,rfq.project_id,user)
    q=db.get(m.Quote,rfq.quote_id)
    data=create_pdf(p,q,'rfq',vendor_name=rfq.vendor_name)
    return Response(data,media_type='application/pdf',headers={'Content-Disposition':f'attachment; filename="RFQ-{rid}.pdf"'})

@app.get('/projects/{pid}/context')
def notes(pid: int, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user)
    return [{'id':n.id,'category':n.category,'content':n.content,'created_at':n.created_at.isoformat()}
            for n in db.query(m.ContextNote).filter_by(project_id=pid).order_by(m.ContextNote.id.desc()).limit(100)]

@app.post('/projects/{pid}/context')
def add_note(pid: int, body: NoteIn, db: Session=Depends(get_db), user: m.User=Depends(staff_user)):
    project_role(db,pid,user,edit=True)
    n=m.ContextNote(project_id=pid,author_id=user.id,**body.model_dump());db.add(n);db.commit();return {'id':n.id}
