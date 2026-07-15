"""

PHẦN 1: THIẾT KẾ KIẾN TRÚC


7.1. Phân tích nhu cầu
- Vấn đề khách hàng gặp phải: Quản lý bằng Excel và Google Form dẫn đến dữ liệu rời rạc, khó kiểm soát việc đăng ký (trùng lặp, quá số lượng, đăng ký khi đã đóng), mất nhiều thời gian tổng hợp danh sách.
- Người dùng chính: Sinh viên (thực hiện đăng ký/hủy đăng ký) và Quản trị viên trung tâm (tạo workshop, quản lý sinh viên, xem danh sách).
- Chức năng cần giải quyết: Quản lý thông tin sinh viên, thông tin workshop, xử lý luồng đăng ký chặt chẽ (có kiểm tra điều kiện), truy xuất danh sách hai chiều (sinh viên -> workshop, workshop -> sinh viên).
- Chức năng quan trọng nhất: Luồng Đăng ký Workshop (POST /registrations). Đây là trái tim của hệ thống, đòi hỏi phải đảm bảo tính toàn vẹn dữ liệu: không đăng ký trùng, không vượt số lượng, chỉ nhận sinh viên hợp lệ và workshop đang mở.

7.2. Thiết kế cơ sở dữ liệu
- Bảng Student: Quản lý sinh viên.
  + Khóa chính: id (Integer)
  + Unique: student_code, email
  + Trạng thái: ACTIVE, INACTIVE
- Bảng Workshop: Quản lý sự kiện.
  + Khóa chính: id (Integer)
  + Trạng thái: OPEN, CLOSED, CANCELLED
- Bảng Registration (Bảng trung gian):
  + Khóa chính: id (Integer)
  + Khóa ngoại: student_id (trỏ đến Student.id), workshop_id (trỏ đến Workshop.id)
  + Trạng thái: REGISTERED, CANCELLED
- Loại quan hệ: Student (1 - N) Registration (N - 1) Workshop. Đây là quan hệ Nhiều - Nhiều (N - N) được phân giải qua bảng trung gian Registration.

* Các quyết định thiết kế:
- Hủy đăng ký: Dùng Soft-delete (đổi trạng thái Registration thành CANCELLED thay vì xóa khỏi CSDL) để lưu vết lịch sử.
- Điều kiện đăng ký: Chỉ cho phép sinh viên ACTIVE đăng ký vào Workshop OPEN và chưa đạt max_participants.
- Dữ liệu duy nhất: Cả mã sinh viên (student_code) và email đều phải là Unique.
- API Output: Dữ liệu được trả về dạng lồng nhau (Nested) đối với các API lấy danh sách để front-end dễ render (vd: Workshop kèm danh sách Student bên trong).


PHẦN 2: SẢN PHẨM HOÀN CHỈNH (SOURCE CODE FastAPI)

"""

from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import create_engine, Column, Integer, String, ForeignKey, DateTime, Enum, func
from sqlalchemy.orm import declarative_base, sessionmaker, Session
from pydantic import BaseModel, EmailStr
from typing import List, Optional
from datetime import datetime

SQLALCHEMY_DATABASE_URL = "mysql+pymysql://root:password@localhost/workshop_db"

engine = create_engine(SQLALCHEMY_DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


class Student(Base):
    __tablename__ = "students"
    id = Column(Integer, primary_key=True, index=True)
    student_code = Column(String(50), unique=True, nullable=False)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    status = Column(String(50), default="ACTIVE") # ACTIVE, INACTIVE

class Workshop(Base):
    __tablename__ = "workshops"
    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(255), nullable=False)
    description = Column(String(1000))
    maximum_participants = Column(Integer, nullable=False)
    status = Column(String(50), default="OPEN") # OPEN, CLOSED, CANCELLED
    start_time = Column(DateTime, nullable=False)

class Registration(Base):
    __tablename__ = "registrations"
    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    workshop_id = Column(Integer, ForeignKey("workshops.id"), nullable=False)
    registered_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(50), default="REGISTERED") # REGISTERED, CANCELLED

class StudentCreate(BaseModel):
    student_code: str
    full_name: str
    email: EmailStr

class StudentOut(BaseModel):
    id: int
    student_code: str
    full_name: str
    email: str
    status: str
    model_config = {"from_attributes": True}

class WorkshopCreate(BaseModel):
    title: str
    description: Optional[str] = None
    maximum_participants: int
    start_time: datetime

class WorkshopOut(BaseModel):
    id: int
    title: str
    description: Optional[str]
    maximum_participants: int
    status: str
    start_time: datetime
    model_config = {"from_attributes": True}

class RegistrationCreate(BaseModel):
    student_id: int
    workshop_id: int

class RegistrationOut(BaseModel):
    id: int
    student_id: int
    workshop_id: int
    status: str
    registered_at: datetime
    model_config = {"from_attributes": True}


app = FastAPI(title="Workshop Management API")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

Base.metadata.create_all(bind=engine)


@app.post("/students", response_model=StudentOut, status_code=201)
def create_student(student: StudentCreate, db: Session = Depends(get_db)):
    if db.query(Student).filter((Student.email == student.email) | (Student.student_code == student.student_code)).first():
        raise HTTPException(status_code=400, detail="Student code or Email already exists")
    
    new_student = Student(**student.model_dump())
    db.add(new_student)
    db.commit()
    db.refresh(new_student)
    return new_student

@app.get("/students", response_model=List[StudentOut])
def get_students(db: Session = Depends(get_db)):
    return db.query(Student).all()


@app.post("/workshops", response_model=WorkshopOut, status_code=201)
def create_workshop(workshop: WorkshopCreate, db: Session = Depends(get_db)):
    new_workshop = Workshop(**workshop.model_dump())
    db.add(new_workshop)
    db.commit()
    db.refresh(new_workshop)
    return new_workshop

@app.get("/workshops", response_model=List[WorkshopOut])
def get_workshops(db: Session = Depends(get_db)):
    return db.query(Workshop).all()

@app.get("/workshops/{id}", response_model=WorkshopOut)
def get_workshop_detail(id: int, db: Session = Depends(get_db)):
    workshop = db.query(Workshop).filter(Workshop.id == id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Workshop not found")
    return workshop

@app.post("/registrations", response_model=RegistrationOut, status_code=201)
def register_workshop(reg: RegistrationCreate, db: Session = Depends(get_db)):
    # 1. Kiểm tra Sinh viên
    student = db.query(Student).filter(Student.id == reg.student_id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")
    if student.status != "ACTIVE":
        raise HTTPException(status_code=400, detail="Student is not active")

    workshop = db.query(Workshop).filter(Workshop.id == reg.workshop_id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Workshop not found")
    if workshop.status != "OPEN":
        raise HTTPException(status_code=400, detail="Workshop is not open for registration")
    
    existing_reg = db.query(Registration).filter(
        Registration.student_id == reg.student_id,
        Registration.workshop_id == reg.workshop_id,
        Registration.status == "REGISTERED"
    ).first()
    if existing_reg:
        raise HTTPException(status_code=400, detail="Student has already registered for this workshop")

    current_participants = db.query(Registration).filter(
        Registration.workshop_id == reg.workshop_id,
        Registration.status == "REGISTERED"
    ).count()
    if current_participants >= workshop.maximum_participants:
        raise HTTPException(status_code=400, detail="Workshop has reached maximum capacity")

    new_reg = Registration(student_id=reg.student_id, workshop_id=reg.workshop_id)
    db.add(new_reg)
    db.commit()
    db.refresh(new_reg)
    return new_reg

@app.put("/registrations/{id}/cancel", response_model=RegistrationOut)
def cancel_registration(id: int, db: Session = Depends(get_db)):
    reg = db.query(Registration).filter(Registration.id == id).first()
    if not reg:
        raise HTTPException(status_code=404, detail="Registration not found")
    if reg.status == "CANCELLED":
        raise HTTPException(status_code=400, detail="Registration is already cancelled")
    
    reg.status = "CANCELLED"
    db.commit()
    db.refresh(reg)
    return reg


def get_student_workshops(id: int, db: Session = Depends(get_db)):
    student = db.query(Student).filter(Student.id == id).first()
    if not student:
        raise HTTPException(status_code=404, detail="Student not found")

    workshops = (
        db.query(Workshop)
        .join(Registration, Workshop.id == Registration.workshop_id)
        .filter(
            Registration.student_id == id,
            Registration.status == "REGISTERED"
        )
        .all()
    )
    
    return {
        "student_id": student.id,
        "student_name": student.full_name,
        "total_registered": len(workshops),
        "workshops": workshops
    }

@app.get("/workshops/{id}/students")
def get_workshop_students(id: int, db: Session = Depends(get_db)):
    workshop = db.query(Workshop).filter(Workshop.id == id).first()
    if not workshop:
        raise HTTPException(status_code=404, detail="Workshop not found")

    students = (
        db.query(Student)
        .join(Registration, Student.id == Registration.student_id)
        .filter(
            Registration.workshop_id == id,
            Registration.status == "REGISTERED"
        )
        .all()
    )
    
    return {
        "workshop_id": workshop.id,
        "workshop_title": workshop.title,
        "total_students": len(students),
        "students": students
    }