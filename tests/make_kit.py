"""Створює тестовий шаблон кабінету (для GitHub Actions)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import classroom
import pc_transfer as app

app.write_kit(sys.argv[1], app.make_template("2468", {"kind": "path", "path": r"C:\Lesson in"}, True, True,
                                             classroom.public_text(classroom.teacher_key("teacher"))), wake=True)
