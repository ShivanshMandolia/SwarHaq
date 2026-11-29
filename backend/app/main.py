from fastapi import Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from . import domain
from .auth import COOKIE_SECURE, create_session, current_user, public_user, token_hash, verify_password
from .capabilities import capabilities
from .database import get_db
from .models import Session as LoginSession, User

app = FastAPI(title='SwarHaq', version='0.1.0')

@app.middleware('http')
async def origin_guard(request: Request, call_next):
    # SameSite cookies plus origin enforcement protect browser write requests.
    origin = request.headers.get('origin')
    host = request.headers.get('x-forwarded-host', request.headers.get('host', ''))
    if request.method not in ('GET', 'HEAD', 'OPTIONS') and origin:
        from urllib.parse import urlparse
        if urlparse(origin).netloc != host:
            return Response('Cross-origin write rejected', status_code=403)
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response

class Login(BaseModel):
    email: str = Field(max_length=120)
    password: str = Field(max_length=128)

@app.get('/health')
def health(db: Session = Depends(get_db)):
    db.execute(text('SELECT 1'))
    return {'status': 'ok'}

@app.post('/auth/login')
def login(data: Login, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == data.email.lower()))
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(401, 'Email or password is incorrect.')
    response.set_cookie('swarhaq_session', create_session(db, user), httponly=True, secure=COOKIE_SECURE, samesite='strict', max_age=43200, path='/')
    return public_user(user)

@app.post('/auth/logout')
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    session = db.get(LoginSession, token_hash(request.cookies.get('swarhaq_session', '')))
    if session:
        db.delete(session)
        db.commit()
    response.delete_cookie('swarhaq_session', path='/')
    return {'ok': True}

@app.get('/auth/me')
def me(actor=Depends(current_user)):
    return public_user(actor)

@app.get('/capabilities')
def feature_status():
    return capabilities()

@app.get('/dashboard')
def read_dashboard(actor=Depends(current_user), db: Session = Depends(get_db)):
    return domain.dashboard(db, actor)

@app.get('/batches')
def batches(actor=Depends(current_user), db: Session = Depends(get_db)):
    return [domain.batch_view(db, b) for b in domain.visible_batches(db, actor)]

@app.get('/batches/{batch_id}')
def batch_detail(batch_id: str, actor=Depends(current_user), db: Session = Depends(get_db)):
    return domain.batch_view(db, domain.get_batch(db, actor, batch_id))
