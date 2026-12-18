-- Fakes of the parts of Resolve's scripting API that Beat Markers uses
local F = {}

-- Resolve's tables carry an extra non-list entry
local FLAGS = 4194304

local function copy(markers)
  local result = { __flags = FLAGS }
  for frame, marker in pairs(markers) do
    result[frame] = marker
  end
  return result
end

local Clip = {}
Clip.__index = Clip
function Clip:GetName() return self.name end
function Clip:GetUniqueId() return self.id end
function Clip:GetClipProperty(key)
  assert(key ~= "Frames", "the script must not ask for Frames")
  return self.props[key]
end
function Clip:GetMarkers() return copy(self.markers) end
function Clip:DeleteMarkerAtFrame(frame)
  local had = self.markers[frame] ~= nil
  self.markers[frame] = nil
  return had
end
function Clip:AddMarker(frame, color, name, note, duration, custom)
  if self.fail_add or self.markers[frame] then
    return false
  end
  self.markers[frame] = { color = color, name = name, note = note, duration = duration, customData = custom }
  return true
end

function F.flagged(list)
  local result = copy({})
  for key, value in pairs(list) do
    result[key] = value
  end
  return result
end

-- Number of entries under number keys, as the script sees a Resolve table
function F.count(t)
  local n = 0
  for key in pairs(t) do
    if type(key) == "number" then n = n + 1 end
  end
  return n
end

function F.clip(name, opts)
  opts = opts or {}
  local path = opts.path
  if path == nil then path = "/media/" .. name end
  return setmetatable({
    name = name,
    id = opts.id or name,
    props = { ["File Path"] = path, FPS = opts.fps or "25" },
    markers = opts.markers or {},
    fail_add = opts.fail_add,
  }, Clip)
end

function F.item(clip)
  return { GetMediaPoolItem = function() return clip end }
end

local Timeline = {}
Timeline.__index = Timeline
function Timeline:GetName() return self.name end
function Timeline:GetSelectedClips() return F.flagged(self.selected) end
function Timeline:GetMarkers() return copy(self.markers) end

function F.timeline(name, opts)
  opts = opts or {}
  return setmetatable({ name = name, selected = opts.selected or {}, markers = opts.markers or {} }, Timeline)
end

-- A whole fake Resolve: world.resolve, world.pool, world.project, world.fs
function F.world(page, root)
  local world = { fs = {}, exports = {}, imports = {}, deleted = {}, results = {}, root = root or "/r/" }
  local project = { current = nil }
  local pool = { selected = {} }
  world.project, world.pool = project, pool

  function pool:GetSelectedClips() return F.flagged(self.selected) end
  function pool:ExportMetadata(path, clips)
    world.fs[path] = true
    table.insert(world.exports, { path = path, clips = clips })
    return true
  end
  function pool:ImportTimelineFromFile(path, opts)
    table.insert(world.imports, { path = path, name = opts.timelineName })
    local markers = world.results[path]
    if not markers then return nil end
    local timeline = F.timeline(opts.timelineName, { markers = markers })
    project.current = timeline
    return timeline
  end
  function pool:DeleteTimelines(list)
    for _, timeline in ipairs(list) do
      table.insert(world.deleted, timeline)
    end
    return true
  end

  function project:GetMediaPool() return pool end
  function project:GetCurrentTimeline() return self.current end
  project.set_calls = 0
  function project:SetCurrentTimeline(timeline)
    assert(timeline ~= nil, "SetCurrentTimeline(nil)")
    self.set_calls = self.set_calls + 1
    self.current = timeline
    return true
  end
  function project:GetSetting(key)
    assert(key == "timelineFrameRate")
    return "24"
  end

  world.resolve = {
    GetCurrentPage = function() return page or "media" end,
    GetProjectManager = function()
      return { GetCurrentProject = function() return project end }
    end,
  }

  -- Register the result for a request stem
  function world.answer(stem, markers)
    local path = world.root .. "results/" .. stem .. ".otio"
    world.fs[path] = true
    world.results[path] = markers
  end

  -- on_wait(world, request_stem) is called for every unanswered request on each wait
  function world.env(on_wait)
    local env = {
      root = world.root,
      fileexists = function(path) return world.fs[path] end,
      uuid = function() return "run1" end,
      timeout = 600,
      poll = 0.5,
      waits = 0,
    }
    env.wait = function()
      env.waits = env.waits + 1
      if on_wait then
        for _, export in ipairs(world.exports) do
          local stem = string.match(export.path, "requests/(.*)%.csv$")
          if not world.fs[world.root .. "results/" .. stem .. ".otio"] then
            on_wait(world, stem, export.clips[1])
          end
        end
      end
    end
    return env
  end

  return world
end

return F
