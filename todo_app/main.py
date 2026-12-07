import os
import sqlite3
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DATABASE = "/app/data/todo.db"


class TodoCreate(BaseModel):
    title: str
    description: Optional[str] = None
    completed: bool = False


class TodoUpdate(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    completed: Optional[bool] = None


class TodoItem(BaseModel):
    id: int
    title: str
    description: Optional[str] = None
    completed: bool


def init_db():
    os.makedirs("/app/data", exist_ok=True)
    with sqlite3.connect(DATABASE) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS todos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                description TEXT,
                completed BOOLEAN DEFAULT 0
            )
        """)
        conn.commit()


def get_db():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="ToDo Service", lifespan=lifespan)


@app.post("/items", response_model=TodoItem, status_code=201)
def create_item(item: TodoCreate):
    with get_db() as conn:
        cur = conn.execute(
            "INSERT INTO todos (title, description, completed) VALUES (?, ?, ?)",
            (item.title, item.description, int(item.completed)),
        )
        conn.commit()
        return TodoItem(id=cur.lastrowid, **item.model_dump())


@app.get("/items", response_model=list[TodoItem])
def get_items():
    with get_db() as conn:
        rows = conn.execute("SELECT * FROM todos ORDER BY id").fetchall()
        # Явно преобразуем каждую строку, чтобы Pydantic точно понял типы
        return [
            TodoItem(
                id=row["id"],
                title=row["title"],
                description=row["description"],
                completed=bool(row["completed"]),
            )
            for row in rows
        ]


@app.get("/items/{item_id}", response_model=TodoItem)
def get_item(item_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM todos WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")
        return TodoItem(
            id=row["id"],
            title=row["title"],
            description=row["description"],
            completed=bool(row["completed"]),
        )


@app.put("/items/{item_id}", response_model=TodoItem)
def update_item(item_id: int, item: TodoUpdate):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM todos WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Item not found")

        data = dict(row)
        data.update(item.model_dump(exclude_unset=True))
        data["completed"] = bool(data["completed"])

        conn.execute(
            "UPDATE todos SET title = ?, description = ?, completed = ? WHERE id = ?",
            (data["title"], data["description"], int(data["completed"]), item_id),
        )
        conn.commit()
        return TodoItem(**data)


@app.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int):
    with get_db() as conn:
        cur = conn.execute("DELETE FROM todos WHERE id = ?", (item_id,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Item not found")