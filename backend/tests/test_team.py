from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import create_token
from app.db import Base, get_db
from app.main import app
from app.models import ProjectMember, User


@pytest.fixture
def setup(tmp_path):
    engine = create_engine(f'sqlite:///{tmp_path / "test.db"}')
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)

    def database():
        with session() as db:
            yield db

    app.dependency_overrides[get_db] = database
    try:
        yield TestClient(app), session
    finally:
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def headers(user):
    return {'Authorization': f'Bearer {create_token(user)}'}


def make_user(session, name, role):
    with session() as db:
        user = User(display_name=name, email=f'{name}@example.com', role=role, password_hash='unused')
        db.add(user)
        db.commit()
        return headers(user)


def make_account(client, parent, name):
    body = {'display_name': name, 'email': f'{name}@example.com', 'password': 'LongPassword123!'}
    response = client.post('/organization/accounts', headers=parent, json=body)
    assert response.status_code == 201, response.text
    login = client.post('/auth/login', json=body)
    assert login.status_code == 200
    assert login.json()['user'] == response.json()
    return {'Authorization': f'Bearer {login.json()["access_token"]}'}, response.json()['id']


def make_project(client, pm, name):
    response = client.post('/projects', headers=pm, json={'name': name, 'client_name': 'Client'})
    assert response.status_code == 200, response.text
    return response.json()['id']


def test_hierarchy_review_and_organization_boundaries(setup):
    client, session = setup
    org = make_user(session, 'OrgOne', 'org_admin')
    outsider_org = make_user(session, 'OrgTwo', 'org_admin')
    legacy_admin = make_user(session, 'LegacyAdmin', 'admin')
    pm, pm_id = make_account(client, org, 'pm1')
    reviewer, reviewer_id = make_account(client, org, 'pm2')
    outsider, outsider_id = make_account(client, outsider_org, 'pm3')
    hand, hand_id = make_account(client, pm, 'hand1')
    peer, peer_id = make_account(client, pm, 'hand2')
    project = make_project(client, pm, 'Site One')
    other_project = make_project(client, outsider, 'Site Two')
    assert client.get('/auth/me', headers=hand).json()['role'] == 'field_hand'
    chart = {item['id']: item for item in client.get('/organization/chart', headers=org).json()}
    assert chart[hand_id]['parent_id'] == pm_id
    assert chart[pm_id]['parent_id'] in chart
    assert outsider_id not in chart
    pm_chart = {item['id'] for item in client.get('/organization/chart', headers=pm).json()}
    assert hand_id in pm_chart and reviewer_id not in pm_chart
    hand_chart = client.get('/organization/chart', headers=hand).json()
    assert {item['id'] for item in hand_chart} == {hand_id, pm_id, chart[pm_id]['parent_id']}
    assert peer_id not in {item['id'] for item in hand_chart}
    assert all('email' not in item for item in hand_chart)
    assert client.post('/organization/accounts', headers=hand, json={
        'display_name': 'New', 'email': 'new@example.com', 'password': 'LongPassword123!',
    }).status_code == 403
    assert client.get('/projects', headers=hand).status_code == 403
    assert client.get('/inventory', headers=hand).status_code == 403
    assert client.get(f'/projects/{project}', headers=legacy_admin).status_code == 404
    assert client.get(f'/projects/{other_project}', headers=pm).status_code == 404
    assert client.get('/field/projects', headers=hand).json() == [{'id': project, 'name': 'Site One'}]

    assert client.put(f'/organization/projects/{project}/managers/{outsider_id}', headers=org).status_code == 404
    assignment = f'/organization/projects/{project}/managers/{reviewer_id}'
    assert client.put(assignment, headers=org).status_code == 200
    assert client.put(assignment, headers=org).status_code == 200
    assert client.get('/organization/projects', headers=org).json()[0]['manager_ids'] == [pm_id, reviewer_id]

    image = BytesIO()
    Image.new('RGB', (20, 20)).save(image, 'PNG')

    def submit(pid, payload):
        return client.post('/field/submissions', headers=hand, data={
            'project_id': pid, 'summary': 'Framing completed',
        }, files=[('images', ('site.png', payload, 'image/png'))])

    assert submit(other_project, image.getvalue()).status_code == 404
    assert submit(project, b'not an image').status_code == 422
    assert client.get('/field/submissions', headers=pm).json() == []
    submission = submit(project, image.getvalue())
    assert submission.status_code == 201, submission.text
    submission_id = submission.json()['id']
    queue = client.get('/field/submissions', headers=reviewer).json()
    assert len(queue) == 1 and queue[0]['status'] == 'pending'
    assert client.get('/field/submissions', headers=outsider).json() == []
    assert client.get('/field/submissions', headers=peer).json() == []
    path = f'/field/submissions/{submission_id}'
    photo = f'{path}/images/{queue[0]["image_ids"][0]}'
    assert client.get(photo, headers=reviewer).headers['content-type'] == 'image/jpeg'
    assert client.get(photo, headers=hand).status_code == 200
    assert client.get(photo, headers=peer).status_code == 404
    assert client.patch(path, headers=hand, json={'status': 'approved'}).status_code == 403
    assert client.patch(path, headers=outsider, json={'status': 'approved'}).status_code == 404
    assert client.patch(path, headers=reviewer, json={'status': 'approved'}).status_code == 200
    assert client.patch(path, headers=pm, json={'status': 'rejected'}).status_code == 409
    assert client.get('/field/submissions', headers=hand).json()[0]['status'] == 'approved'
    assert client.get('/organization/reporting', headers=org).json() == {
        'project_count': 1, 'quote_count': 0,
        'members': {'pm': 2, 'field_hand': 2}, 'submissions': {'approved': 1},
    }
    assert client.get('/organization/reporting', headers=pm).status_code == 403

    # A stale or incorrectly imported membership cannot bridge tenant boundaries.
    with session() as db:
        db.add(ProjectMember(project_id=project, user_id=outsider_id, role='pm'))
        db.commit()
    assert client.get(f'/projects/{project}', headers=outsider).status_code == 404
    assert client.get(photo, headers=outsider).status_code == 404


def test_inventory_sku_and_takeoff_are_organization_scoped(setup):
    client, session = setup
    admin1 = make_user(session, 'OrgOne', 'org_admin')
    admin2 = make_user(session, 'OrgTwo', 'org_admin')
    pm1, _ = make_account(client, admin1, 'pm1')
    pm2, _ = make_account(client, admin2, 'pm2')
    project = make_project(client, pm1, 'Site One')
    stock = {'sku': 'SHARED-SKU', 'name': 'Boards', 'unit_cost': 5, 'quantity_on_hand': 8}
    first = client.post('/inventory', headers=pm1, json=stock)
    assert first.status_code == 200, first.text
    item_id = first.json()['id']
    assert client.get('/inventory', headers=pm2).json() == []
    assert client.post('/inventory', headers=pm2, json={**stock, 'quantity_on_hand': 2}).status_code == 200
    quote = client.post(f'/projects/{project}/quotes', headers=pm1, json={
        'line_items': [{'description': 'Boards', 'inventory_item_id': item_id, 'quantity': 3, 'unit_cost': 5}],
    })
    assert quote.status_code == 200, quote.text
    takeoff = client.get(f'/quotes/{quote.json()["id"]}/materials', headers=pm1)
    assert takeoff.json()['items'][0]['on_hand'] == 8
