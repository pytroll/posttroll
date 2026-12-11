"""Posttroll packages."""

import logging
import os
import pprint
from collections.abc import Mapping
from copy import deepcopy
from typing import Any
from warnings import warn

from donfig import Config
from donfig.config_obj import ConfigSet, canonical_name, collect_env, collect_yaml, merge, no_default, serialize, update


class _DynamicEnvConfig(Config):
    """Donfig Config subclass that reads environment variables dynamically on lookup."""

    def __init__(
        self,
        name: str,
        defaults: list[Mapping[str, Any]] | None = None,
        paths: list[str] | None = None,
        env: Mapping[str, str] | None = None,
        env_var: str | None = None,
        root_env_var: str | None = None,
        env_prefix: str | None = None,
        deprecations: Mapping[str, str | None] | None = None,
    ):
        """Initialize the configuration with live environment variable resolution."""
        self._custom_env = env
        self._overrides: dict[str, Any] = {}
        super().__init__(
            name,
            defaults=defaults,
            paths=paths,
            env=env,
            env_var=env_var,
            root_env_var=root_env_var,
            env_prefix=env_prefix,
            deprecations=deprecations,
        )

    def _current_env(self) -> Mapping[str, str]:
        if self._custom_env is not None:
            return self._custom_env
        return os.environ

    def _current_config(self) -> dict[str, Any]:
        env_config = collect_env(self.env_prefix, env=self._current_env(), deprecations=self.deprecations)
        with self.config_lock:
            return merge(self.config, env_config, self._overrides)

    def clear(self) -> None:
        """Clear all existing configuration and overrides."""
        with self.config_lock:
            super().clear()
            self._overrides.clear()

    def refresh(self, **kwargs) -> None:
        """Update base configuration from defaults and yaml files."""
        paths = kwargs.get("paths")
        if paths is None:
            paths = self.paths
        self.clear()
        for d in self.defaults:
            update(self.config, d, priority="old")
        update(self.config, merge(*collect_yaml(paths=paths)))
        if kwargs.get("env") is not None:
            update(self.config, collect_env(self.env_prefix, env=kwargs["env"], deprecations=self.deprecations))

    def get(self, key: str, default: Any = no_default) -> Any:
        """Get elements from config, reflecting current environment variables."""
        keys = key.split(".")
        result: Any = self._current_config()
        for k in keys:
            k = canonical_name(k, result)
            try:
                result = result[k]
            except (TypeError, IndexError, KeyError):
                if default is not no_default:
                    return default
                raise
        return result

    def set(self, arg=None, **kwargs):
        """Set configuration values within a context manager or globally."""
        return ConfigSet(self._overrides, self.config_lock, self.deprecations, arg=arg, **kwargs)

    def to_dict(self) -> dict[str, Any]:
        """Return dictionary copy of current configuration."""
        return deepcopy(self._current_config())

    def pprint(self, **kwargs):
        """Pretty-print the current configuration."""
        return pprint.pprint(self._current_config(), **kwargs)  # noqa: T203

    def serialize(self) -> str:
        """Serialize current configuration data into a string."""
        return serialize(self._current_config())


config = _DynamicEnvConfig("posttroll", defaults=[dict(backend="unsecure_zmq")])

logger = logging.getLogger(__name__)


def get_context():
    """Provide the context to use.

    This function takes care of creating new contexts in case of forks.
    """
    warn("Posttroll's get_context function is deprecated. If you really need it, import the corresponding backend's"
         " get_context instead",
         stacklevel=2)
    backend = config["backend"]
    if "zmq" in backend:
        from posttroll.backends.zmq import get_context
        return get_context()
    else:
        raise NotImplementedError(f"No support for backend {backend} implemented (yet?).")
