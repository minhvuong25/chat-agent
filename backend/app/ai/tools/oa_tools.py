from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool, tool
from sqlmodel import select
from db.models.order import Order

from db.models.employee import Employee
from db.repository.employee_repo import EmployeeRepository
from db.models.department import Department
from db.repository.department_repo import DepartmentRepository
from db.database import async_session_maker
from dataclasses import dataclass, asdict
from fastapi import Depends


@tool
async def get_user_info(user_name: str) -> dict:
    """Obtain user information"""
    async with async_session_maker() as session:
        employee =  await EmployeeRepository.get_employee_by_name(session, name=user_name)
        
        if not employee:
            return {"error": "user not found"}

        return asdict(employee)

@tool
async def get_user_department(user_name: str) -> dict:
    """Obtain the information of the user department"""
   
    async with async_session_maker() as session: 
        employee = await EmployeeRepository.get_employee_by_name(session, name=user_name)
        
        if not employee:
            return {"error": "user not found"}

        department = await DepartmentRepository.get_department(session, department_id=employee.department_id)
        
        if not department:
            return {"error": "department not found"}
        
        return asdict(department)

@tool
async def search_handbook(query: str) -> str:
    """ Check the employee handbook and the internal rules and regulations of the company """
    from ai.rag.chromaClient import hand_book_vector_store  # lazy: chromadb DLL may be blocked
    result = hand_book_vector_store.similarity_search(query, k=10)
    
    if not result:
        return "no result found"
    
    return "\n\n".join(doc.page_content for doc in result)    


def _me(config: RunnableConfig) -> int:
    # identity comes from the verified token, never from the model or the user's message
    return config["configurable"]["user_id"]


@tool
async def get_my_info(config: RunnableConfig) -> dict:
    """Get the profile of the currently logged-in user (use for 'my info', 'who am I', 'my department')."""
    async with async_session_maker() as session:
        emp = await EmployeeRepository.get_employee(session, _me(config))
        if not emp:
            return {"error": "user not found"}
        dept = await DepartmentRepository.get_department(session, department_id=emp.department_id)
        return {**asdict(emp), "department": dept.name if dept else None}


@tool
async def get_my_orders(config: RunnableConfig) -> list | dict:
    """List the orders of the currently logged-in user only (use for 'my orders', 'how many orders do I have')."""
    async with async_session_maker() as session:
        rows = (await session.execute(select(Order).where(Order.employee_id == _me(config)).order_by(Order.id.desc()))).scalars().all()
        return [asdict(o) for o in rows] or {"message": "no orders"}
