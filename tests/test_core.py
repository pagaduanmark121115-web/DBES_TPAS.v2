import io
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import db as dbmod  # noqa: E402
import form6  # noqa: E402
import repo  # noqa: E402
import report  # noqa: E402
import security  # noqa: E402


@pytest.fixture()
def db():
    d = dbmod.make_db(local_path=":memory:")
    return d


# ---------------------------------------------------------------- form 6 ----
def test_form_content_matches_document():
    assert [len(s["items"]) for s in form6.SECTIONS] == [6, 6, 8, 8]
    assert form6.N_ITEMS == 28
    nums = [n for n, _c, _t in form6.numbered_items()]
    assert nums == list(range(1, 29))


@pytest.mark.parametrize("mean,label", [
    (5.0, "Consistently"), (4.21, "Consistently"), (4.20, "Frequently"),
    (3.41, "Frequently"), (3.40, "Occasionally"), (2.61, "Occasionally"),
    (2.60, "Rarely"), (1.81, "Rarely"), (1.80, "Very Rarely"), (1.0, "Very Rarely"),
    (None, "-"),
])
def test_interpretation_boundaries(mean, label):
    assert form6.interpret(mean) == label


def _resp(scores, a="", b=""):
    return {"scores": scores, "comment_strategy": a, "comment_classroom": b}


def test_compute_results():
    r1 = _resp([5] * 28, "Great  ", "")
    r2 = _resp([3] * 6 + [4] * 6 + [2] * 8 + [1] * 8, "Needs more examples", "Be on time")
    res = form6.compute_results([r1, r2])
    assert res["n"] == 2
    means = [s["mean"] for s in res["sections"]]
    assert means == [4.0, 4.5, 3.5, 3.0]
    assert res["overall_mean"] == pytest.approx((4 * 6 + 4.5 * 6 + 3.5 * 8 + 3 * 8) / 28)
    assert res["sections"][0]["interpretation"] == "Frequently"
    assert res["comments"]["comment_strategy"] == ["Great", "Needs more examples"]
    assert res["comments"]["comment_classroom"] == ["Be on time"]
    assert res["items"][0]["mean"] == 4.0


def test_compute_results_empty():
    res = form6.compute_results([])
    assert res["n"] == 0 and res["overall_mean"] is None


def test_default_sy():
    from datetime import date
    assert form6.default_sy(date(2026, 12, 7)) == "2026-2027"
    assert form6.default_sy(date(2027, 3, 1)) == "2026-2027"
    assert form6.default_sy(date(2027, 6, 1)) == "2027-2028"


# -------------------------------------------------------------- security ----
def test_password_hash():
    h = security.hash_password("s3cret-pass")
    assert security.verify_password("s3cret-pass", h)
    assert not security.verify_password("wrong", h)
    assert not security.verify_password("x", "garbage")


def test_normalize_email():
    n = security.normalize_email
    assert n("Juan.Cruz+test@Gmail.com") == "juancruz@gmail.com"
    assert n(" a@b.co ") == "a@b.co"
    assert n("a+x@school.edu.ph") == "a@school.edu.ph"
    assert n("not-an-email") is None
    assert n("") is None and n(None) is None
    assert n("+x@b.co") is None


def test_voter_hash_scoped_per_evaluation():
    a = security.voter_hash("pep", "a@b.co", 1)
    assert a == security.voter_hash("pep", "a@b.co", 1)
    assert a != security.voter_hash("pep", "a@b.co", 2)
    assert a != security.voter_hash("other", "a@b.co", 1)


# ------------------------------------------------------------------ repo ----
def _eval(db, name="Ana Reyes", school="Saint Joseph School, Inc.", sy="2026-2027"):
    return repo.create_evaluation(db, name, school, "Math 7", "", sy)


def test_pepper_stable(db):
    assert repo.get_pepper(db) == repo.get_pepper(db)


def test_evaluation_crud_and_duplicates(db):
    eid, token = _eval(db)
    assert repo.get_evaluation_by_token(db, token)["id"] == eid
    assert repo.get_evaluation_by_token(db, "nope") is None
    with pytest.raises(ValueError):
        _eval(db, name="  ana   REYES ")
    with pytest.raises(ValueError):
        repo.create_evaluation(db, "No Subject", "Saint Joseph School, Inc.", " ",
                               "", "2026-2027")
    # same teacher, other subject = its own link and its own results
    _, other = repo.create_evaluation(db, "Ana Reyes", "Saint Joseph School, Inc.",
                                      "Science 7", "", "2026-2027")
    assert other != token
    repo.delete_evaluation(db, repo.get_evaluation_by_token(db, other)["id"])
    eid2, _ = _eval(db, sy="2027-2028")
    with pytest.raises(ValueError):
        repo.update_evaluation(db, eid2, "Ana Reyes", "Saint Joseph School, Inc.",
                               "", "", "2026-2027")
    repo.set_open(db, eid, False)
    assert repo.get_evaluation_by_token(db, token)["is_open"] == 0
    assert len(repo.list_evaluations(db)) == 2


def test_otp_flow(db):
    eid, _ = _eval(db)
    pep = repo.get_pepper(db)
    voter = security.voter_hash(pep, "s@x.co", eid)
    repo.create_otp(db, eid, voter, "123456", pep, now=1000)
    assert repo.verify_otp(db, eid, voter, "000000", pep, now=1001) == "bad"
    assert repo.verify_otp(db, eid, voter, "123456", pep, now=1002) == "ok"
    # code is single use
    assert repo.verify_otp(db, eid, voter, "123456", pep, now=1003) == "expired"


def test_otp_expiry_lockout_and_rate_limit(db):
    eid, _ = _eval(db)
    pep = repo.get_pepper(db)
    voter = security.voter_hash(pep, "s@x.co", eid)
    repo.create_otp(db, eid, voter, "111111", pep, now=1000)
    assert repo.verify_otp(db, eid, voter, "111111", pep,
                           now=1000 + repo.OTP_TTL + 1) == "expired"
    for _ in range(repo.OTP_MAX_ATTEMPTS):
        assert repo.verify_otp(db, eid, voter, "999999", pep, now=1001) == "bad"
    assert repo.verify_otp(db, eid, voter, "111111", pep, now=1002) == "locked"
    repo.create_otp(db, eid, voter, "222222", pep, now=1003)
    repo.create_otp(db, eid, voter, "333333", pep, now=1004)  # 3rd send is allowed
    with pytest.raises(repo.RateLimited):
        repo.create_otp(db, eid, voter, "444444", pep, now=1005)
    # the newest code works even after the first one was locked
    assert repo.verify_otp(db, eid, voter, "333333", pep, now=1006) == "ok"
    # window passes -> can request again
    repo.create_otp(db, eid, voter, "555555", pep, now=1004 + repo.OTP_WINDOW + 1)


def test_submit_once_per_student_per_teacher(db):
    eid, _ = _eval(db)
    eid2, _ = _eval(db, name="Ben Cruz")
    pep = repo.get_pepper(db)
    v1 = security.voter_hash(pep, "s@x.co", eid)
    repo.submit_response(db, eid, v1, [5] * 28, "good", "")
    assert repo.has_submitted(db, eid, v1)
    with pytest.raises(repo.AlreadySubmitted):
        repo.submit_response(db, eid, v1, [1] * 28)
    # same student can rate a different teacher
    v2 = security.voter_hash(pep, "s@x.co", eid2)
    repo.submit_response(db, eid2, v2, [4] * 28)
    assert len(repo.fetch_responses(db, eid)) == 1
    assert len(repo.fetch_responses(db, eid2)) == 1


def test_submit_validation_and_closed(db):
    eid, _ = _eval(db)
    with pytest.raises(ValueError):
        repo.submit_response(db, eid, "v", [5] * 27)
    with pytest.raises(ValueError):
        repo.submit_response(db, eid, "v", [6] + [5] * 27)
    repo.set_open(db, eid, False)
    with pytest.raises(repo.EvaluationClosed):
        repo.submit_response(db, eid, "v", [5] * 28)
    assert not repo.has_submitted(db, eid, "v")


def test_anonymity_nothing_links_answers_to_voter(db):
    eid, _ = _eval(db)
    repo.submit_response(db, eid, "VOTERHASH", [3] * 28, "secret comment", "")
    resp_cols = {c["name"] for c in db.query("PRAGMA table_info(responses)")}
    assert "voter_hash" not in resp_cols
    assert "email" not in resp_cols
    for row in db.query("SELECT * FROM responses"):
        assert "VOTERHASH" not in str(row)


def test_delete_evaluation_removes_everything(db):
    eid, _ = _eval(db)
    repo.submit_response(db, eid, "v", [5] * 28)
    repo.delete_evaluation(db, eid)
    for t in ("evaluations", "responses", "submissions", "otps"):
        assert db.query(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"] == 0


def test_admin_accounts(db):
    assert repo.admin_count(db) == 0
    repo.create_admin(db, "hr", security.hash_password("password1"))
    assert repo.admin_count(db) == 1
    assert security.verify_password("password1", repo.get_admin(db, "hr")["password_hash"])
    repo.set_admin_password(db, "hr", security.hash_password("newpassword"))
    assert security.verify_password("newpassword", repo.get_admin(db, "hr")["password_hash"])


# ---------------------------------------------------------------- report ----
def test_report_docx_builds(db):
    import docx
    eid, _ = _eval(db)
    repo.submit_response(db, eid, "a", [5] * 28, "Very good strategy", "")
    repo.submit_response(db, eid, "b", [3] * 28, "Add more examples", "")
    ev = repo.list_evaluations(db)[0]
    res = form6.compute_results(repo.fetch_responses(db, eid))
    data = report.build_report(ev, res)
    d = docx.Document(io.BytesIO(data))
    text = "\n".join(p.text for p in d.paragraphs)
    assert "Ana Reyes" in text
    assert "Very good strategy" in text and "Add more examples" in text
    assert "(No comments)" in text  # nobody commented on classroom management
    assert len(d.tables) >= 6
