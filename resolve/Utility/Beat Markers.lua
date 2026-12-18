-- Beat Markers: marks the beats, bars and phrases of the selected clips.
-- Exports a request per clip, waits for the helper's result, imports it as a
-- temporary timeline and copies its markers onto the clip.

local M = {}

local TAG = "davinci-scripts:beats"
local SUMMARY = "davinci-scripts:summary"
local ERROR = "davinci-scripts:error"
local LEVELS = { "beat", "bar", "half-phrase", "phrase" }

local function level_for(name)
  if name == "Beat" then
    return "beat"
  elseif name == "4 bars" then
    return "half-phrase"
  elseif string.find(name, "^Bar %d+$") then
    return "bar"
  elseif string.find(name, "^Phrase %d+$") then
    return "phrase"
  end
  error("Unknown marker name: " .. tostring(name))
end

local COLORS = { beat = "Cream", bar = "Sky", ["half-phrase"] = "Yellow", phrase = "Red" }

function M.color_for(name)
  return COLORS[level_for(name)]
end

function M.stem(run, index, clip_fps, frames, timeline_fps)
  local function dashed(value)
    return (string.gsub(tostring(value), " ", "-"))
  end
  return table.concat({ run, index, dashed(clip_fps), frames, dashed(timeline_fps) }, "__")
end

M.ROOT_SUFFIX = "/Movies/davinci-scripts/"

-- Resolve's tables may be lists or keyed by anything: values in key order when keys are numbers
local function values(t)
  local keys, numeric = {}, true
  for key in pairs(t or {}) do
    table.insert(keys, key)
    numeric = numeric and type(key) == "number"
  end
  if numeric then
    table.sort(keys)
  end
  local result = {}
  for _, key in ipairs(keys) do
    table.insert(result, t[key])
  end
  return result
end

local function sorted_frames(markers)
  local frames = {}
  for frame in pairs(markers) do
    table.insert(frames, frame)
  end
  table.sort(frames)
  return frames
end

function M.pick_clips(page, timeline_items, pool_items)
  local clips, seen = {}, {}
  local function add(clip)
    if clip ~= nil and not seen[clip:GetUniqueId()] then
      seen[clip:GetUniqueId()] = true
      table.insert(clips, clip)
    end
  end
  if (page == "edit" or page == "cut") and timeline_items and next(timeline_items) ~= nil then
    for _, item in ipairs(values(timeline_items)) do
      add(item:GetMediaPoolItem())
    end
  else
    for _, clip in ipairs(values(pool_items)) do
      add(clip)
    end
  end
  return clips
end

function M.read_result(markers)
  local result = { planned = {} }
  for _, frame in ipairs(sorted_frames(markers)) do
    local marker = markers[frame]
    if marker.name == SUMMARY then
      result.summary = marker.note
    elseif marker.name == ERROR then
      result.err = marker.note
    else
      table.insert(result.planned, { frame = frame, name = marker.name, note = marker.note })
    end
  end
  return result
end

function M.apply(clip, planned)
  local foreign = {}
  local existing = clip:GetMarkers()
  for _, frame in ipairs(sorted_frames(existing)) do
    local marker = existing[frame]
    if marker.customData == TAG then
      clip:DeleteMarkerAtFrame(frame)
    else
      foreign[frame] = true
    end
  end
  local added, skipped = {}, 0
  for _, marker in ipairs(planned) do
    if foreign[marker.frame] then
      skipped = skipped + 1
    else
      local color = M.color_for(marker.name)
      if not clip:AddMarker(marker.frame, color, marker.name, marker.note, 1, TAG) then
        error("Resolve refused the marker at frame " .. marker.frame)
      end
      local level = level_for(marker.name)
      added[level] = (added[level] or 0) + 1
    end
  end
  return added, skipped
end

function M.summary_line(name, added, summary, skipped_foreign)
  local counts = {}
  for _, level in ipairs(LEVELS) do
    if added[level] then
      table.insert(counts, level .. " " .. added[level])
    end
  end
  local line = name .. ": " .. table.concat(counts, ", ")
  if summary then
    line = line .. "; " .. summary
  end
  if skipped_foreign > 0 then
    line = line .. "; " .. skipped_foreign .. " foreign marker" .. (skipped_foreign == 1 and "" or "s") .. " skipped"
  end
  return line
end

local HELPER_TIMEOUT = "The helper didn't answer within 10 minutes. "
  .. "Run 'uv run davinci-scripts install' in the repo, "
  .. "and check ~/Library/Logs/davinci-scripts.log."

local function import_one(project, pool, original, job, name, path)
  local timeline = pool:ImportTimelineFromFile(path, { timelineName = "davinci-scripts " .. job.stem })
  if not timeline then
    return name .. ": Resolve could not import the result"
  end
  local ok, line = pcall(function()
    local result = M.read_result(timeline:GetMarkers())
    if result.err then
      return name .. ": " .. result.err
    end
    local added, skipped = M.apply(job.clip, result.planned)
    return M.summary_line(name, added, result.summary, skipped)
  end)
  if not ok then
    line = name .. ": " .. tostring(line)
  end
  local function attempt(step)
    local cleaned, problem = pcall(step)
    if not cleaned then
      line = line .. " (could not clean up the temporary timeline: " .. tostring(problem) .. ")"
    end
  end
  attempt(function()
    pool:DeleteTimelines({ timeline })
  end)
  if original then
    attempt(function()
      project:SetCurrentTimeline(original)
    end)
  end
  return line
end

local function wait_for(jobs, env)
  local elapsed = 0
  while true do
    local missing = false
    for _, job in ipairs(jobs) do
      if not env.fileexists(job.result) then
        missing = true
      end
    end
    if not missing then
      return true
    end
    if elapsed >= env.timeout then
      return false
    end
    env.wait(env.poll)
    elapsed = elapsed + env.poll
  end
end

local function export_requests(pool, clips, env, run, timeline_fps, lines)
  local jobs = {}
  for index, clip in ipairs(clips) do
    local name = clip:GetName()
    local path = clip:GetClipProperty("File Path")
    if path == nil or path == "" then
      table.insert(lines, name .. ": skipped, it has no file")
    else
      local stem = M.stem(run, index, clip:GetClipProperty("FPS"), clip:GetClipProperty("Frames"), timeline_fps)
      local request = env.root .. "requests/" .. stem .. ".csv"
      if pool:ExportMetadata(request, { clip }) then
        table.insert(jobs, { clip = clip, name = name, stem = stem, result = env.root .. "results/" .. stem .. ".otio" })
      else
        table.insert(lines, name .. ": Resolve could not write the request")
      end
    end
  end
  return jobs
end

function M.run(resolve, env)
  local project = resolve:GetProjectManager():GetCurrentProject()
  local pool = project:GetMediaPool()
  local original = project:GetCurrentTimeline()
  local page = resolve:GetCurrentPage()
  local timeline_items = nil
  if original and (page == "edit" or page == "cut") then
    local ok, selected = pcall(function()
      return original:GetSelectedClips()
    end)
    timeline_items = ok and selected or nil
  end
  local clips = M.pick_clips(page, timeline_items, pool:GetSelectedClips())
  if #clips == 0 then
    return { "Select clips in the Media Pool or on the timeline first." }
  end
  local run = env.uuid()
  local lines = {}
  local jobs = export_requests(pool, clips, env, run, project:GetSetting("timelineFrameRate"), lines)
  if not wait_for(jobs, env) then
    table.insert(lines, HELPER_TIMEOUT)
    return lines
  end
  for _, job in ipairs(jobs) do
    table.insert(lines, import_one(project, pool, original, job, job.name, job.result))
  end
  return lines
end

local function show(lines)
  local text = table.concat(lines, "\n")
  local ui = fu.UIManager
  local disp = bmd.UIDispatcher(ui)
  local win = disp:AddWindow({
    ID = "BeatMarkers",
    WindowTitle = "Beat Markers",
    Geometry = { 200, 200, 700, 300 },
    ui:VGroup({
      ui:TextEdit({ ID = "Text", ReadOnly = true, Text = text }),
      ui:Button({ ID = "OK", Text = "OK", Weight = 0 }),
    }),
  })
  local function close()
    disp:ExitLoop()
  end
  win.On.OK.Clicked = close
  win.On.BeatMarkers.Close = close
  win:Show()
  disp:RunLoop()
  win:Hide()
end

function M.main()
  local lines
  local ok, result = pcall(function()
    if not (os and os.getenv and os.getenv("HOME")) then
      error("Cannot find the home folder: os.getenv is not available in this Resolve")
    end
    local env = {
      root = os.getenv("HOME") .. M.ROOT_SUFFIX,
      fileexists = bmd.fileexists,
      wait = bmd.wait,
      uuid = function()
        return (string.gsub(bmd.createuuid(), "[^%w%-]", ""))
      end,
      timeout = 600,
      poll = 0.5,
    }
    return M.run(resolve, env)
  end)
  if ok then
    lines = result
  else
    lines = { "Beat Markers failed: " .. tostring(result) }
  end
  if not pcall(show, lines) then
    for _, line in ipairs(lines) do
      print(line)
    end
  end
end

if BEAT_MARKERS_TEST then
  return M
end
M.main()
