"""Desktop control plane. Mounted only under Hermes's authenticated plugin API."""
from contextlib import asynccontextmanager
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
lock = threading.RLock()
service = None
NAME = 'hermes-g2-bridge'


def owner_root():
    from hermes_constants import get_default_hermes_root, get_hermes_home
    from hermes_scope import current_scope
    scope = current_scope()
    home = Path(get_hermes_home())
    if ((scope and (not scope.is_local or not scope.can_administer))
            or home != Path(get_default_hermes_root()) or g2.is_link(home)):
        raise HTTPException(403, 'Use the local default owner profile.')
    return home


def bridge_key():
    from agent.secret_scope import get_secret
    return get_secret('G2_BRIDGE_TOKEN')


def profile_scope(root):
    from agent.runtime_scope import bind_profile_scope
    return bind_profile_scope(root)


def still_enabled():
    from hermes_cli.config import load_config
    plugins = load_config().get('plugins', {})
    return NAME in plugins.get('enabled', []) and NAME not in plugins.get('disabled', [])


class Settings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    host: str
    port: int
    routes: dict[str, str]


class StoredSettings(Settings):
    enabled: bool = False


def settings_path(root):
    return root / 'data' / NAME / 'settings.json'


def load_settings(root):
    saved = settings_path(root)
    try:
        if (not saved.is_file() or g2.is_link(root) or g2.is_link(root / 'data')
                or g2.is_link(saved.parent) or g2.is_link(saved)):
            return None
        if saved.resolve() != root.resolve() / 'data' / NAME / 'settings.json':
            return None
        raw = saved.read_bytes()
        if len(raw) > 65536:
            return None
        return StoredSettings.model_validate_json(raw)
    except (OSError, ValueError):
        return None


def save_settings(root, host, port, routes, enabled):
    data_dir = root / 'data'
    folder = data_dir / NAME
    if g2.is_link(root) or g2.is_link(data_dir) or g2.is_link(folder):
        raise ValueError()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = folder / 'settings.json'
    if g2.is_link(target) or folder.resolve() != root.resolve() / 'data' / NAME:
        raise ValueError()
    tmp = None
    try:
        with NamedTemporaryFile(mode='w', encoding='utf-8', dir=folder, delete=False) as out:
            tmp = Path(out.name)
            json.dump(dict(host=host, port=port, routes=dict(routes), enabled=bool(enabled)), out)
            out.flush()
        tmp.replace(target)
    finally:
        if tmp is not None:
            tmp.unlink(missing_ok=True)


def controller(root=None):
    global service
    root = owner_root() if root is None else root
    if service is None:
        service = g2.Bridge(root, lambda: bridge_key())
        cfg = load_settings(root)
        if cfg is not None:
            service.host, service.port, service.routes = cfg.host, cfg.port, cfg.routes
    if root != service.root:
        raise HTTPException(403, 'Different owner.')
    return service


def watch(bridge, listener):
    # Also release the port when the package is disabled or uninstalled.
    try:
        while not listener.stopped.wait(3):
            with profile_scope(bridge.root):
                if (not Path(__file__).is_file() or not still_enabled()
                        or bridge.token() not in listener.credentials):
                    break
    except (ImportError, RuntimeError, OSError, ValueError):
        pass  # Policy or credential unavailable: fail closed.
    finally:
        with lock:
            if bridge.server is listener:
                bridge.stop()


def restore():
    with lock:
        if service is not None and service.server is not None:
            return
        started = None
        try:
            root = owner_root()
            with profile_scope(root):
                bridge = controller(root)
                if bridge.server is not None:
                    return
                cfg = load_settings(root)
                if cfg is None or not cfg.enabled or not still_enabled():
                    return
                if not (1024 <= cfg.port <= 65535):
                    return
                bridge.start(cfg.host, cfg.port, cfg.routes)
                started = bridge
                threading.Thread(target=watch, args=(bridge, bridge.server), daemon=True).start()
        except Exception:
            if started is not None:
                try:
                    started.stop()
                except Exception:
                    pass


def shutdown():
    global service
    with lock:
        if service is not None:
            try:
                service.stop()
            except Exception:
                pass
            service = None


@asynccontextmanager
async def lifespan(_app):
    restore()
    try:
        yield
    finally:
        shutdown()


router = APIRouter(lifespan=lifespan)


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
            save_settings(bridge.root, bridge.host, bridge.port, bridge.routes, True)
            threading.Thread(target=watch, args=(bridge, bridge.server), daemon=True).start()
            return bridge.status()
        except (OSError, ValueError, RuntimeError):
            bridge.stop()
            raise HTTPException(400, 'Check token, profiles, address and port availability.') from None


@router.post('/stop')
def stop():
    with lock:
        bridge = controller()
        was_running = bridge.server is not None
        bridge.stop()
        if was_running or settings_path(bridge.root).exists() or g2.is_link(settings_path(bridge.root)):
            try:
                save_settings(bridge.root, bridge.host, bridge.port, bridge.routes, False)
            except (OSError, ValueError):
                raise HTTPException(400, 'Stopped, but could not save state.') from None
        return bridge.status()
