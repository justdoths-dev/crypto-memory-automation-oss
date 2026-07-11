from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import tomllib
from typing import Any


class ContractError(ValueError):
    """A maintainer contract is malformed or ambiguous."""


@dataclass(frozen=True)
class ScopeContract:
    allowed_paths: tuple[str, ...]
    max_changed_files: int
    fail_on_untracked_files: bool


@dataclass(frozen=True)
class ExecutionContract:
    default_mode: str
    minimal_environment: bool


@dataclass(frozen=True)
class ValidationContract:
    name: str
    argv: tuple[str, ...]
    timeout_seconds: float


@dataclass(frozen=True)
class MaintainerContract:
    version: int
    scope: ScopeContract
    execution: ExecutionContract
    validations: tuple[ValidationContract, ...]


def _mapping(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ContractError(f"{label} must be a TOML table")
    return value


def _reject_unknown(mapping: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(mapping) - allowed)
    if unknown:
        raise ContractError(f"{label} contains unknown keys: {', '.join(unknown)}")


def _required(mapping: dict[str, Any], key: str, label: str) -> Any:
    if key not in mapping:
        raise ContractError(f"{label}.{key} is required")
    return mapping[key]


def _nonempty_string(value: object, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"{label} must be a non-empty string")
    return value.strip()


def load_contract(path: Path) -> MaintainerContract:
    try:
        with path.open("rb") as handle:
            raw = tomllib.load(handle)
    except FileNotFoundError as exc:
        raise ContractError(f"contract not found: {path.name}") from exc
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ContractError(f"contract is not valid TOML: {path.name}") from exc

    top = _mapping(raw, "contract")
    _reject_unknown(top, {"version", "scope", "execution", "validation"}, "contract")

    version = _required(top, "version", "contract")
    if type(version) is not int or version != 1:
        raise ContractError("contract.version must equal integer 1")

    scope_raw = _mapping(_required(top, "scope", "contract"), "scope")
    _reject_unknown(
        scope_raw,
        {"allowed_paths", "max_changed_files", "fail_on_untracked_files"},
        "scope",
    )
    allowed_raw = _required(scope_raw, "allowed_paths", "scope")
    if not isinstance(allowed_raw, list) or not allowed_raw:
        raise ContractError("scope.allowed_paths must be a non-empty array")
    allowed_paths = tuple(
        _nonempty_string(value, f"scope.allowed_paths[{index}]")
        for index, value in enumerate(allowed_raw)
    )
    if len(set(allowed_paths)) != len(allowed_paths):
        raise ContractError("scope.allowed_paths must not contain duplicates")

    max_changed_files = _required(scope_raw, "max_changed_files", "scope")
    if type(max_changed_files) is not int or max_changed_files < 1:
        raise ContractError("scope.max_changed_files must be a positive integer")

    fail_on_untracked = _required(
        scope_raw, "fail_on_untracked_files", "scope"
    )
    if type(fail_on_untracked) is not bool:
        raise ContractError("scope.fail_on_untracked_files must be boolean")

    execution_raw = _mapping(
        _required(top, "execution", "contract"), "execution"
    )
    _reject_unknown(
        execution_raw, {"default_mode", "minimal_environment"}, "execution"
    )
    default_mode = _nonempty_string(
        _required(execution_raw, "default_mode", "execution"),
        "execution.default_mode",
    )
    if default_mode != "plan":
        raise ContractError("execution.default_mode must be 'plan'")
    minimal_environment = _required(
        execution_raw, "minimal_environment", "execution"
    )
    if type(minimal_environment) is not bool:
        raise ContractError("execution.minimal_environment must be boolean")

    validations_raw = _required(top, "validation", "contract")
    if not isinstance(validations_raw, list) or not validations_raw:
        raise ContractError("at least one [[validation]] table is required")

    validations: list[ValidationContract] = []
    names: set[str] = set()
    for index, value in enumerate(validations_raw):
        item = _mapping(value, f"validation[{index}]")
        _reject_unknown(item, {"name", "argv", "timeout_seconds"}, f"validation[{index}]")
        name = _nonempty_string(
            _required(item, "name", f"validation[{index}]"),
            f"validation[{index}].name",
        )
        if name in names:
            raise ContractError(f"duplicate validation name: {name}")
        names.add(name)

        argv_raw = _required(item, "argv", f"validation[{index}]")
        if not isinstance(argv_raw, list) or not argv_raw:
            raise ContractError(f"validation[{index}].argv must be a non-empty array")
        argv = tuple(
            _nonempty_string(arg, f"validation[{index}].argv[{arg_index}]")
            for arg_index, arg in enumerate(argv_raw)
        )

        timeout = _required(item, "timeout_seconds", f"validation[{index}]")
        if type(timeout) not in {int, float} or timeout <= 0:
            raise ContractError(
                f"validation[{index}].timeout_seconds must be positive"
            )
        validations.append(
            ValidationContract(name=name, argv=argv, timeout_seconds=float(timeout))
        )

    return MaintainerContract(
        version=version,
        scope=ScopeContract(
            allowed_paths=allowed_paths,
            max_changed_files=max_changed_files,
            fail_on_untracked_files=fail_on_untracked,
        ),
        execution=ExecutionContract(
            default_mode=default_mode,
            minimal_environment=minimal_environment,
        ),
        validations=tuple(validations),
    )
