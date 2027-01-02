import pytest
from fastapi.testclient import TestClient

from app.config import STATIC_DIR
from app.main import app

pytestmark = pytest.mark.skipif(not (STATIC_DIR / "index.html").exists(), reason="the frontend is not built")


@pytest.mark.parametrize(
    "path",
    ["/..%2f..%2fREADME.md", "/%2e%2e/%2e%2e/README.md", "//etc/hostname", "/%2fetc/hostname", "/%2fproc/self/status", "/assets/..%2f..%2fapp%2fconfig.py"],
)
def test_a_path_cannot_leave_the_site_folder(path):
    answer = TestClient(app).get(f"http://testserver{path}")
    assert answer.status_code == 404 or answer.text.lstrip().lower().startswith("<!doctype html")


def test_files_of_the_site_still_open():
    assert "<svg" in TestClient(app).get("/favicon.svg").text
