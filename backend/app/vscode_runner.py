# The shared VS Code launch tasks use this module to drive local commands. It connects the editor’s run
# action to the project’s setup and server entry points.

"""Start the local app from VS Code without changing the ignored .env file."""

# Bring in os for reading operating-system settings.
import os
# Bring in path for handling file and folder paths.
from pathlib import Path
# Bring in secrets for creating unpredictable values.
import secrets
# Make ssl available in this file.
import ssl
# Make stat available in this file.
import stat
# Make sys available in this file.
import sys


# Save item at position 2 in parents from resolve on a filesystem path using file (counting from zero) divided by “p3-session-secret.local” as session secret path.
SESSION_SECRET_PATH = Path(__file__).resolve().parents[2] / "p3-session-secret.local"


# Internal helper for the usable secret step.
def _usable_secret(value: str) -> bool:
    """Internal helper for the usable secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Return the length of value is at least 32 and “replace_with” is missing from value in lowercase to the caller.
    return len(value) >= 32 and "replace_with" not in value.lower()


# Internal helper for the read local secret step.
def _read_local_secret() -> str | None:
    """Internal helper for the read local secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save lstat on session secret path as info.
        info = SESSION_SECRET_PATH.lstat()
    # Use this recovery path if file not found error occurs.
    except FileNotFoundError:
        # Return no value to the caller.
        return None
    # Continue here if the check for s isreg using st mode from info on stat fails.
    if not stat.S_ISREG(info.st_mode):
        # Stop this path by raising runtime error using “The local session key path must be a regular file.”.
        raise RuntimeError("The local session key path must be a regular file.")
    # Continue here if st mode from info combined with 63.
    if info.st_mode & 0o077:
        # Run chmod using 384.
        SESSION_SECRET_PATH.chmod(0o600)
    # Save read text using encoding set to “utf-8” on session secret path with surrounding spaces removed as value.
    value = SESSION_SECRET_PATH.read_text(encoding="utf-8").strip()
    # Continue here if the check for usable secret using value fails.
    if not _usable_secret(value):
        # Stop this path by raising runtime error using “The local session key file is invalid; it was not replaced.”.
        raise RuntimeError("The local session key file is invalid; it was not replaced.")
    # Return value to the caller.
    return value


# Internal helper for the local session secret step.
def _local_session_secret() -> str:
    """Internal helper for the local session secret step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save the “SESSION_SECRET” setting from the environment, using empty text when it is missing as configured.
    configured = os.environ.get("SESSION_SECRET", "")
    # Continue here if usable secret using configured.
    if _usable_secret(configured):
        # Return configured to the caller.
        return configured

    # Save read local secret as existing.
    existing = _read_local_secret()
    # Continue here if existing.
    if existing:
        # Return existing to the caller.
        return existing

    # Save token hex using 32 on secrets as generated.
    generated = secrets.token_hex(32)
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save open using session secret path, o wronly from os combined with o creat from os combined with o excl from os, 384 on os as descriptor.
        descriptor = os.open(
            # Use session secret path in the operation started above.
            SESSION_SECRET_PATH,
            # Use o wronly from os combined with o creat from os combined with o excl from os in the operation started above.
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            # Use 384 in the operation started above.
            0o600,
        )
    # Use this recovery path if file exists error occurs.
    except FileExistsError:
        # Save read local secret as existing.
        existing = _read_local_secret()
        # Continue here if existing.
        if existing:
            # Return existing to the caller.
            return existing
        # Stop this path by raising runtime error using “Could not read the concurrently created local session key.”.
        raise RuntimeError("Could not read the concurrently created local session key.")

    # Open or temporarily use fdopen using descriptor, “w” on os as secret file for the indented steps, then clean up on exit.
    with os.fdopen(descriptor, "w", encoding="utf-8") as secret_file:
        # Run write using generated plus the multiline text below.
        secret_file.write(generated + "\n")
        # Run flush.
        secret_file.flush()
        # Run fsync using fileno on secret file.
        os.fsync(secret_file.fileno())
    # Return generated to the caller.
    return generated


# Use macOS's system CA bundle when this Python install has none configured.
def _configure_system_ca_bundle() -> None:
    """Use macOS's system CA bundle when this Python install has none configured."""
    # Continue here if the “SSL_CERT_FILE” setting from the environment or the “SSL_CERT_DIR” setting from the environment.
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        # Leave this routine here.
        return

    # Save get default verify paths on ssl as paths.
    paths = ssl.get_default_verify_paths()
    # Save cafile from paths and openssl cafile from paths as default files.
    default_files = (paths.cafile, paths.openssl_cafile)
    # Save capath from paths and openssl capath from paths as default dirs.
    default_dirs = (paths.capath, paths.openssl_capath)
    # Continue here if whether any item meets the check in path and is file on a filesystem path using path for each path in default files.
    if any(path and Path(path).is_file() for path in default_files):
        # Leave this routine here.
        return
    # Continue here if whether any item meets the check in path and is dir on a filesystem path using path for each path in default dirs.
    if any(path and Path(path).is_dir() for path in default_dirs):
        # Leave this routine here.
        return

    # Continue here if platform from sys equals “darwin”.
    if sys.platform == "darwin":
        # Save a filesystem path using “/etc/ssl/cert.pem” as system bundle.
        system_bundle = Path("/etc/ssl/cert.pem")
        # Continue here if is file on system bundle.
        if system_bundle.is_file():
            # Save system bundle as text as “SSL_CERT_FILE” in environ from os.
            os.environ["SSL_CERT_FILE"] = str(system_bundle)


# Run this module as a command-line entry point using the local configuration and validation rules below.
def main() -> None:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    # Save local session secret as “SESSION_SECRET” in environ from os.
    os.environ["SESSION_SECRET"] = _local_session_secret()
    # Run configure system ca bundle.
    _configure_system_ca_bundle()

    # Make uvicorn available in this file.
    import uvicorn

    # Run.
    uvicorn.run(
        # Use “app.main:app” in the operation started above.
        "app.main:app",
        # Give this call “127.0.0.1” for host.
        host="127.0.0.1",
        # Give this call 8000 for port.
        port=8000,
        # Give this call “info” for log level.
        log_level="info",
        # Give this call no for access log.
        access_log=False,
    )


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Run main.
    main()
