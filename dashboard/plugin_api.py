"""Desktop control plane. Mounted only under Hermes's authenticated plugin API."""
import importlib.util
import json
import threading
from tempfile import NamedTemporaryFile
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict

# The dashboard importer loads this file by path, outside any package.
spec = importlib.util.spec_from_file_location('g2_listener', Path(__file__).with_name('g2.py'))
if not spec or not spec.loader:
    raise ImportError('Missing G2 listener')
g2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g2)
router = APIRouter()
lock = threading.RLock()
service = None
NAME = 'hermes-g2-bridge'


def owner_root():
    from hermes_constants import get_default_hermes_root, get_hermes_home
    from hermes_scope import current_scope
    scope = current_scope()
    home = Path(get_hermes_home())
    if ((scope and (not scope.is_local or not scope.can_administer))
            or home != Path(get_default_hermes_root()) or home.is_symlink()):
        raise HTTPException(403, 'Use the local default owner profile.')
    return home


def bridge_key():
    from agent.secret_scope import get_secret
    return get_secret('G2_BRIDGE_TOKEN')


def still_enabled():
    from hermes_cli.config import load_config
    plugins = load_config().get('plugins', {})
    return NAME in plugins.get('enabled', []) and NAME not in plugins.get('disabled', [])


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    host: str
    port: int
    routes: dict[str, str]


def controller():
    global service
    root = owner_root()
    if service is None:
        service = g2.Bridge(root, lambda: bridge_key())
        saved = root / 'data' / NAME / 'settings.json'
        if saved.is_file():
            try:
                cfg = Settings.model_validate_json(saved.read_bytes())
                service.host, service.port, service.routes = cfg.host, cfg.port, cfg.routes
            except (OSError, ValueError):
                pass  # Never auto-start, even with a valid saved selection.
    if root != service.root:
        raise HTTPException(403, 'Different owner.')
    return service


def watch(bridge, listener):
    # Also release the port when the package is disabled or uninstalled.
    from agent.runtime_scope import bind_profile_scope
    try:
        while not listener.stopped.wait(3):
            with bind_profile_scope(bridge.root):
                if (not Path(__file__).is_file() or not still_enabled()
                        or bridge.token() not in listener.credentials):
                    break
    except (RuntimeError, OSError, ValueError):
        pass  # Policy or credential unavailable: fail closed.
    finally:
        with lock:
            if bridge.server is listener:
                bridge.stop()


@router.get('/status')
def status():
    with lock:
        return controller().status()


@router.post('/start')
def start(settings: Settings):
    with lock:
        bridge = controller()
        if bridge.server is not None:
            raise HTTPException(409, 'Already running.')
        if not still_enabled():
            raise HTTPException(403, 'Enable G2 Bridge on the default profile first.')
        try:
            bridge.start(settings.host, settings.port, settings.routes)
            folder = bridge.root / 'data' / NAME
            folder.mkdir(mode=0o700, parents=True, exist_ok=True)
            if folder.resolve() != folder:
                raise ValueError()
            with NamedTemporaryFile(mode='w', dir=folder, delete=False) as out:
                tmp = Path(out.name)
                try:
                    json.dump(dict(host=bridge.host, port=bridge.port, routes=bridge.routes), out)
                    out.flush()
                    tmp.replace(folder / 'settings.json')
                finally:
                    tmp.unlink(missing_ok=True)
            threading.Thread(target=watch, args=(bridge, bridge.server), daemon=True).start()
            return bridge.status()
        except (OSError, ValueError, RuntimeError):
            bridge.stop()
            raise HTTPException(400, 'Check token, profiles, address and port availability.') from None


@router.post('/stop')
def stop():
    with lock:
        bridge = controller()
        bridge.stop()
        return bridge.status()
