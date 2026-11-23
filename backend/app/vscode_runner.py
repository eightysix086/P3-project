"""Start the local app from VS Code without changing the ignored .env file."""

import os
from pathlib import Path
import secrets
import ssl
import stat
import sys


SESSION_SECRET_PATH = Path(__file__).resolve().parents[2] / "p3-session-secret.local"


def _usable_secret(value: str) -> bool:
    """Internal helper for the usable secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    return len(value) >= 32 and "replace_with" not in value.lower()


def _read_local_secret() -> str | None:
    """Internal helper for the read local secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        info = SESSION_SECRET_PATH.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("The local session key path must be a regular file.")
    if info.st_mode & 0o077:
        SESSION_SECRET_PATH.chmod(0o600)
    value = SESSION_SECRET_PATH.read_text(encoding="utf-8").strip()
    if not _usable_secret(value):
        raise RuntimeError("The local session key file is invalid; it was not replaced.")
    return value


def _local_session_secret() -> str:
    """Internal helper for the local session secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    configured = os.environ.get("SESSION_SECRET", "")
    if _usable_secret(configured):
        return configured

    existing = _read_local_secret()
    if existing:
        return existing

    # Generate this credential with a cryptographically secure source before returning or storing it.
    generated = secrets.token_hex(32)
    try:
        descriptor = os.open(
            SESSION_SECRET_PATH,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o600,
        )
    except FileExistsError:
        existing = _read_local_secret()
        if existing:
            return existing
        raise RuntimeError("Could not read the concurrently created local session key.")

    with os.fdopen(descriptor, "w", encoding="utf-8") as secret_file:
        secret_file.write(generated + "\n")
        secret_file.flush()
        os.fsync(secret_file.fileno())
    return generated


def _configure_system_ca_bundle() -> None:
    """Use macOS's system CA bundle when this Python install has none configured."""
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return

    paths = ssl.get_default_verify_paths()
    default_files = (paths.cafile, paths.openssl_cafile)
    default_dirs = (paths.capath, paths.openssl_capath)
    if any(path and Path(path).is_file() for path in default_files):
        return
    if any(path and Path(path).is_dir() for path in default_dirs):
        return

    if sys.platform == "darwin":
        system_bundle = Path("/etc/ssl/cert.pem")
        if system_bundle.is_file():
            # Keep normal certificate and hostname validation enabled.
            os.environ["SSL_CERT_FILE"] = str(system_bundle)


def main() -> None:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    os.environ["SESSION_SECRET"] = _local_session_secret()
    _configure_system_ca_bundle()

    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="127.0.0.1",
        port=8000,
        log_level="info",
        # OAuth callbacks include a short-lived authorization code in the query.
        # Avoid recording callback URLs or other authenticated request paths.
        access_log=False,
    )


if __name__ == "__main__":
    main()
