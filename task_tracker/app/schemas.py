from typing import Literal
from pydantic import BaseModel, Field

TaskStatus = Literal["TODO", "DONE"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    status: TaskStatus = "TODO"


class TaskUpdate(BaseModel):
    status: TaskStatus


class TaskOut(BaseModel):
    id: int
    title: str
    status: TaskStatus