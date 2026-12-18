# Python menu scripts need Studio since Resolve 21.1

The first design ran `resolve/Utility/Beat Markers.py` from *Workspace → Scripts*. Since 21.1, the free Resolve doesn't list `.py` files there at all, with no error. The 21.1 release notes say "Advanced scripting now requires DaVinci Resolve Studio". `.lua` files in the same folder are still listed.

- [Blackmagic forum: v21.1 Advanced scripting now requires DaVinci Resolve Studio](https://forum.blackmagicdesign.com/viewtopic.php?t=239905&p=1233667)
- [davinci-resolve-mcp#203: Python scripts never list, a Lua canary works](https://github.com/samuelgursky/davinci-resolve-mcp/issues/203)
- [DaVinci Resolve Club: what Free 21.1 still runs](https://davinciresolveclub.com/davinci-resolve-scripting-api/)

Checked on the free 21.2.1 from the Mac App Store (sandboxed):

- It scans `~/Library/Containers/com.blackmagic-design.DaVinciResolveLite/Data/Library/Application Support/Fusion/Scripts/`, which the Console's `fusion:MapPath("Scripts:")` reports. Other programs can't write there; Finder can.
- Its Lua has no `io`, `require`, `dofile`, `os.execute`, `io.popen` or `bmd.executebg`. `bmd.copyfile` fails because it's built on `io`.
- A menu script can use the Resolve API: `ExportMetadata` writes into `~/Movies`, `ImportTimelineFromFile` reads OTIO from there, and `GetMarkers` returns the imported markers. `print` from a menu script doesn't reach the Console.

Resolved by the redesign in `docs/superpowers/specs/2026-12-18-beat-markers-sandbox-design.md`. Delete this file once that design works in Resolve.
