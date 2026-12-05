"""SQL generation package (Member 2): Gemini text-to-SQL with validation and auto-correction."""

from .engine import TextToSQLEngine
from .models import Attempt, SQLResult
from .pipeline import answer_question

__all__ = ["Attempt", "SQLResult", "TextToSQLEngine", "answer_question"]
