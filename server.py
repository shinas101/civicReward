import os
import json
import uuid
from fastapi import FastAPI, File, UploadFile, Form, Request, Body
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from passlib.hash import bcrypt
from datetime import datetime

app = FastAPI()

# Files for storage
USERS_FILE = "users.json"
META_FILE = "submissions.json"
UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Session storage
sessions = {}

# CORS for frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5500"],  # ✅ allow your frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)



# Serve static files (frontend)
# app.mount("/", StaticFiles(directory="static", html=True), name="static")


def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f:
            return json.load(f)
    return {}


def save_users(users):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f, indent=4)


def load_submissions():
    if os.path.exists(META_FILE):
        with open(META_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []


def save_submissions(data):
    with open(META_FILE, "w") as f:
        json.dump(data, f, indent=4)


def get_current_user(request: Request):
    session_id = request.cookies.get("session_id")
    if session_id and session_id in sessions:
        return sessions[session_id]
    return None


@app.post("/register")
async def register(username: str = Form(...), password: str = Form(...)):
    users = load_users()
    if username in users:
        return JSONResponse(status_code=400, content={"message": "User already exists"})
    user_id = str(uuid.uuid4())
    users[username] = {
        "id": user_id,
        "password": bcrypt.hash(password),
        "reward_balance": 0
    }
    save_users(users)
    return {"message": "User registered successfully", "id": user_id}


@app.post("/login")
async def login(username: str = Form(...), password: str = Form(...)):
    users = load_users()
    if username not in users or not bcrypt.verify(password, users[username]["password"]):
        return JSONResponse(status_code=401, content={"message": "Invalid credentials"})
    session_id = str(uuid.uuid4())
    sessions[session_id] = {"id": users[username]["account_id"], "username": username}
    response = JSONResponse(content={"message": "Login successful"})
    response.set_cookie(key="session_id", value=session_id, httponly=True)
    return response


@app.post("/logout")
async def logout(request: Request):
    session_id = request.cookies.get("session_id")
    if session_id in sessions:
        sessions.pop(session_id)
    response = JSONResponse(content={"message": "Logged out"})
    response.delete_cookie("session_id")
    return response


@app.post("/upload-image/")
async def upload_image(
    request: Request,
    file: UploadFile = File(...),
    latitude: float = Form(...),
    longitude: float = Form(...),
    description: str = Form(...),
    category: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized"})

    file_id = str(uuid.uuid4())
    file_path = os.path.join(UPLOAD_DIR, f"{file_id}_{file.filename}")

    with open(file_path, "wb") as buffer:
        buffer.write(await file.read())

    # Update submissions
    submissions = load_submissions()
    entry = {
        "id": file_id,
        "filename": file.filename,
        "url": f"/{file_path}",
        "latitude": latitude,
        "longitude": longitude,
        "description": description,
        "category": category,
        "status": "Submitted",
        "timestamp": datetime.utcnow().isoformat(),
        "uploaded_by": user["username"],
        "account_id": user["id"],
        "reward": 10
    }
    submissions.append(entry)
    save_submissions(submissions)

    # Reward system
    users = load_users()
    users[user["username"]]["reward_balance"] = users[user["username"]].get("reward_balance", 0) + 10
    save_users(users)

    return {
        "message": "Upload successful",
        "url": entry["url"],
        "reward_balance": users[user["username"]]["reward_balance"]
    }


@app.get("/my-submissions")
async def get_my_submissions(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized"})

    submissions = load_submissions()
    return [entry for entry in submissions if entry["account_id"] == user["id"]]


@app.get("/me")
async def get_me(request: Request):
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized"})

    users = load_users()
    u = users.get(user["username"], {})

    submissions = load_submissions()
    submission_count = sum(1 for entry in submissions if entry.get("account_id") == user["id"])

    return {
        "username": user["username"],
        "account_id": user["id"],
        "reward_balance": u.get("reward_balance", 0),
        "submission_count": submission_count
    }

@app.get("/submissions")
async def get_submissions(request: Request):
    """Admin view - all submissions"""
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized. Please log in."})

    if os.path.exists(META_FILE):
        with open(META_FILE, "r") as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []


@app.post("/update-status")
async def update_status(request: Request, payload: dict = Body(...)):
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized"})
    submissions = load_submissions()
    users = load_users()
    found = False
    for entry in submissions:
        if entry["id"] == payload["id"]:
            prev_status = entry["status"]
            entry["status"] = payload["status"]
            # Only award points if status changes to "Resolved" and not already resolved
            if payload["status"] == "Resolved" and prev_status != "Resolved":
                username = entry["uploaded_by"]
                users[username]["reward_balance"] = users[username].get("reward_balance", 0) + entry.get("reward", 10)
                save_users(users)
            found = True
            break
    if found:
        save_submissions(submissions)
        return {"message": "Status updated"}
    else:
        return JSONResponse(status_code=404, content={"message": "Submission not found"})

@app.post("/redeem")
async def redeem_points(request: Request, amount: int = Body(...)):
    user = get_current_user(request)
    if not user:
        return JSONResponse(status_code=401, content={"message": "Unauthorized"})
    users = load_users()
    username = user["username"]
    balance = users[username].get("reward_balance", 0)
    if amount > balance or amount <= 0:
        return JSONResponse(status_code=400, content={"message": "Insufficient points"})
    users[username]["reward_balance"] -= amount
    save_users(users)
    return {"message": f"Redeemed {amount} points!", "balance": users[username]["reward_balance"]}