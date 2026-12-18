# Python menu scripts need Studio since Resolve 21.1

The design runs `resolve/Utility/Beat Markers.py` from *Workspace → Scripts*. Since 21.1, the free Resolve doesn't list `.py` files there at all, with no error. The 21.1 release notes say "Advanced scripting now requires DaVinci Resolve Studio". `.lua` files in the same folder are still listed. Reports differ on how much a Lua menu script can do: some get the full API, others get `nil` objects or find `io` and `require` blocked.

- [Blackmagic forum: v21.1 Advanced scripting now requires DaVinci Resolve Studio](https://forum.blackmagicdesign.com/viewtopic.php?t=239905&p=1233667)
- [davinci-resolve-mcp#203: Python scripts never list, a Lua canary works](https://github.com/samuelgursky/davinci-resolve-mcp/issues/203)
- [DaVinci Resolve Club: what Free 21.1 still runs](https://davinciresolveclub.com/davinci-resolve-scripting-api/)

Seen here: on free 21.2.1 from the Mac App Store, the menu shows "No Scripts". That build is also sandboxed. Blackmagic's docs don't mention it, and community pages disagree on whether it runs scripts at all and where it looks for them.

This blocks plan Task 8 and changes the spec. The two options:

1. A Lua menu script that runs the analyser through `uv` and places the markers. This needs the sandbox to let Lua start programs and read the repo. Being checked with a throwaway Lua probe script.
2. No scripting: the analyser runs from the terminal and writes a marker file, which you then import into the timeline in Resolve. Not yet checked: which marker formats the free build imports, and whether the colours survive.
