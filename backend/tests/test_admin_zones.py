def auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_create_and_list_zone(client, admin_token):
    res = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token))
    assert res.status_code == 201
    assert res.json["name"] == "North"

    res = client.get("/api/admin/zones", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1


def test_duplicate_zone_name_rejected(client, admin_token):
    client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token))
    res = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token))
    assert res.status_code == 409


def test_blank_zone_name_rejected(client, admin_token):
    res = client.post("/api/admin/zones", json={"name": "  "}, headers=auth(admin_token))
    assert res.status_code == 422


def test_rename_zone(client, admin_token):
    zone = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token)).json
    res = client.patch(f"/api/admin/zones/{zone['id']}", json={"name": "North-2"}, headers=auth(admin_token))
    assert res.status_code == 200
    assert res.json["name"] == "North-2"


def test_rename_zone_not_found(client, admin_token):
    res = client.patch("/api/admin/zones/9999", json={"name": "Ghost"}, headers=auth(admin_token))
    assert res.status_code == 404


def test_map_and_unmap_area(client, admin_token):
    zone = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token)).json

    res = client.post(
        f"/api/admin/zones/{zone['id']}/areas", json={"area_code": "560001"}, headers=auth(admin_token)
    )
    assert res.status_code == 201
    area_id = res.json["id"]

    res = client.get(f"/api/admin/zones/{zone['id']}/areas", headers=auth(admin_token))
    assert res.status_code == 200
    assert len(res.json) == 1
    assert res.json[0]["area_code"] == "560001"

    res = client.delete(f"/api/admin/zones/{zone['id']}/areas/{area_id}", headers=auth(admin_token))
    assert res.status_code == 204

    res = client.get(f"/api/admin/zones/{zone['id']}/areas", headers=auth(admin_token))
    assert len(res.json) == 0


def test_unmap_nonexistent_area(client, admin_token):
    zone = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token)).json
    res = client.delete(f"/api/admin/zones/{zone['id']}/areas/9999", headers=auth(admin_token))
    assert res.status_code == 404


def test_duplicate_area_code_across_zones_rejected(client, admin_token):
    zone1 = client.post("/api/admin/zones", json={"name": "North"}, headers=auth(admin_token)).json
    zone2 = client.post("/api/admin/zones", json={"name": "South"}, headers=auth(admin_token)).json
    client.post(f"/api/admin/zones/{zone1['id']}/areas", json={"area_code": "560001"}, headers=auth(admin_token))

    res = client.post(
        f"/api/admin/zones/{zone2['id']}/areas", json={"area_code": "560001"}, headers=auth(admin_token)
    )
    assert res.status_code == 409
    assert res.json["current_zone_id"] == zone1["id"]


def test_zones_require_admin_role(client):
    res = client.get("/api/admin/zones")
    assert res.status_code == 401
