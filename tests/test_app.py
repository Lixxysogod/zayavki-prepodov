import os
import tempfile

import pytest

import app as application


@pytest.fixture()
def client(monkeypatch):
    handle, path = tempfile.mkstemp(suffix=".db")
    os.close(handle)
    monkeypatch.setattr(application, "DATABASE", application.Path(path))
    application.app.config.update(TESTING=True)
    with application.app.test_client() as client:
        yield client
    os.remove(path)


def login(client, user_id):
    return client.post("/login", data={"user_id": user_id}, follow_redirects=True)


def test_teacher_can_create_request(client):
    login(client, 1)
    response = client.post("/requests", data={"category": "Мероприятие", "description": "Подключить проектор", "room": "205", "priority": "Высокий"}, follow_redirects=True)
    assert response.status_code == 200
    assert "Заявка создана" in response.get_data(as_text=True)
    assert "Подключить проектор" in response.get_data(as_text=True)


def test_admin_can_update_request(client):
    login(client, 1)
    client.post("/requests", data={"category": "Компьютер", "description": "Не включается ПК", "room": "101"})
    login(client, 2)
    response = client.post("/requests/1/update", data={"status": "В работе", "admin_comment": "Заявка принята"}, follow_redirects=True)
    assert response.status_code == 200
    assert "В работе" in response.get_data(as_text=True)
    assert "Заявка принята" in response.get_data(as_text=True)


def test_teacher_cannot_update_request(client):
    login(client, 1)
    response = client.post("/requests/1/update", data={"status": "Выполнена"}, follow_redirects=True)
    assert "Недостаточно прав" in response.get_data(as_text=True)
