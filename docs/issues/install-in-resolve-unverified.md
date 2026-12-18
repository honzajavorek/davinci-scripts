# Install path not yet verified in Resolve

Not yet checked in Resolve (plan Task 8): whether *Workspace → Scripts* follows the nested symlinked folder, whether Resolve sets `__file__` for menu scripts (otherwise the fallback in `resolve/Utility/Beat Markers.py` applies; if it is set, delete the fallback), and whether duplicate clips are detected when Resolve returns new objects per call (compare by `GetUniqueId()` if not).
