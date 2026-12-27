def test_salud_responde_sin_login_y_sin_datos(client):
    respuesta = client.get("/salud")

    assert respuesta.status_code == 200
    assert respuesta.get_json() == {"estado": "ok"}
    assert "Set-Cookie" not in respuesta.headers


def test_salud_no_admite_post(client):
    assert client.post("/salud").status_code in (400, 405)


def test_app_expuesta_en_la_raiz():
    from app import app

    assert "/salud" in {regla.rule for regla in app.url_map.iter_rules()}
