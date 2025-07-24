from fastapi import FastAPI, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer
from fastapi.responses import StreamingResponse
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, EmailStr
from passlib.context import CryptContext
from datetime import datetime, timezone, timedelta
from typing import List, Optional
import os
import io
import csv
import uuid
import jwt
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="Employee Attendance Tracking API")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Database connection
MONGO_URL = os.getenv("MONGO_URL")
DB_NAME = os.getenv("DB_NAME", "attendance_db")
client = AsyncIOMotorClient(MONGO_URL)
db = client[DB_NAME]

# Security
security = HTTPBearer()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
JWT_SECRET = "your-super-secret-jwt-key-change-in-production"
JWT_ALGORITHM = "HS256"

# Admin email
ADMIN_EMAIL = "sanahdigitztech@gmail.com"

# Pydantic models
class UserSignup(BaseModel):
    email: EmailStr
    password: str
    name: Optional[str] = None

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class User(BaseModel):
    id: str
    email: str
    role: str
    name: Optional[str] = None

class Employee(BaseModel):
    id: str
    email: str
    name: str
    role: str = "employee"
    created_at: datetime
    created_by: str

class AttendanceRecord(BaseModel):
    id: str
    user_id: str
    user_email: str
    user_name: str
    action: str  # "check_in" or "check_out"
    timestamp: datetime
    date: str  # YYYY-MM-DD format

class AttendanceStatus(BaseModel):
    user_id: str
    status: str  # "checked_in", "checked_out", "not_checked_in"
    last_action: Optional[str] = None
    last_timestamp: Optional[datetime] = None
    total_hours_today: float = 0.0

class CreateEmployeeRequest(BaseModel):
    email: EmailStr
    name: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str
    user: User

# Helper functions
def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=24)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return encoded_jwt

# Auth middleware
async def get_current_user(credentials: HTTPBearer = Depends(security)) -> User:
    token = credentials.credentials
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        user_id = payload.get("sub")
        email = payload.get("email")
        
        if user_id is None or email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
            )
        
        # Get user from database
        user_doc = await db.users.find_one({"id": user_id})
        if not user_doc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User not found",
            )
        
        return User(**user_doc)
        
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token expired",
        )
    except jwt.JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
        )

async def require_admin(current_user: User = Depends(get_current_user)):
    if current_user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return current_user

# API Endpoints

@app.get("/api/health")
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "attendance-api"}

@app.post("/api/auth/signup", response_model=TokenResponse)
async def signup(user_data: UserSignup):
    """User signup"""
    # Check if user already exists
    existing_user = await db.users.find_one({"email": user_data.email})
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    
    # Determine role
    role = "admin" if user_data.email == ADMIN_EMAIL else "employee"
    
    # Create user
    user_id = str(uuid.uuid4())
    hashed_password = hash_password(user_data.password)
    
    user_doc = {
        "id": user_id,
        "email": user_data.email,
        "name": user_data.name or user_data.email.split("@")[0],
        "role": role,
        "password_hash": hashed_password,
        "created_at": datetime.utcnow()
    }
    
    await db.users.insert_one(user_doc)
    
    # Create access token
    access_token = create_access_token({"sub": user_id, "email": user_data.email})
    
    user = User(
        id=user_id,
        email=user_data.email,
        name=user_data.name or user_data.email.split("@")[0],
        role=role
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=user
    )

@app.post("/api/auth/login", response_model=TokenResponse)
async def login(user_data: UserLogin):
    """User login"""
    # Find user
    user_doc = await db.users.find_one({"email": user_data.email})
    if not user_doc or not verify_password(user_data.password, user_doc["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password"
        )
    
    # Create access token
    access_token = create_access_token({"sub": user_doc["id"], "email": user_doc["email"]})
    
    user = User(
        id=user_doc["id"],
        email=user_doc["email"],
        name=user_doc["name"],
        role=user_doc["role"]
    )
    
    return TokenResponse(
        access_token=access_token,
        token_type="bearer",
        user=user
    )

@app.get("/api/me")
async def get_current_user_info(current_user: User = Depends(get_current_user)):
    """Get current user information"""
    return current_user

@app.post("/api/check-in")
async def check_in(current_user: User = Depends(get_current_user)):
    """Employee check-in"""
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    
    # Check if already checked in today
    existing_record = await db.attendance.find_one({
        "user_id": current_user.id,
        "date": today,
        "action": "check_in"
    }, sort=[("timestamp", -1)])
    
    if existing_record:
        # Check if there's a check_out after this check_in
        checkout_record = await db.attendance.find_one({
            "user_id": current_user.id,
            "date": today,
            "action": "check_out",
            "timestamp": {"$gt": existing_record["timestamp"]}
        })
        
        if not checkout_record:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Already checked in today. Please check out first."
            )
    
    # Create check-in record
    record = AttendanceRecord(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        user_email=current_user.email,
        user_name=current_user.name or current_user.email.split("@")[0],
        action="check_in",
        timestamp=now,
        date=today
    )
    
    await db.attendance.insert_one(record.model_dump())
    
    return {"message": "Checked in successfully", "timestamp": now}

@app.post("/api/check-out")
async def check_out(current_user: User = Depends(get_current_user)):
    """Employee check-out"""
    now = datetime.now(timezone.utc)
    today = now.strftime("%Y-%m-%d")
    
    # Check if checked in today
    checkin_record = await db.attendance.find_one({
        "user_id": current_user.id,
        "date": today,
        "action": "check_in"
    }, sort=[("timestamp", -1)])
    
    if not checkin_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must check in first before checking out."
        )
    
    # Check if already checked out after last check-in
    checkout_record = await db.attendance.find_one({
        "user_id": current_user.id,
        "date": today,
        "action": "check_out",
        "timestamp": {"$gt": checkin_record["timestamp"]}
    })
    
    if checkout_record:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Already checked out today."
        )
    
    # Create check-out record
    record = AttendanceRecord(
        id=str(uuid.uuid4()),
        user_id=current_user.id,
        user_email=current_user.email,
        user_name=current_user.name or current_user.email.split("@")[0],
        action="check_out",
        timestamp=now,
        date=today
    )
    
    await db.attendance.insert_one(record.model_dump())
    
    return {"message": "Checked out successfully", "timestamp": now}

@app.get("/api/attendance/status")
async def get_attendance_status(current_user: User = Depends(get_current_user)):
    """Get current attendance status for employee"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Get last action today
    last_record = await db.attendance.find_one({
        "user_id": current_user.id,
        "date": today
    }, sort=[("timestamp", -1)])
    
    if not last_record:
        return AttendanceStatus(
            user_id=current_user.id,
            status="not_checked_in"
        )
    
    # Calculate total hours if checked out
    total_hours = 0.0
    if last_record["action"] == "check_out":
        # Get all records for today
        records = await db.attendance.find({
            "user_id": current_user.id,
            "date": today
        }).sort("timestamp", 1).to_list(None)
        
        # Calculate total hours from check-in/check-out pairs
        for i in range(0, len(records) - 1, 2):
            if (i + 1 < len(records) and 
                records[i]["action"] == "check_in" and 
                records[i + 1]["action"] == "check_out"):
                
                checkin_time = records[i]["timestamp"]
                checkout_time = records[i + 1]["timestamp"]
                duration = (checkout_time - checkin_time).total_seconds() / 3600
                total_hours += duration
    
    status = "checked_in" if last_record["action"] == "check_in" else "checked_out"
    
    return AttendanceStatus(
        user_id=current_user.id,
        status=status,
        last_action=last_record["action"],
        last_timestamp=last_record["timestamp"],
        total_hours_today=round(total_hours, 2)
    )

@app.get("/api/attendance/my-records")
async def get_my_attendance_records(
    current_user: User = Depends(get_current_user),
    limit: int = Query(50, ge=1, le=100)
):
    """Get employee's own attendance records"""
    records = await db.attendance.find({
        "user_id": current_user.id
    }).sort("timestamp", -1).limit(limit).to_list(None)
    
    return records

# Admin endpoints
@app.post("/api/admin/employees")
async def create_employee(
    employee_data: CreateEmployeeRequest,
    admin_user: User = Depends(require_admin)
):
    """Admin: Create a new employee"""
    # Check if employee already exists
    existing = await db.employees.find_one({"email": employee_data.email})
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Employee with this email already exists"
        )
    
    employee = Employee(
        id=str(uuid.uuid4()),
        email=employee_data.email,
        name=employee_data.name,
        created_at=datetime.now(timezone.utc),
        created_by=admin_user.id
    )
    
    await db.employees.insert_one(employee.model_dump())
    
    return {"message": "Employee created successfully", "employee": employee}

@app.get("/api/admin/employees")
async def get_all_employees(admin_user: User = Depends(require_admin)):
    """Admin: Get all employees"""
    employees = await db.employees.find().to_list(None)
    return employees

@app.get("/api/admin/attendance")
async def get_all_attendance(
    admin_user: User = Depends(require_admin),
    date: Optional[str] = Query(None, description="Filter by date (YYYY-MM-DD)"),
    limit: int = Query(100, ge=1, le=500)
):
    """Admin: Get all attendance records"""
    query = {}
    if date:
        query["date"] = date
    
    records = await db.attendance.find(query).sort("timestamp", -1).limit(limit).to_list(None)
    return records

@app.get("/api/admin/attendance/export")
async def export_attendance_csv(
    admin_user: User = Depends(require_admin),
    date: Optional[str] = Query(None, description="Filter by date (YYYY-MM-DD)")
):
    """Admin: Export attendance records as CSV"""
    query = {}
    if date:
        query["date"] = date
    
    records = await db.attendance.find(query).sort("timestamp", -1).to_list(None)
    
    # Create CSV content
    output = io.StringIO()
    fieldnames = ["Date", "Employee Name", "Email", "Action", "Timestamp"]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    
    writer.writeheader()
    for record in records:
        writer.writerow({
            "Date": record["date"],
            "Employee Name": record["user_name"],
            "Email": record["user_email"],
            "Action": record["action"].replace("_", " ").title(),
            "Timestamp": record["timestamp"].strftime("%Y-%m-%d %H:%M:%S UTC")
        })
    
    # Create response
    output.seek(0)
    filename = f"attendance_report_{date or 'all'}.csv"
    
    return StreamingResponse(
        io.BytesIO(output.getvalue().encode()),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )

@app.get("/api/admin/dashboard")
async def get_admin_dashboard(admin_user: User = Depends(require_admin)):
    """Admin: Get dashboard statistics"""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    
    # Get today's attendance
    today_records = await db.attendance.find({"date": today}).to_list(None)
    
    # Count unique employees who attended today
    employees_today = len(set(record["user_id"] for record in today_records))
    
    # Count total employees (registered users)
    total_employees = await db.users.count_documents({"role": "employee"})
    
    # Get currently checked in employees
    checked_in_users = set()
    for record in today_records:
        if record["action"] == "check_in":
            checked_in_users.add(record["user_id"])
        elif record["action"] == "check_out" and record["user_id"] in checked_in_users:
            checked_in_users.remove(record["user_id"])
    
    currently_checked_in = len(checked_in_users)
    
    return {
        "total_employees": total_employees,
        "employees_today": employees_today,
        "currently_checked_in": currently_checked_in,
        "attendance_rate": round((employees_today / max(total_employees, 1)) * 100, 1)
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)