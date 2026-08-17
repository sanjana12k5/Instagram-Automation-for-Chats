def test_create_rule_success(client):
    response = client.post(
        "/rules",
        json={"keyword": "PRICE", "dm_message": "Here's the price list."}
    )
    assert response.status_code == 201
    data = response.json()
    assert "rule_id" in data
    assert data["keyword"] == "PRICE"
    assert data["dm_message"] == "Here's the price list."


def test_create_rule_invalid(client):
    response = client.post(
        "/rules",
        json={"keyword": "   ", "dm_message": "Some message"}
    )
    assert response.status_code == 400


def test_list_rules(client):
    client.post("/rules", json={"keyword": "PRICE", "dm_message": "Msg 1"})
    client.post("/rules", json={"keyword": "DISCOUNT", "dm_message": "Msg 2"})

    response = client.get("/rules")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    keywords = [r["keyword"] for r in data]
    assert "PRICE" in keywords
    assert "DISCOUNT" in keywords
