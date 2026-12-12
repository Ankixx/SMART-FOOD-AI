import sys,json
from pathlib import Path
sys.path[:0]=[str(Path('backend').resolve()),str(Path('backend/tests').resolve())]
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient
from app.db.session import engine,get_db
from app.main import create_app
from test_support import test_customer_submission_review_and_notification_history,test_report_preview_pdf_and_permissions,customer,staff

def registration(client,session):
 customer(client,8)
 _,headers=staff(client,session)
 r=client.get('/api/v1/admin/customers?q=user8',headers=headers)
 assert r.status_code==200,r.text
 assert 'user8' in r.text,r.text

def integration(client,session):
 owner=customer(client,7)
 _,headers=staff(client,session)
 r=client.post('/api/v1/reports',headers=owner,json={'product_name':'Synthetic demo oats','analysis_payload':{'ingredients_text':'Oats'}})
 assert r.status_code==201,r.text
 url='/api/v1/admin/support/reports/'+r.json()['id']
 assert client.get(url,headers=headers).status_code==200
 assert client.get(url+'/pdf',headers=headers).content.startswith(b'%PDF')
 assert any(n['title']=='Report available' for n in client.get('/api/v1/notifications',headers=owner).json()['items'])
 r=client.post('/api/v1/complaints',headers=owner,json={'category':'quality_issue','description':'Synthetic verification: seal damaged','product_name':'Synthetic demo oats'})
 assert r.status_code==201,r.text
 url='/api/v1/admin/support/complaints/'+r.json()['id']
 current=client.get(url,headers=headers)
 assert current.status_code==200,current.text
 r=client.patch(url,headers=headers,json={'expected_updated':current.json()['updated'],'status':'Under review','note':'Synthetic verification'})
 assert r.status_code==200,r.text
 assert client.get('/api/v1/notifications',headers=owner).json()['total']>=2

for check in [registration,integration]:
 with engine.connect() as connection:
  transaction=connection.begin()
  session=Session(bind=connection,join_transaction_mode='create_savepoint',expire_on_commit=False)
  app=create_app()
  def database():yield session
  app.dependency_overrides[get_db]=database
  try:
   with TestClient(app) as client:check(client,session)
   print(json.dumps({'workflow':check.__name__,'status':'passed','database':'PostgreSQL','persistence':'rolled back'}),flush=True)
  finally:
   session.close();transaction.rollback()

