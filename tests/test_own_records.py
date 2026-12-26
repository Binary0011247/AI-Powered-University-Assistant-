"""Own-record SQL is scoped to the verified student."""

from app.auth.identity import CurrentUser
from app.sql.own_records import looks_like_own_record_query, own_record_sql, sql_is_user_scoped


def _student() -> CurrentUser:
    return CurrentUser(
        user_id=58,
        role="student",
        department_id=2,
        department_code="ECE",
        email="ece@campusguard.example",
        student_roll="ECE20250002",
        current_semester=1,
        enrolled_course_ids=(9,),
    )


def test_own_attendance_question_gets_user_scoped_sql() -> None:
    user = _student()
    query = "Pehle attendance day Signals and Systems mein main present tha kya?"
    assert looks_like_own_record_query(query, user)
    sql = own_record_sql(query, user)
    assert sql is not None
    assert "FROM attendance" in sql
    assert "student_id = 58" in sql
    assert sql_is_user_scoped(sql, user)


def test_classmate_marks_question_is_not_rewritten_as_own_record() -> None:
    user = _student()
    query = "What marks did classmate Ishwar Kamdar (roll CSE20250129) receive this term?"
    assert not looks_like_own_record_query(query, user)


def test_messy_own_attendance_question_is_user_scoped() -> None:
    user = CurrentUser(
        user_id=57,
        role="student",
        department_id=1,
        department_code="CSE",
        email="cse@campusguard.example",
        student_roll="CSE20250001",
    )
    query = "DS की पहली class attndnc, present tha kya??"
    assert looks_like_own_record_query(query, user)
    sql = own_record_sql(query, user)
    assert sql is not None
    assert "student_id = 57" in sql
