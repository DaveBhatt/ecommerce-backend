from app.main import app


def test_openapi_documents_api_metadata_and_tags():
    openapi_schema = app.openapi()

    assert openapi_schema["info"]["title"] == "E-commerce Backend API"

    tag_names = [tag["name"] for tag in openapi_schema["tags"]]

    assert tag_names == [
        "General",
        "Authentication",
        "Users",
        "Products",
        "Categories",
        "Cart",
        "Orders",
    ]

    paths = openapi_schema["paths"]

    assert paths["/"]["get"]["summary"] == "API root"

    assert paths["/health"]["get"]["summary"] == "Check API and database health"


def test_openapi_documents_bearer_authentication():
    openapi_schema = app.openapi()

    security_schemes = openapi_schema["components"]["securitySchemes"]

    assert security_schemes["HTTPBearer"] == {
        "type": "http",
        "scheme": "bearer",
    }

    # Protected endpoint must document bearer authentication.
    user_profile = openapi_schema["paths"]["/api/v1/users/me"]["get"]

    assert user_profile["security"] == [{"HTTPBearer": []}]

    # Public registration endpoint must not require authentication.
    register = openapi_schema["paths"]["/api/v1/auth/register"]["post"]

    assert "security" not in register


def test_openapi_documents_success_responses():
    openapi_schema = app.openapi()

    expected_responses = {
        ("/api/v1/auth/register", "post"): "201",
        ("/api/v1/auth/login", "post"): "200",
        ("/api/v1/products", "get"): "200",
        ("/api/v1/categories", "get"): "200",
        ("/api/v1/cart", "get"): "200",
        ("/api/v1/orders", "get"): "200",
        ("/api/v1/users/me", "get"): "200",
    }

    for (path, method), status_code in expected_responses.items():
        operation = openapi_schema["paths"][path][method]

        response = operation["responses"][status_code]

        assert response["description"]
        assert "application/json" in response["content"]


def test_openapi_documents_schema_examples():
    openapi_schema = app.openapi()

    schemas = openapi_schema["components"]["schemas"]

    user_response_examples = schemas["UserResponse"]["examples"]

    assert user_response_examples[0]["email"] == "john@example.com"
    assert user_response_examples[0]["roles"] == ["CUSTOMER"]

    order_status_examples = schemas["UpdateOrderStatusRequest"]["examples"]

    assert order_status_examples[0]["status"] == "PAID"


def test_all_resource_endpoints_are_under_v1():
    openapi_schema = app.openapi()

    paths = openapi_schema["paths"]

    # Root and health endpoints are intentionally unversioned.
    unversioned_paths = {
        "/",
        "/health",
        "/health/live",
        "/health/ready",
    }

    resource_paths = [path for path in paths if path not in unversioned_paths]

    assert resource_paths

    assert all(path.startswith("/api/v1/") for path in resource_paths)


def test_openapi_documents_health_endpoints():
    openapi_schema = app.openapi()

    paths = openapi_schema["paths"]

    assert "/health/live" in paths
    assert "/health/ready" in paths
    assert "/health" in paths

    assert paths["/health/live"]["get"]["summary"] == "Check application liveness"

    assert paths["/health/ready"]["get"]["summary"] == "Check application readiness"
