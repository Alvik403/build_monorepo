from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import os

app = FastAPI(title="Calculator Service")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

class CalculationRequest(BaseModel):
    operation: str
    num1: float
    num2: float

@app.get("/")
def read_root():
    return {
        "service": "calculator",
        "endpoints": {
            "calculate": "POST /calculate",
            "health": "GET /health"
        }
    }

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "calculator"}

@app.post("/calculate")
def calculate(request: CalculationRequest):
    operation = request.operation.lower()
    
    if operation == "add":
        result = request.num1 + request.num2
    elif operation == "subtract":
        result = request.num1 - request.num2
    elif operation == "multiply":
        result = request.num1 * request.num2
    elif operation == "divide":
        if request.num2 == 0:
            raise HTTPException(status_code=400, detail="Cannot divide by zero")
        result = request.num1 / request.num2
    else:
        raise HTTPException(status_code=400, detail="Invalid operation")
    
    return {
        "operation": operation,
        "num1": request.num1,
        "num2": request.num2,
        "result": result
    }