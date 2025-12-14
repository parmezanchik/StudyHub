from fastapi import FastAPI, Request, Depends, Form
from fastapi.responses import RedirectResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from .database import Base, engine, get_db
from .models import User, Card
from .auth import hash_password, verify_password, create_access_token, COOKIE_NAME
from .deps import get_current_user

Base.metadata.create_all(bind=engine)

app = FastAPI(title="StudyHub")
app.mount("/static", StaticFiles(directory="app/static"), name="static")
templates = Jinja2Templates(directory="app/templates")


def redirect(url: str) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=303)


@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    return templates.TemplateResponse("index.html", {"request": request, "user": user})


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return redirect("/dashboard")
    return templates.TemplateResponse("register.html", {"request": request, "error": None})


@app.post("/register")
def register(
    request: Request,
    email: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    username = username.strip()

    if db.query(User).filter((User.email == email) | (User.username == username)).first():
        return templates.TemplateResponse("register.html", {"request": request, "error": "Email або username вже зайняті."})

    user = User(email=email, username=username, hashed_password=hash_password(password))
    db.add(user)
    db.commit()

    token = create_access_token(subject=email)
    resp = redirect("/dashboard")
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if user:
        return redirect("/dashboard")
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


@app.post("/login")
def login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    email = email.strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse("login.html", {"request": request, "error": "Невірний email або пароль."})

    token = create_access_token(subject=user.email)
    resp = redirect("/dashboard")
    resp.set_cookie(COOKIE_NAME, token, httponly=True, samesite="lax")
    return resp


@app.post("/logout")
def logout():
    resp = redirect("/")
    resp.delete_cookie(COOKIE_NAME)
    return resp


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    cards = db.query(Card).filter(Card.owner_id == user.id).order_by(Card.id.desc()).all()
    return templates.TemplateResponse("dashboard.html", {"request": request, "user": user, "cards": cards})


@app.get("/cards/new", response_class=HTMLResponse)
def new_card_page(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")
    return templates.TemplateResponse(
        "card_form.html",
        {"request": request, "user": user, "mode": "create", "card": None, "error": None},
    )


@app.post("/cards/new")
def create_card(
    request: Request,
    question: str = Form(...),
    answer: str = Form(...),
    tags: str = Form(""),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    question = question.strip()
    answer = answer.strip()
    tags = tags.strip()

    if not question or not answer:
        return templates.TemplateResponse(
            "card_form.html",
            {"request": request, "user": user, "mode": "create", "card": None, "error": "Заповни question та answer."},
        )

    card = Card(question=question, answer=answer, tags=tags, owner_id=user.id)
    db.add(card)
    db.commit()
    return redirect("/dashboard")


@app.get("/cards/{card_id}/edit", response_class=HTMLResponse)
def edit_card_page(card_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    card = db.query(Card).filter(Card.id == card_id, Card.owner_id == user.id).first()
    if not card:
        return redirect("/dashboard")

    return templates.TemplateResponse(
        "card_form.html",
        {"request": request, "user": user, "mode": "edit", "card": card, "error": None},
    )


@app.post("/cards/{card_id}/edit")
def edit_card(
    card_id: int,
    request: Request,
    question: str = Form(...),
    answer: str = Form(...),
    tags: str = Form(""),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    card = db.query(Card).filter(Card.id == card_id, Card.owner_id == user.id).first()
    if not card:
        return redirect("/dashboard")

    question = question.strip()
    answer = answer.strip()
    tags = tags.strip()

    if not question or not answer:
        return templates.TemplateResponse(
            "card_form.html",
            {"request": request, "user": user, "mode": "edit", "card": card, "error": "Заповни question та answer."},
        )

    card.question = question
    card.answer = answer
    card.tags = tags
    db.commit()
    return redirect("/dashboard")


@app.post("/cards/{card_id}/delete")
def delete_card(card_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return redirect("/login")

    card = db.query(Card).filter(Card.id == card_id, Card.owner_id == user.id).first()
    if card:
        db.delete(card)
        db.commit()
    return redirect("/dashboard")
