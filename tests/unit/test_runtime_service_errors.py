import json

from deskweave_plugin_wasm.errors import PluginStoreLockedError
from deskweave_runtime.service.app import _error


def test_plugin_store_lock_api_error_hides_host_paths_and_maps_conflict() -> None:
    error = PluginStoreLockedError(
        "another process already holds this approval store",
        details={
            "path": "C:/Users/example/AppData/DeskWeave/plugin-approvals.json",
            "lock_path": "C:/Users/example/AppData/DeskWeave/plugin-approvals.json.lock",
            "problem": "[WinError 32] "
            "C:/Users/example/AppData/DeskWeave/plugin-approvals.json.lock",
        },
    )

    response = _error(error.code, error.message, error.details)

    assert response.status == 409
    assert "C:/Users/example" not in json.dumps(response.payload)
    assert response.payload == {
        "error": {
            "code": "plugin_store_locked",
            "message": "another process already holds this approval store",
            "details": {},
        }
    }
