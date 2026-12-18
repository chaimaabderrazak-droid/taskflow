from datetime import datetime, timezone
from itertools import count

from fastapi import FastAPI, HTTPException

from app.models import Task, TaskInput
from app.observability import setup

app = FastAPI(title="TaskFlow API", version="1.0.0")
setup(app)
tasks: dict[int, Task] = {}
ids = count(1)


def find_task(task_id: int) -> Task:
    if task_id not in tasks:
        raise HTTPException(status_code=404, detail="Task not found")
    return tasks[task_id]


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.post("/tasks", response_model=Task, status_code=201)
async def create_task(data: TaskInput):
    task = Task(id=next(ids), created_at=datetime.now(timezone.utc), **data.model_dump())
    tasks[task.id] = task
    return task


@app.get("/tasks", response_model=list[Task])
async def list_tasks():
    return list(tasks.values())


@app.get("/tasks/{task_id}", response_model=Task)
async def get_task(task_id: int):
    return find_task(task_id)


@app.put("/tasks/{task_id}", response_model=Task)
async def update_task(task_id: int, data: TaskInput):
    task = find_task(task_id).model_copy(update=data.model_dump())
    tasks[task_id] = task
    return task


@app.patch("/tasks/{task_id}/complete", response_model=Task)
async def complete_task(task_id: int):
    task = find_task(task_id).model_copy(update={"completed": True})
    tasks[task_id] = task
    return task


@app.delete("/tasks/{task_id}", status_code=204)
async def delete_task(task_id: int):
    find_task(task_id)
    del tasks[task_id]