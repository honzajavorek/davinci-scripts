"""Stand-ins for the DaVinci Resolve scripting objects the Resolve script uses"""


class FakeMediaPoolItem:
    def __init__(
        self, name, file_path="/media/clip.wav", fps="25", frames="1000", markers=None
    ):
        self.name = name
        self.properties = {"File Path": file_path, "FPS": fps, "Frames": frames}
        self.markers = dict(markers or {})

    def GetName(self):
        return self.name

    def GetClipProperty(self, key):
        return self.properties[key]

    def GetMarkers(self):
        return {frame: dict(info) for frame, info in self.markers.items()}

    def AddMarker(self, frame, color, name, note, duration, custom_data):
        if frame in self.markers:
            return False
        self.markers[frame] = {
            "color": color,
            "name": name,
            "note": note,
            "duration": duration,
            "customData": custom_data,
        }
        return True

    def DeleteMarkerAtFrame(self, frame):
        if frame not in self.markers:
            return False
        del self.markers[frame]
        return True


class FakeTimelineItem:
    def __init__(self, media_pool_item):
        self.media_pool_item = media_pool_item

    def GetMediaPoolItem(self):
        return self.media_pool_item


class FakeTimeline:
    def __init__(self, selected_items=()):
        self.selected_items = list(selected_items)

    def GetSelectedClips(self):
        return list(self.selected_items)


class FakeMediaPool:
    def __init__(self, selected_clips=()):
        self.selected_clips = list(selected_clips)

    def GetSelectedClips(self):
        return list(self.selected_clips)


class FakeProject:
    def __init__(self, media_pool, timeline=None):
        self.media_pool = media_pool
        self.timeline = timeline

    def GetMediaPool(self):
        return self.media_pool

    def GetCurrentTimeline(self):
        return self.timeline


class FakeProjectManager:
    def __init__(self, project):
        self.project = project

    def GetCurrentProject(self):
        return self.project


class FakeResolve:
    def __init__(self, page, project):
        self.page = page
        self.project = project

    def GetCurrentPage(self):
        return self.page

    def GetProjectManager(self):
        return FakeProjectManager(self.project)
