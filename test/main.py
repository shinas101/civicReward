from fastapi import FastAPI, UploadFile, Form, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi import Request
from starlette.middleware.sessions import SessionMiddleware
import shutil
import os
import uuid
from datetime import datetime

app = FastAPI()

# Enable CORS for frontend (adjust if needed)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5501"],  # frontend running from VSCode Live Server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Add session middleware
app.add_middleware(SessionMiddleware, secret_key="super-secret-session-key")

# Serve uploaded files
if not os.path.exists("uploads"):
    os.makedirs("uploads")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# --- In-memory storage ---
users = {
    "user1": {"id": "u1", "password": "pass1", "balance": 0},
    "admin": {"id": "admin1", "password": "adminpass", "balance": 0}
}
submissions = []  # list of dicts


# --- Helpers ---
def get_current_user(request: Request):
    user_id = request.session.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="Not logged in")
    return user_id


# --- Auth Routes ---
@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    if username not in users or users[username]["password"] != password:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    request.session["user_id"] = username
    return {"message": "Login successful", "username": username}


@app.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return {"message": "Logged out"}


# --- Upload Issue ---
@app.post("/upload")
async def upload_image(
    request: Request,
    file: UploadFile,
    description: str = Form(...),
    latitude: float = Form(...),
    longitude: float = Form(...)
):
    user_id = get_current_user(request)

    # Save image file
    file_ext = file.filename.split(".")[-1]
    unique_name = f"{uuid.uuid4()}.{file_ext}"
    file_path = os.path.join("uploads", unique_name)

    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)

    # Store submission
    entry = {
        "id": str(uuid.uuid4()),
        "user_id": user_id,
        "url": f"http://127.0.0.1:8000/uploads/{unique_name}",
        "description": description,
        "latitude": latitude,
        "longitude": longitude,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    submissions.append(entry)

    # Reward user
    users[user_id]["balance"] += 1

    return {"message": "Upload successful", "entry": entry}


# --- Get My Submissions ---
@app.get("/my_submissions")
async def get_my_submissions(request: Request):
    user_id = get_current_user(request)
    user_subs = [s for s in submissions if s["user_id"] == user_id]
    return user_subs


# --- Get My Reward Balance ---
@app.get("/my_balance")
async def get_my_balance(request: Request):
    user_id = get_current_user(request)
    return {"balance": users[user_id]["balance"]}

