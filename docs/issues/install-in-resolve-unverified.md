# Install path not yet verified in Resolve

Not yet checked in Resolve:

- Whether frames survive the OTIO import when the clip's frame rate differs from the project's.
- Whether the UI Manager window works in the free build.
- Whether `launchd` can read media in protected folders.
- Whether the shared folder is found: the Lua script uses `os.getenv("HOME")`, which in the sandbox is likely the container's Data folder, so its `Movies` should link to `~/Movies`.
